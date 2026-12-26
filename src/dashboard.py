"""7단계: 비용 대시보드. 실행: .venv\\Scripts\\streamlit.exe run src\\dashboard.py"""
import altair as alt
import pandas as pd
import streamlit as st

from db import connect
from detect import MIN_INCREASE, THRESHOLD, daily_usage, find_spikes

WARNING_RATE = 0.9      # 예산의 90%를 넘으면 "주의"
CLOUD_COLORS = alt.Scale(domain=["AWS", "GCP"], range=["#257de0", "#f47230"])
KIND_COLORS = alt.Scale(domain=["사용료", "구독료", "세금"], range=["#00b894", "#f2a600", "#8a8a8a"])

COSTS = """
SELECT c.charge_date, UPPER(c.cloud) AS cloud, c.team, c.service,
       CASE c.charge_category WHEN 'Usage' THEN '사용료' WHEN 'Purchase' THEN '구독료' ELSE '세금' END AS kind,
       SUM(c.effective_cost) AS cost
FROM cost_clean c
GROUP BY c.charge_date, c.cloud, c.team, c.service, c.charge_category
"""


@st.cache_data(ttl=600)      # 10분 동안은 MySQL에 다시 묻지 않는다
def load_costs():
    conn = connect("raw")
    cursor = conn.cursor()
    cursor.execute(COSTS)
    costs = pd.DataFrame(cursor.fetchall(), columns=cursor.column_names)
    cursor.execute("SELECT team, monthly_budget FROM team")
    budgets = {team: float(budget) for team, budget in cursor.fetchall()}
    conn.close()
    costs["cost"] = costs["cost"].astype(float)
    costs["charge_date"] = pd.to_datetime(costs["charge_date"])
    return costs, budgets


@st.cache_data(ttl=600)
def load_spikes(name):
    conn = connect(name)
    spikes = find_spikes(daily_usage(conn))
    conn.close()
    return spikes


def budget_status(rate):
    """예산 집행률을 세 단계로 나눈다. 예산이 없는 팀은 비교하지 않는다."""
    if pd.isna(rate):
        return "예산 없음"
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
st.caption("2026년 5월 · AWS, GCP · 단위 USD · 가상 데이터 기준")

costs, budgets = load_costs()
spikes = load_spikes("raw")

# 1. 핵심 요약: 필터와 상관없이 전사 기준
company_total = costs["cost"].sum()
company_budget = sum(budgets.values())
gap = company_total - company_budget
team_total = costs.groupby("team")["cost"].sum()
over = [t for t in team_total.index if t in budgets and team_total[t] > budgets[t]]
subscription_share = costs.loc[costs["kind"] == "구독료", "cost"].sum() / company_total
with st.container(border=True):
    st.markdown(f"""**핵심 요약 (전사 기준)**
- **예산:** 총 비용 \\${company_total:,.0f}, 예산 \\${company_budget:,.0f}의 {company_total / company_budget:.1%}로 \\${abs(gap):,.0f} {"초과" if gap > 0 else "여유"}
- **예산 초과 팀:** {", ".join(over) if over else "없음"}
- **비용 구조:** 구독료가 전체의 {subscription_share:.1%}
- **확인 필요:** 평소 수준을 크게 벗어난 비용 {len(spikes)}건""")

# 필터: 주요 지표, 추이, 상위 서비스에 적용된다. 팀별 현황은 팀끼리 비교하도록 클라우드만 적용한다
left, right = st.columns(2)
cloud = left.selectbox("클라우드", ["전체", *sorted(costs["cloud"].unique())])
team = right.selectbox("팀", ["전체", *sorted(costs["team"].unique())])
view = costs
if cloud != "전체":
    view = view[view["cloud"] == cloud]
all_teams = view
if team != "전체":
    view = view[view["team"] == team]

# 2. 주요 지표
total = view["cost"].sum()
by_kind = view.groupby("kind")["cost"].sum()
budget = company_budget if team == "전체" else budgets.get(team)
tiles = st.columns(4)
tiles[0].metric("총 비용", f"${total:,.0f}", help=f"사용료, 구독료, 세금(${by_kind.get('세금', 0):,.0f})의 합계")
# 예산은 두 클라우드를 합친 금액이라 하나만 볼 때는 비교하지 않는다
tiles[1].metric("예산 집행률", f"{total / budget:.1%}" if cloud == "전체" and budget else "해당 없음",
                help="총 비용 ÷ 예산. 예산은 클라우드 합산 기준이라 클라우드를 선택하면 표시하지 않습니다.")
tiles[2].metric(f"사용료 (비중 {by_kind.get('사용료', 0) / total:.1%})", f"${by_kind.get('사용료', 0):,.0f}",
                help="사용량에 따라 청구되는 비용")
tiles[3].metric(f"구독료 (비중 {by_kind.get('구독료', 0) / total:.1%})", f"${by_kind.get('구독료', 0):,.0f}",
                help="사용량과 별개로 청구되는 비용")

# 3. 추이
st.subheader("일별 비용 추이")
usage_only = st.toggle("사용료만 표시", value=False)
trend = view[view["charge_date"] <= "2026-05-28"]
if usage_only:
    trend = trend[trend["kind"] == "사용료"]
trend = trend.groupby(["charge_date", "cloud"], as_index=False)["cost"].sum()
st.altair_chart(
    alt.Chart(trend).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=60)).encode(
        x=alt.X("charge_date:T", title=None, axis=alt.Axis(format="%m/%d", grid=False)),
        y=alt.Y("cost:Q", title="일 비용(USD)", scale=alt.Scale(zero=True)),
        color=alt.Color("cloud:N", title=None, scale=CLOUD_COLORS, legend=alt.Legend(orient="top")),
        tooltip=[alt.Tooltip("charge_date:T", title="날짜", format="%m/%d"),
                 alt.Tooltip("cloud:N", title="클라우드"),
                 alt.Tooltip("cost:Q", title="비용", format="$,.0f")],
    ).properties(height=280),
    width="stretch",
)
st.caption("29~31일은 월 단위 요금의 일할 금액만 집계되어 추이에서 제외했습니다. 총 비용에는 포함됩니다.")

# 4. 상위 서비스
left, right = st.columns(2, gap="large")
with left:
    st.subheader("비용 상위 5개 서비스")
    services = view.assign(service=view["cloud"] + " " + view["service"])
    top = services.groupby("service")["cost"].sum().nlargest(5)
    bars = services[services["service"].isin(top.index)].groupby(["service", "kind"], as_index=False)["cost"].sum()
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

# 5. 팀별 예산
with right:
    st.subheader("팀별 예산 집행 현황")
    teams = all_teams.pivot_table(index="team", columns="cloud", values="cost", aggfunc="sum", fill_value=0)
    teams["합계"] = teams.sum(axis=1)
    if cloud == "전체":
        teams["예산"] = teams.index.map(budgets)
        teams["집행률"] = teams["합계"] / teams["예산"]
        teams["상태"] = [budget_status(rate) for rate in teams["집행률"]]
    teams = teams.sort_values("합계", ascending=False).rename_axis("팀")
    money = teams.columns.difference(["집행률", "상태"])
    st.dataframe(teams.style.format("${:,.0f}", subset=money)
                 .format("{:.1%}", subset=teams.columns.intersection(["집행률"])), width="stretch")
    st.caption("팀 선택과 관계없이 전체 팀을 표시합니다. "
               f"상태: {WARNING_RATE:.0%} 이하 정상, 100% 이하 주의, 100% 초과는 초과. 예산은 가상 값입니다.")

# 6. 이상 비용: 필터와 상관없이 전체 서비스를 검사
st.subheader("이상 비용 탐지")
if spikes:
    st.dataframe(spike_table(spikes), hide_index=True, width="stretch")
else:
    st.info("평소 수준을 크게 벗어난 비용이 없습니다.")
st.caption("전체 클라우드와 팀의 사용료 기준입니다. 원인은 담당 팀 확인이 필요합니다.")

with st.expander("탐지 기준과 정확도 검증"):
    st.markdown(f"""서비스별 월간 중앙값을 평소 수준으로 보고, 평소 변동 폭의 {THRESHOLD}배를 넘으면서 {MIN_INCREASE}달러 이상 증가한 날을 표시합니다.

급증 3건을 의도적으로 넣은 별도 데이터로 검증한 결과입니다. **2건을 탐지하고 1건을 놓쳤으며, 1건을 잘못 탐지했습니다.**""")
    st.dataframe(spike_table(load_spikes("planted")), hide_index=True, width="stretch")

with st.expander("용어 정의"):
    st.markdown("""
- **사용료**: 사용량에 따라 청구되는 비용(예: 서버 가동 시간)
- **구독료**: 사용량과 별개로 청구되는 비용(예: 서비스 구독 요금)
- **예산 집행률**: 총 비용 ÷ 예산. 100%를 넘으면 예산 초과
- **이상 비용**: 하루 사용료가 해당 서비스의 평소 수준을 크게 벗어난 경우
""")
