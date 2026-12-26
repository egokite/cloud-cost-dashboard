"""6단계: 서비스별 하루 사용료가 평소보다 크게 뛴 날을 찾고, 정답표와 비교한다.

평소 값 = 28일의 중앙값. 평균과 달리 급증 하루에 끌려 올라가지 않는다.
출렁임 = 중앙값에서 떨어진 거리들의 중앙값(MAD) x 1.4826. 표준편차와 비슷한 크기로 맞춘 값이다.
급증   = (비용 - 평소 값) / 출렁임 > 3.5 이고, 늘어난 금액이 100달러 이상
"""
from collections import defaultdict
from pathlib import Path
from statistics import median

from clean import read_csv
from db import connect

THRESHOLD = 3.5
MIN_INCREASE = 100

DAILY_USAGE = """
SELECT cloud, service, charge_date, SUM(effective_cost)
FROM cost_clean
WHERE charge_category = 'Usage' AND charge_date <= '2026-05-28'
GROUP BY cloud, service, charge_date
"""


def daily_usage(conn):
    """{(클라우드, 서비스): {날짜: 하루 사용료}}"""
    cursor = conn.cursor()
    cursor.execute(DAILY_USAGE)
    series = defaultdict(dict)
    for cloud, service, day, cost in cursor.fetchall():
        series[cloud, service][day] = float(cost)
    return series


def find_spikes(series, threshold=THRESHOLD, min_increase=MIN_INCREASE):
    spikes = []
    for (cloud, service), costs in series.items():
        usual = median(costs.values())
        spread = 1.4826 * median(abs(c - usual) for c in costs.values())
        for day, cost in costs.items():
            increase = cost - usual
            if increase >= min_increase and increase > threshold * spread:
                spikes.append({"cloud": cloud, "service": service, "date": str(day), "cost": cost,
                               "usual": usual, "increase": increase,
                               "score": increase / spread if spread else float("inf")})
    return sorted(spikes, key=lambda s: -s["increase"])


def spike_key(s):
    return s["cloud"], s["service"], s["date"]


def spike_table(spikes, planted):
    lines = ["| 날짜 | 클라우드 | 서비스 | 평소 | 그날 | 증가액 | 점수 | 심은 급증인가 |", "|---|---|---|---|---|---|---|---|"]
    for s in spikes:
        lines.append(f"| {s['date']} | {s['cloud']} | {s['service']} | {s['usual']:,.2f} | {s['cost']:,.2f} "
                     f"| {s['increase']:,.2f} | {s['score']:.1f} | {'예' if spike_key(s) in planted else '아니오'} |")
    return "\n".join(lines) if spikes else "없음"


def main():
    answers = [a for a in read_csv("data/planted/answers.csv") if a["type"] == "spike"]
    planted = {(a["cloud"], a["detail"], a["date"]): a for a in answers}
    series = {}
    for name in ("raw", "planted"):
        conn = connect(name)
        series[name] = daily_usage(conn)
        conn.close()

    spikes = find_spikes(series["planted"])
    found = {spike_key(s) for s in spikes}
    text = f"""# 급증 탐지 결과 (6단계)

`src/detect.py`가 만든 파일이다. 규칙: 점수 {THRESHOLD} 초과, 증가액 {MIN_INCREASE}달러 이상.

## 심은 급증 {len(planted)}건 중 {len(found & set(planted))}건 찾음, 잘못 찾음 {len(found - set(planted))}건

| 심은 급증 | 크기 | 추가된 금액 | 결과 |
|---|---|---|---|
"""
    for key, a in planted.items():
        text += f"| {' / '.join(key)} | {a['multiplier']}배 | {a['added_cost']} | {'찾음' if key in found else '놓침'} |\n"
    text += f"\n## 오류를 심은 복사본에서 찾은 급증\n\n{spike_table(spikes, planted)}\n"
    text += f"\n## 원본에서 찾은 급증\n\n{spike_table(find_spikes(series['raw']), {})}\n"

    text += "\n## 기준을 바꾸면 (참고용, 규칙은 바꾸지 않음)\n\n| 점수 기준 | 최소 증가액 | 찾음 | 잘못 찾음 |\n|---|---|---|---|\n"
    for threshold in (2, 2.5, 3, 3.5, 4, 5):
        for minimum in (0, MIN_INCREASE):
            keys = {spike_key(s) for s in find_spikes(series["planted"], threshold, minimum)}
            text += f"| {threshold} | {minimum} | {len(keys & set(planted))} | {len(keys - set(planted))} |\n"

    Path("docs/spike_results.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
