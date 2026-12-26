"""7단계: 비용 대시보드. 실행: .venv\\Scripts\\streamlit.exe run src\\dashboard.py"""
import altair as alt
import pandas as pd
import streamlit as st

from db import connect
from detect import MIN_INCREASE, THRESHOLD, daily_usage, find_spikes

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


st.set_page_config(page_title="클라우드 비용 대시보드", layout="wide")
st.title("AWS·GCP 비용 대시보드")
st.caption("2026년 5월, USD. 가상 데이터이므로 어느 클라우드가 더 싼지 비교하는 용도가 아닙니다.")

costs, budgets = load_costs()

# 필터: 아래 요약, 추이, 상위 서비스, 팀별 표에 모두 적용된다
left, right = st.columns(2)
cloud = left.selectbox("클라우드", ["전체", *sorted(costs["cloud"].unique())])
team = right.selectbox("팀", ["전체", *sorted(costs["team"].unique())])
view = costs
if cloud != "전체":
    view = view[view["cloud"] == cloud]
if team != "전체":
    view = view[view["team"] == team]

# 1. 요약
total = view["cost"].sum()
by_kind = view.groupby("kind")["cost"].sum()
tiles = st.columns(4)
tiles[0].metric("총 비용", f"${total:,.0f}")
for tile, kind in zip(tiles[1:], ["사용료", "구독료", "세금"]):
    cost = by_kind.get(kind, 0)
    tile.metric(f"{kind} ({cost / total:.1%})", f"${cost:,.0f}")

# 2. 추이
st.subheader("일별 추이")
usage_only = st.toggle("사용료만 보기", value=False, help="구독료는 결제일마다 크게 출렁입니다.")
trend = view[view["charge_date"] <= "2026-05-28"]
if usage_only:
    trend = trend[trend["kind"] == "사용료"]
trend = trend.groupby(["charge_date", "cloud"], as_index=False)["cost"].sum()
st.altair_chart(
    alt.Chart(trend).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=60)).encode(
        x=alt.X("charge_date:T", title=None, axis=alt.Axis(format="%m/%d", grid=False)),
        y=alt.Y("cost:Q", title="하루 비용(USD)", scale=alt.Scale(zero=True)),
        color=alt.Color("cloud:N", title=None, scale=CLOUD_COLORS, legend=alt.Legend(orient="top")),
        tooltip=[alt.Tooltip("charge_date:T", title="날짜", format="%m/%d"),
                 alt.Tooltip("cloud:N", title="클라우드"),
                 alt.Tooltip("cost:Q", title="비용", format="$,.0f")],
    ).properties(height=280),
    width="stretch",
)
st.caption("29~31일은 한 달 요금을 나눈 금액만 있어 추이에서 뺐습니다. 위 총 비용에는 들어 있습니다.")

# 3. 상위 서비스
left, right = st.columns(2, gap="large")
with left:
    st.subheader("상위 5개 서비스")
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

# 4. 팀별 비용
with right:
    st.subheader("팀별 비용")
    teams = view.pivot_table(index="team", columns="cloud", values="cost", aggfunc="sum", fill_value=0)
    teams["합계"] = teams.sum(axis=1)
    if cloud == "전체":      # 예산은 두 클라우드를 합친 금액이라 하나만 볼 때는 비교하지 않는다
        teams["예산"] = teams.index.map(budgets)
        teams["예산 대비"] = teams["합계"] / teams["예산"]
    teams = teams.sort_values("합계", ascending=False).rename_axis("팀")
    st.dataframe(teams.style.format("${:,.0f}").format("{:.1%}", subset=teams.columns.intersection(["예산 대비"])),
                 width="stretch")
    st.caption("예산은 연습용으로 정한 가상 값입니다. 팀 이름은 청구 데이터의 Owner 태그입니다.")

# 5. 급증 목록 (필터와 상관없이 전체 서비스를 검사)
st.subheader("급증 목록")
source = st.radio("검사할 데이터", ["원본", "급증 3건을 심은 시험용 복사본"], horizontal=True)
spikes = load_spikes("raw" if source == "원본" else "planted")
if spikes:
    table = pd.DataFrame(spikes)[["date", "cloud", "service", "usual", "cost", "increase", "score"]]
    table["cloud"] = table["cloud"].str.upper()
    table.columns = ["날짜", "클라우드", "서비스", "평소 하루", "그날", "증가액", "점수"]
    money = ["평소 하루", "그날", "증가액"]
    st.dataframe(table.style.format("${:,.0f}", subset=money).format("{:.1f}", subset=["점수"]),
                 hide_index=True, width="stretch")
else:
    st.info("기준을 넘은 급증이 없습니다.")
st.caption(f"사용료만 검사합니다. 서비스의 평소 출렁임보다 {THRESHOLD}배 넘게 벗어나고 {MIN_INCREASE}달러 이상 늘어난 날입니다. "
           "위의 클라우드·팀 필터는 적용되지 않습니다.")
