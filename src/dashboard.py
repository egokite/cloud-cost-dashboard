"""대시보드(7단계, 12단계에서 6개월로 확장). 실행: .venv\\Scripts\\streamlit.exe run src\\dashboard.py"""
import altair as alt
import pandas as pd
import streamlit as st

from analyze import read_queries
from db import connect
from detect import MIN_INCREASE, THRESHOLD, spike_key
from detect_months import MULTIPLIERS, WINDOW, daily_usage, find_spikes, plant

WARNING_RATE = 0.9      # 예산의 90%를 넘으면 "주의"
CLOUD_COLORS = alt.Scale(domain=["AWS", "GCP"], range=["#257de0", "#f47230"])
KIND_COLORS = alt.Scale(domain=["사용료", "구독료", "세금"], range=["#00b894", "#f2a600", "#8a8a8a"])

COSTS = """
SELECT charge_date, DATE_FORMAT(charge_date, '%Y-%m') AS month, UPPER(cloud) AS cloud, team, service,
       CASE charge_category WHEN 'Usage' THEN '사용료' WHEN 'Purchase' THEN '구독료' ELSE '세금' END AS kind,
       SUM(effective_cost) AS cost
FROM cost_clean
GROUP BY charge_date, month, cloud, team, service, kind
"""


@st.cache_data(ttl=600)      # 10분 동안은 MySQL에 다시 묻지 않는다
def load_data():
    """비용, 팀별 월 예산, 하루 사용료를 한 번에 읽는다."""
    conn = connect("months")
    cursor = conn.cursor()
    cursor.execute(COSTS)
    costs = pd.DataFrame(cursor.fetchall(), columns=cursor.column_names)
    cursor.execute(read_queries("sql/monthly.sql")["2. 팀별 월 비용과 예산"])
    budgets = pd.DataFrame(cursor.fetchall(), columns=cursor.column_names)
    series = daily_usage(conn)
    conn.close()
    costs["cost"] = costs["cost"].astype(float)
    costs["charge_date"] = pd.to_datetime(costs["charge_date"])
    budgets["budget"] = budgets["budget"].astype(float)
    return costs, budgets, dict(series)


def change(now, before):
    """전월 대비 증감률을 글자로 만든다. 지난달이 없으면 None."""
    return f"{now / before - 1:+.1%}" if before else None


def budget_status(rate):
    if pd.isna(rate):
        return "산정 불가"
    if rate > 1:
        return "초과"
    return "주의" if rate > WARNING_RATE else "정상"


def spike_table(spikes):
    """급증 목록을 화면에 보여줄 표로 바꾼다."""
    table = pd.DataFrame(spikes)
    table["times"] = table["cost"] / table["usual"]
    table["cloud"] = table["cloud"].str.upper()
    table = table[["date", "cloud", "service", "usual", "cost", "increase", "times"]]
    table.columns = ["발생일", "클라우드", "서비스", "평소 일 비용", "당일 비용", "증가액", "평소 대비"]
    money = ["평소 일 비용", "당일 비용", "증가액"]
    return table.style.format("${:,.0f}", subset=money).format("{:.1f}배", subset=["평소 대비"])


st.set_page_config(page_title="클라우드 비용 현황", layout="wide")
st.title("클라우드 비용 현황")
st.caption("AWS, GCP · 단위 USD · 가상 데이터 기준(월별 증가 추세는 가정한 값)")

costs, budgets, series = load_data()
months = sorted(costs["month"].unique())
spikes = find_spikes(series)

# 필터: 핵심 요약과 이상 비용에는 월만, 팀별 현황에는 월과 클라우드만 적용한다
boxes = st.columns(3)
month = boxes[0].selectbox("기준 월", months[::-1])
cloud = boxes[1].selectbox("클라우드", ["전체", *sorted(costs["cloud"].unique())])
team = boxes[2].selectbox("팀", ["전체", *sorted(costs["team"].unique())])
last_month = months[months.index(month) - 1] if month != months[0] else None

all_teams = costs if cloud == "전체" else costs[costs["cloud"] == cloud]
history = all_teams if team == "전체" else all_teams[all_teams["team"] == team]
view = history[history["month"] == month]
before = history[history["month"] == last_month]
budget = budgets[budgets["month"] == month].set_index("team")["budget"]
month_spikes = [s for s in spikes if s["date"].startswith(month)]

# 1. 핵심 요약: 전사 기준
company = costs[costs["month"] == month]
company_before = costs[costs["month"] == last_month]
company_total = company["cost"].sum()
lines = []
if last_month:
    by_service = (company.groupby(["cloud", "service"])["cost"].sum()
                  - company_before.groupby(["cloud", "service"])["cost"].sum())
    top_cloud, top_service = by_service.idxmax()
    lines.append(f"**비용:** 총 ${company_total:,.0f}, 전월 대비 {change(company_total, company_before['cost'].sum())}")
    lines.append(f"**최대 증가 서비스:** {top_cloud} {top_service}, 전월보다 ${by_service.max():,.0f} 증가")
else:
    lines.append(f"**비용:** 총 ${company_total:,.0f} (첫 달이라 전월 비교 없음)")
if len(budget):
    gap = company_total - budget.sum()
    over = [t for t, cost in company.groupby("team")["cost"].sum().items() if cost > budget[t]]
    lines.append(f"**예산:** ${budget.sum():,.0f}의 {company_total / budget.sum():.1%}로 "
                 f"${abs(gap):,.0f} {'초과' if gap > 0 else '여유'} (초과 팀: {', '.join(over) or '없음'})")
else:
    lines.append("**예산:** 직전 3개월 데이터가 없어 산정 불가")
lines.append(f"**확인 필요:** 평소 수준을 크게 벗어난 비용 {len(month_spikes)}건" if last_month
             else "**이상 비용:** 비교할 과거 데이터가 없어 검사하지 않음")
with st.container(border=True):
    st.markdown(f"**{month} 핵심 요약 (전사 기준)**\n" + "\n".join(f"- {line}" for line in lines).replace("$", "\\$"))

# 2. 주요 지표
total, total_before = view["cost"].sum(), before["cost"].sum()
kind_now, kind_before = (d.groupby("kind")["cost"].sum() for d in (view, before))
tiles = st.columns(4)
tiles[0].metric("총 비용", f"${total:,.0f}", change(total, total_before), delta_color="inverse",
                help="사용료, 구독료, 세금의 합계. 아래 작은 숫자는 전월 대비 증감률입니다.")
# 예산은 두 클라우드를 합친 금액이라 하나만 볼 때는 비교하지 않는다
team_budget = budget.sum() if team == "전체" else budget.get(team, 0)
tiles[1].metric("예산 집행률", f"{total / team_budget:.1%}" if cloud == "전체" and team_budget else "해당 없음",
                help="총 비용 ÷ 예산. 클라우드를 선택했거나 직전 3개월 데이터가 없으면 표시하지 않습니다.")
for tile, kind in zip(tiles[2:], ["사용료", "구독료"]):
    cost = kind_now.get(kind, 0)
    tile.metric(f"{kind} (비중 {cost / total:.1%})", f"${cost:,.0f}", change(cost, kind_before.get(kind, 0)),
                delta_color="inverse")

# 3. 월별, 일별 추이
left, right = st.columns(2, gap="large")
with left:
    st.subheader("월별 비용")
    monthly = history.groupby(["month", "cloud"], as_index=False)["cost"].sum()
    x = alt.X("month:N", title=None, axis=alt.Axis(labelAngle=0))
    bars = alt.Chart(monthly).mark_bar(size=24, stroke="white", strokeWidth=1).encode(
        x=x, y=alt.Y("cost:Q", title="월 비용(USD)", axis=alt.Axis(tickCount=5, format="~s")),
        color=alt.Color("cloud:N", title=None, scale=CLOUD_COLORS, legend=alt.Legend(orient="top")),
        tooltip=[alt.Tooltip("month:N", title="월"), alt.Tooltip("cloud:N", title="클라우드"),
                 alt.Tooltip("cost:Q", title="비용", format="$,.0f")])
    labels = alt.Chart(monthly.groupby("month", as_index=False)["cost"].sum()).mark_text(
        dy=-8, color="#191919").encode(x=x, y="cost:Q", text=alt.Text("cost:Q", format="$,.3s"))
    st.altair_chart((bars + labels).properties(height=280), width="stretch")
with right:
    st.subheader(f"{month} 일별 비용")
    daily = view[view["charge_date"].dt.day <= 28].groupby(["charge_date", "cloud"], as_index=False)["cost"].sum()
    st.altair_chart(
        alt.Chart(daily).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=60)).encode(
            x=alt.X("charge_date:T", title=None, axis=alt.Axis(format="%m/%d", grid=False, tickCount=7)),
            y=alt.Y("cost:Q", title="일 비용(USD)", scale=alt.Scale(zero=True)),
            color=alt.Color("cloud:N", title=None, scale=CLOUD_COLORS, legend=alt.Legend(orient="top")),
            tooltip=[alt.Tooltip("charge_date:T", title="날짜", format="%m/%d"),
                     alt.Tooltip("cloud:N", title="클라우드"),
                     alt.Tooltip("cost:Q", title="비용", format="$,.0f")],
        ).properties(height=280),
        width="stretch",
    )
    st.caption("29일 이후는 월 단위 요금의 일할 금액만 집계되어 제외했습니다. 월 비용에는 포함됩니다.")

# 4. 서비스
left, right = st.columns(2, gap="large")
named, named_before = (d.assign(service=d["cloud"] + " " + d["service"]) for d in (view, before))
service_total = named.groupby("service")["cost"].sum()
with left:
    st.subheader("비용 상위 5개 서비스")
    top = service_total.nlargest(5)
    bars = named[named["service"].isin(top.index)].groupby(["service", "kind"], as_index=False)["cost"].sum()
    bars["order"] = bars["kind"].map({"사용료": 0, "구독료": 1, "세금": 2})
    y = alt.Y("service:N", title=None, sort=list(top.index), axis=alt.Axis(labelLimit=220))
    chart = alt.Chart(bars).mark_bar(size=22, stroke="white", strokeWidth=1).encode(
        x=alt.X("cost:Q", title="비용(USD)", axis=alt.Axis(tickCount=4, format="~s")), y=y,
        color=alt.Color("kind:N", title=None, scale=KIND_COLORS, legend=alt.Legend(orient="top")),
        order="order:Q",
        tooltip=[alt.Tooltip("service:N", title="서비스"), alt.Tooltip("kind:N", title="종류"),
                 alt.Tooltip("cost:Q", title="비용", format="$,.0f")],
    )
    labels = alt.Chart(top.reset_index()).mark_text(align="left", dx=6, color="#191919").encode(
        x="cost:Q", y=y, text=alt.Text("cost:Q", format="$,.0f"))
    st.altair_chart((chart + labels).properties(height=280), width="stretch")
with right:
    st.subheader("전월보다 많이 늘어난 서비스")
    if last_month:
        rise = pd.DataFrame({"전월": named_before.groupby("service")["cost"].sum(), "당월": service_total}).fillna(0)
        rise["증가액"] = rise["당월"] - rise["전월"]
        rise = rise[rise["증가액"] > 0].nlargest(5, "증가액").rename_axis("서비스")
        st.dataframe(rise.style.format("${:,.0f}"), width="stretch")
    else:
        st.info("첫 달이라 비교할 전월 데이터가 없습니다.")

# 5. 팀별 예산
st.subheader("팀별 예산 집행 현황")
now = all_teams[all_teams["month"] == month]
teams = now.pivot_table(index="team", columns="cloud", values="cost", aggfunc="sum", fill_value=0)
teams["합계"] = teams.sum(axis=1)
money = list(teams.columns)
if last_month:
    teams["전월 대비"] = teams["합계"] / all_teams[all_teams["month"] == last_month].groupby("team")["cost"].sum() - 1
if cloud == "전체":
    teams["예산"] = teams.index.map(budget).astype(float)
    teams["집행률"] = teams["합계"] / teams["예산"]
    teams["상태"] = [budget_status(rate) for rate in teams["집행률"]]
    money.append("예산")
teams = teams.sort_values("합계", ascending=False).rename_axis("팀")
st.dataframe(teams.style.format("${:,.0f}", subset=money, na_rep="-")
             .format("{:+.1%}", subset=teams.columns.intersection(["전월 대비"]))
             .format("{:.1%}", subset=teams.columns.intersection(["집행률"]), na_rep="-"), width="stretch")
st.caption(f"예산은 팀별 직전 3개월 평균의 110%입니다. {WARNING_RATE:.0%} 이하 정상, 100% 이하 주의, 100% 초과는 초과입니다. "
           "팀 선택과 관계없이 전체 팀을 표시합니다.")

# 6. 이상 비용
st.subheader("이상 비용 탐지")
if month_spikes:
    st.dataframe(spike_table(month_spikes), hide_index=True, width="stretch")
elif last_month:
    st.info("평소 수준을 크게 벗어난 비용이 없습니다.")
else:
    st.info("첫 달은 비교할 과거 데이터가 없어 검사하지 않습니다.")
st.caption("전체 클라우드와 팀의 사용료 기준입니다. 원인은 담당 팀 확인이 필요합니다.")

with st.expander("탐지 기준과 정확도 검증"):
    planted, answers = plant(series)
    found = {spike_key(s) for s in find_spikes(planted)}
    st.markdown(f"""서비스별 직전 {WINDOW}일치 사용료의 중앙값을 평소 수준으로 보고, 평소 변동 폭의 {THRESHOLD}배를 넘으면서 {MIN_INCREASE}달러 이상 증가한 날을 표시합니다.

급증 {len(answers)}건을 의도적으로 넣은 시험에서 **{len(found & set(answers))}건을 탐지하고 {len(set(answers) - found)}건을 놓쳤으며, {len(found - set(answers))}건을 잘못 탐지했습니다.**""")
    results = pd.DataFrame([{"급증 크기": f"{t}배", "시험": sum(a[0] == t for a in answers.values()),
                             "탐지": sum(a[0] == t and k in found for k, a in answers.items())} for t in MULTIPLIERS])
    st.dataframe(results, hide_index=True)

with st.expander("용어 정의"):
    st.markdown("""
- **사용료**: 사용량에 따라 청구되는 비용(예: 서버 가동 시간)
- **구독료**: 사용량과 별개로 청구되는 비용(예: 서비스 구독 요금)
- **예산 집행률**: 총 비용 ÷ 예산. 100%를 넘으면 예산 초과
- **이상 비용**: 하루 사용료가 해당 서비스의 평소 수준을 크게 벗어난 경우
""")
