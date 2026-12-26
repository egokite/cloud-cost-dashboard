"""대시보드(7단계, 12단계에서 6개월로 확장). 실행: .venv\\Scripts\\streamlit.exe run src\\dashboard.py"""
import os

import altair as alt
import pandas as pd
import streamlit as st

from analyze import read_queries
from chatbot import ask
from db import connect
from detect import MIN_INCREASE, THRESHOLD, spike_key
from detect_months import MULTIPLIERS, WINDOW, daily_usage, find_spikes, plant
from names import TEAM_NAMES, month_name, service_name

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
    costs["service"] = costs["service"].map(service_name)
    costs["charge_date"] = pd.to_datetime(costs["charge_date"])
    budgets["budget"] = budgets["budget"].astype(float)
    return costs, budgets, dict(series)


def moved(now, before):
    """증감을 문장으로 쓴다. 예: 6.3% 증가"""
    rate = now / before - 1
    return f"{abs(rate):.1%} {'증가' if rate >= 0 else '감소'}"


def change(now, before):
    """전월 대비 증감률을 글자로 만든다. 지난달이 없으면 None."""
    return f"{now / before - 1:+.1%}" if before else None


def budget_status(rate):
    if pd.isna(rate):
        return "미산정"
    if rate > 1:
        return "초과"
    return "주의" if rate > WARNING_RATE else "정상"


def spike_table(spikes):
    """급증 목록을 화면에 보여줄 표로 바꾼다."""
    table = pd.DataFrame(spikes)
    table["times"] = table["cost"] / table["usual"]
    table["cloud"] = table["cloud"].str.upper()
    table["service"] = table["service"].map(service_name)
    table = table[["date", "cloud", "service", "usual", "cost", "increase", "times"]]
    table.columns = ["발생일", "클라우드", "서비스", "기준 비용", "발생 비용", "증가액", "기준 대비"]
    money = ["기준 비용", "발생 비용", "증가액"]
    return table.style.format("${:,.0f}", subset=money).format("{:.1f}배", subset=["기준 대비"])


EXAMPLES = ["5월에 예산을 초과한 팀은?", "5월에 비용이 가장 많이 늘어난 서비스는?", "5월에 이상 비용이 있었나요?"]


@st.fragment      # 질문할 때 챗봇만 다시 그리고, 보고서는 그대로 둔다
def chat_panel():
    st.subheader("Chatbot", help="질문과 조회 결과는 Google Gemini로 전송됩니다.")
    if not os.getenv("GEMINI_API_KEY"):
        st.info("API 키가 필요합니다.")
        return
    chats = st.session_state.setdefault("chats", [])      # [(질문, 답변, 조회 내역)]
    question = st.chat_input("질문을 입력하세요")
    examples = st.empty()
    if not chats and not question:                        # 예시는 첫 질문 전에만 보여준다
        with examples.container():
            for example in EXAMPLES:
                if st.button(example, width="stretch"):
                    question = example
    if question:
        examples.empty()
        with st.spinner("조회 중"):
            try:
                answer, lookups = ask(question, [(q, a) for q, a, _ in chats])
            except Exception as error:      # 챗봇 오류가 보고서 화면까지 멈추지 않게 한다
                busy = getattr(error, "code", None) == 429
                st.error("사용 한도 초과. 1분 뒤 다시 시도해 주세요." if busy else "답변 실패. 다시 시도해 주세요.")
            else:
                chats.append((question, answer, lookups))
    for question, answer, lookups in reversed(chats):      # 최근 질문을 위에 둔다
        st.markdown(f"**{question}**".replace("$", "\\$"))
        st.write(answer.replace("$", "\\$"))
        if lookups:
            with st.expander("근거"):
                for _, _, rows in lookups:
                    st.dataframe(pd.DataFrame(rows), hide_index=True)


st.set_page_config(page_title="클라우드 비용 보고서", layout="wide")
# Streamlit은 페이지를 영어로 표시한다. 브라우저가 한국어를 다시 번역해 문장을 망가뜨리지 않게 막는다.
st.iframe("""<script>
const page = window.parent.document;
page.documentElement.lang = "ko";
page.documentElement.translate = false;
page.head.insertAdjacentHTML("beforeend", '<meta name="google" content="notranslate">');
</script>""", height=1)
st.title("클라우드 비용 보고서")
st.caption("대상: AWS, GCP | 단위: USD | 본 보고서는 가상 데이터로 작성되었으며, 월별 증가 추세는 가정치입니다.")

costs, budgets, series = load_data()
months = sorted(costs["month"].unique())
spikes = find_spikes(series)
with st.sidebar:
    chat_panel()

# 필터: 핵심 요약과 이상 비용에는 월만, 팀별 현황에는 월과 클라우드만 적용한다
boxes = st.columns(3)
month = boxes[0].selectbox("기준 월", months[::-1], format_func=month_name)
cloud = boxes[1].selectbox("클라우드", ["전체", *sorted(costs["cloud"].unique())])
team = boxes[2].selectbox("부서", ["전체", *sorted(costs["team"].unique())], format_func=lambda t: TEAM_NAMES.get(t, t))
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
headline = f"{month_name(month)} 클라우드 비용 ${company_total:,.0f}"
lines = []
if last_month:
    total_before = company_before["cost"].sum()
    kinds, kinds_before = (d.groupby("kind")["cost"].sum() for d in (company, company_before))
    by_service = company.groupby("service")["cost"].sum() - company_before.groupby("service")["cost"].sum()
    headline += f", 전월 대비 {moved(company_total, total_before)}"
    lines.append(f"**증감 요인:** 구독료 {moved(kinds['구독료'], kinds_before['구독료'])}, "
                 f"사용료 {moved(kinds['사용료'], kinds_before['사용료'])}. "
                 f"증가액이 가장 큰 서비스는 {by_service.idxmax()}(+${by_service.max():,.0f})")
if len(budget):
    gap = company_total - budget.sum()
    over = [TEAM_NAMES.get(t, t) for t, cost in company.groupby("team")["cost"].sum().items() if cost > budget[t]]
    lines.append(f"**예산 집행:** 예산 ${budget.sum():,.0f} 대비 ${abs(gap):,.0f} {'초과' if gap > 0 else '여유'}"
                 f"(집행률 {company_total / budget.sum():.1%}). "
                 + (f"예산 초과 부서: {', '.join(over)}" if over else "전 부서 예산 내 집행"))
else:
    lines.append("**예산 집행:** 산정 기준인 직전 3개월 실적이 없어 미산정")
if not last_month:
    lines.append("**이상 비용:** 비교 기준 기간이 없어 점검 대상에서 제외")
elif month_spikes:
    lines.append(f"**이상 비용:** {len(month_spikes)}건 탐지, 담당 부서의 원인 확인 필요")
else:
    lines.append("**이상 비용:** 탐지된 항목 없음")
with st.container(border=True):
    st.markdown((f"#### {headline}\n" + "\n".join(f"- {line}" for line in lines)).replace("$", "\\$"))

# 2. 주요 지표
total, total_before = view["cost"].sum(), before["cost"].sum()
kind_now, kind_before = (d.groupby("kind")["cost"].sum() for d in (view, before))
tiles = st.columns(4)
tiles[0].metric("총 비용", f"${total:,.0f}", change(total, total_before), delta_color="inverse",
                help="사용료, 구독료, 세금 합계. 하단은 전월 대비 증감률.")
# 예산은 두 클라우드를 합친 금액이라 하나만 볼 때는 비교하지 않는다
team_budget = budget.sum() if team == "전체" else budget.get(team, 0)
tiles[1].metric("예산 집행률", f"{total / team_budget:.1%}" if cloud == "전체" and team_budget else "미산정",
                help="총 비용 ÷ 예산. 예산은 클라우드 통합 기준이며 직전 3개월 실적이 있어야 산정됩니다.")
for tile, kind in zip(tiles[2:], ["사용료", "구독료"]):
    cost = kind_now.get(kind, 0)
    tile.metric(f"{kind} (비중 {cost / total:.1%})", f"${cost:,.0f}", change(cost, kind_before.get(kind, 0)),
                delta_color="inverse")

# 3. 월별, 일별 추이
left, right = st.columns(2, gap="large")
with left:
    st.subheader("월별 비용 추이")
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
    st.subheader(f"일별 비용 추이 ({month_name(month)})")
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
    st.caption("29일 이후는 월정액 배분액만 반영되어 그래프에서 제외. 월 합계에는 포함.")

# 4. 서비스
left, right = st.columns(2, gap="large")
service_total = view.groupby("service")["cost"].sum()
with left:
    st.subheader("서비스별 비용 상위 5")
    top = service_total.nlargest(5)
    bars = view[view["service"].isin(top.index)].groupby(["service", "kind"], as_index=False)["cost"].sum()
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
    st.subheader("전월 대비 증가 상위 5")
    if last_month:
        rise = pd.DataFrame({"전월": before.groupby("service")["cost"].sum(), "당월": service_total}).fillna(0)
        rise["증가액"] = rise["당월"] - rise["전월"]
        rise = rise[rise["증가액"] > 0].nlargest(5, "증가액").rename_axis("서비스")
        st.dataframe(rise.style.format("${:,.0f}"), width="stretch")
    else:
        st.info("전월 실적이 없어 비교할 수 없습니다.")

# 5. 팀별 예산
st.subheader("부서별 예산 집행 현황")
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
teams = teams.sort_values("합계", ascending=False).rename(index=TEAM_NAMES).rename_axis("부서")
st.dataframe(teams.style.format("${:,.0f}", subset=money, na_rep="-")
             .format("{:+.1%}", subset=teams.columns.intersection(["전월 대비"]))
             .format("{:.1%}", subset=teams.columns.intersection(["집행률"]), na_rep="-"), width="stretch")
st.caption(f"예산: 부서별 직전 3개월 평균 비용의 110%. 상태 기준: 정상({WARNING_RATE:.0%} 이하), 주의(100% 이하), 초과(100% 초과). "
           "부서 선택과 무관하게 전 부서 표시.")

# 6. 이상 비용
st.subheader("이상 비용 탐지 내역")
if month_spikes:
    st.dataframe(spike_table(month_spikes), hide_index=True, width="stretch")
elif last_month:
    st.info("탐지된 이상 비용이 없습니다.")
else:
    st.info("비교 기준 기간이 없어 점검 대상에서 제외했습니다.")
st.caption(f"전사 일별 사용료 기준. 기준 비용은 해당 서비스의 직전 {WINDOW}일치 중앙값.")

with st.expander("탐지 기준 및 정확도"):
    planted, answers = plant(series)
    found = {spike_key(s) for s in find_spikes(planted)}
    st.markdown(f"""- **탐지 기준:** 서비스별 직전 {WINDOW}일치 사용료의 중앙값을 기준 비용으로 설정하고, 평상시 변동 폭의 {THRESHOLD}배를 넘으면서 {MIN_INCREASE}달러 이상 증가한 날을 이상 비용으로 분류
- **검증 결과:** 급증 {len(answers)}건을 임의로 삽입한 시험에서 {len(found & set(answers))}건 탐지, {len(set(answers) - found)}건 미탐지, {len(found - set(answers))}건 오탐지""")
    results = pd.DataFrame([{"급증 규모": f"{t}배", "삽입": sum(a[0] == t for a in answers.values()),
                             "탐지": sum(a[0] == t and k in found for k, a in answers.items())} for t in MULTIPLIERS])
    st.dataframe(results, hide_index=True)

with st.expander("용어 정의"):
    st.markdown("""
- **사용료:** 사용량에 비례하여 청구되는 비용(예: 서버 가동 시간)
- **구독료:** 사용량과 별도로 청구되는 비용(예: 서비스 구독 요금)
- **예산 집행률:** 예산 대비 총 비용의 비율
- **이상 비용:** 일별 사용료가 해당 서비스의 평상시 수준을 크게 벗어난 항목
""")
