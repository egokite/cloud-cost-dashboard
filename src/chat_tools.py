"""13단계: 챗봇이 쓸 수 있는 조회 기능 4개.

AI는 아래 기능과 조건만 고를 수 있고, SQL을 직접 쓰지 못한다. 숫자는 모두 여기서 계산한다.
결과는 AI가 그대로 옮겨 적도록 "$154,156", "+9.8%"처럼 완성된 글자로 돌려준다.
"""
from analyze import read_queries
from db import connect
from detect_months import daily_usage, find_spikes
from names import TEAM_NAMES, service_name

MONTHS = ["2025-12", "2026-01", "2026-02", "2026-03", "2026-04", "2026-05"]
GROUPS = {"total": "'전체'", "cloud": "UPPER(cloud)", "team": "team", "service": "service"}


def connect_read_only():
    """이 연결에서는 MySQL이 모든 쓰기를 거부한다."""
    conn = connect("months")
    conn.cursor().execute("SET SESSION TRANSACTION READ ONLY")
    return conn


def money(value):
    return f"${value:,.0f}"


def signed_money(value):
    return f"{'+' if value >= 0 else '-'}${abs(value):,.0f}"


def label(name):
    if name in TEAM_NAMES:
        return TEAM_NAMES[name]
    return name if name in ("전체", "AWS", "GCP") else service_name(name)


def get_costs(conn, group_by="total", month=None, cloud=None, team=None, service=None, sort_by="cost", limit=16):
    """비용 합계와 전월 대비 증감. month가 없으면 total은 월별로, 나머지는 6개월 합계로 보여준다."""
    where, values = ["1 = 1"], []
    for column, value in (("cloud", cloud and cloud.lower()), ("team", team)):
        if value:
            where.append(f"{column} = %s")
            values.append(value)
    cursor = conn.cursor()
    cursor.execute(f"""
        SELECT DATE_FORMAT(charge_date, '%Y-%m') AS month, {GROUPS[group_by]} AS item, service,
               SUM(effective_cost), SUM(IF(charge_category = 'Usage', effective_cost, 0)),
               SUM(IF(charge_category = 'Purchase', effective_cost, 0))
        FROM cost_clean WHERE {' AND '.join(where)}
        GROUP BY month, item, service""", values)
    sums = {}                                    # {(월, 항목): [총 비용, 사용료, 구독료]}
    for row_month, item, row_service, *costs in cursor.fetchall():
        if service and service_name(row_service) != service:
            continue
        for key in ((row_month, item), ("전체 기간", item)):
            sums[key] = [a + float(b) for a, b in zip(sums.get(key, [0, 0, 0]), costs)]

    periods = [month] if month else ([*MONTHS, "전체 기간"] if group_by == "total" else ["전체 기간"])
    rows = []
    for period in periods:
        whole = sum(costs[0] for (p, _), costs in sums.items() if p == period)
        last = MONTHS[MONTHS.index(period) - 1] if period in MONTHS[1:] else None
        for (p, item), (total, usage, subscription) in sums.items():
            if p != period:
                continue
            row = {"기간": period, "항목": label(item), "총 비용": money(total), "비중": f"{total / whole:.1%}",
                   "사용료": money(usage), "구독료": money(subscription)}
            before = sums.get((last, item))
            if before:
                row["전월 총 비용"] = money(before[0])
                row["증감액"] = signed_money(total - before[0])
                for name, now, old in zip(("증감률", "사용료 증감률", "구독료 증감률"), (total, usage, subscription), before):
                    row[name] = f"{now / old - 1:+.1%}" if old else "-"
            rows.append((total - before[0] if before else 0, total, row))
    if group_by != "total":
        rows.sort(key=lambda r: -r[0] if sort_by == "increase" else -r[1])
    return [row for _, _, row in rows][:int(limit)]


def get_budget(conn, month=None, team=None):
    """팀별 예산(직전 3개월 평균의 110%), 집행률, 상태. 팀을 고르지 않으면 전사 합계도 넣는다."""
    cursor = conn.cursor()
    cursor.execute(read_queries("sql/monthly.sql")["2. 팀별 월 비용과 예산"])
    found = [(m, t, float(cost), float(budget)) for m, t, cost, _, budget, _ in cursor.fetchall()
             if month in (None, m)]
    lines = [(m, TEAM_NAMES[t], cost, budget) for m, t, cost, budget in found if team in (None, t)]
    if not team:
        for m in sorted({f[0] for f in found}):
            lines.append((m, "전사", sum(f[2] for f in found if f[0] == m), sum(f[3] for f in found if f[0] == m)))
    if not lines:
        return [{"안내": f"{month}은 직전 3개월 실적이 없어 예산이 산정되지 않음. 산정 가능한 달: 2026-03, 2026-04, 2026-05"}]
    return [{"기간": m, "부서": name, "비용": money(cost), "예산": money(budget), "집행률": f"{cost / budget:.1%}",
             "예산 대비": f"{money(abs(cost - budget))} {'초과' if cost > budget else '여유'}",
             "상태": "초과" if cost > budget else "주의" if cost > budget * 0.9 else "정상"}
            for m, name, cost, budget in lines]


def get_unusual_costs(conn, month=None):
    """평소(직전 28일 중앙값)를 크게 벗어난 날. 첫 달은 비교할 과거가 없어 검사하지 않는다."""
    if month == MONTHS[0]:
        return [{"안내": f"{month}은 비교 기준 기간이 없어 점검하지 않음"}]
    spikes = [s for s in find_spikes(daily_usage(conn)) if month is None or s["date"].startswith(month)]
    rows = [{"발생일": s["date"], "클라우드": s["cloud"].upper(), "서비스": service_name(s["service"]),
             "기준 비용": money(s["usual"]), "발생 비용": money(s["cost"]), "증가액": signed_money(s["increase"]),
             "기준 대비": f"{s['cost'] / s['usual']:.1f}배"} for s in spikes]
    return [{"탐지 건수": f"{len(rows)}건"}, *rows]


def get_daily_costs(conn, month, cloud=None, team=None, limit=5):
    """한 달 중 비용이 많았던 날. 29일 이후는 월정액 배분액만 있어 뺀다."""
    where, values = ["DATE_FORMAT(charge_date, '%Y-%m') = %s", "DAY(charge_date) <= 28"], [month]
    for column, value in (("cloud", cloud and cloud.lower()), ("team", team)):
        if value:
            where.append(f"{column} = %s")
            values.append(value)
    cursor = conn.cursor()
    cursor.execute(f"""
        SELECT charge_date, SUM(effective_cost) AS cost FROM cost_clean WHERE {' AND '.join(where)}
        GROUP BY charge_date ORDER BY cost DESC LIMIT %s""", [*values, int(limit)])
    return [{"날짜": str(day), "비용": money(cost)} for day, cost in cursor.fetchall()]


# AI에게 보여줄 기능 설명서
MONTH = {"type": "string", "enum": MONTHS, "description": "조회할 월"}
CLOUD = {"type": "string", "enum": ["AWS", "GCP"]}
TEAM = {"type": "string", "enum": list(TEAM_NAMES),
        "description": "데이터팀=team-data, 결제팀=team-payments, 플랫폼팀=team-platform"}
SERVICE = {"type": "string", "enum": [
    "Amazon EC2", "Amazon S3", "Amazon RDS", "Amazon DynamoDB", "Amazon CloudWatch", "Amazon VPC", "AWS Glue",
    "AWS Lambda", "Google Compute Engine", "Google BigQuery", "Google Cloud Storage", "Google Cloud Run",
    "Google Cloud SQL", "Google Cloud Monitoring", "Google Cloud Functions", "Google Kubernetes Engine"]}
TOOLS = {
    "get_costs": (get_costs, "비용 합계, 사용료, 구독료, 비중, 전월 대비 증감. 전체·클라우드별·팀별·서비스별로 묶고 조건으로 거른다. "
                  "월별 추이와 6개월 합계는 group_by=total로 month 없이 조회한다.", {
        "group_by": {"type": "string", "enum": list(GROUPS)}, "month": MONTH, "cloud": CLOUD, "team": TEAM,
        "service": SERVICE, "sort_by": {"type": "string", "enum": ["cost", "increase"],
                                        "description": "increase는 전월보다 많이 늘어난 순서"},
        "limit": {"type": "integer"}}, ["group_by"]),
    "get_budget": (get_budget, "팀별·전사 예산, 집행률, 초과 여부. 2026-03부터 산정된다.", {"month": MONTH, "team": TEAM}, []),
    "get_unusual_costs": (get_unusual_costs, "평소보다 하루 사용료가 크게 뛴 이상 비용 목록과 건수", {"month": MONTH}, []),
    "get_daily_costs": (get_daily_costs, "한 달 중 비용이 가장 많았던 날", {
        "month": MONTH, "cloud": CLOUD, "team": TEAM, "limit": {"type": "integer"}}, ["month"]),
}


def run_tool(name, arguments):
    """AI가 고른 기능을 실행한다. 설명서에 없는 기능이나 조건은 거부한다."""
    if name not in TOOLS:
        return [{"오류": f"없는 기능: {name}"}]
    function, _, properties, _ = TOOLS[name]
    for key, value in arguments.items():
        if key not in properties or value not in properties[key].get("enum", [value]):
            return [{"오류": f"사용할 수 없는 조건: {key}={value}"}]
    conn = connect_read_only()
    try:
        return function(conn, **arguments)
    finally:
        conn.close()
