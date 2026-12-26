"""11단계: 6개월 데이터에서 급증을 찾는다. 평소 값은 그날 직전 28일치 비용의 중앙값이다.

기준(점수 3.5 초과, 100달러 이상 증가)은 6단계와 같다.
정확도는 급증 60건을 메모리에서만 심어 잰다. MySQL의 데이터는 바꾸지 않는다.
"""
import random
from collections import defaultdict
from pathlib import Path
from statistics import median

from db import connect
from detect import MIN_INCREASE, THRESHOLD, spike_key

WINDOW = 28
SEED = 42
MULTIPLIERS = [3, 5, 10]
PER_MULTIPLIER = 20

# 29일 이후는 나눈 금액만 있어 뺀다. 여러 날로 나눈 월 단위 요금은 하루에 급증할 수 없어 뺀다.
DAILY_USAGE = """
SELECT cloud, service, charge_date, SUM(effective_cost)
FROM cost_clean
WHERE charge_category = 'Usage' AND DAY(charge_date) <= 28
  AND (source_file, source_row) NOT IN (
      SELECT source_file, source_row FROM cost_clean
      GROUP BY source_file, source_row HAVING COUNT(*) > 1)
GROUP BY cloud, service, charge_date
ORDER BY charge_date
"""


def daily_usage(conn):
    """{(클라우드, 서비스): {날짜: 하루 사용료}}, 날짜순"""
    cursor = conn.cursor()
    cursor.execute(DAILY_USAGE)
    series = defaultdict(dict)
    for cloud, service, day, cost in cursor.fetchall():
        series[cloud, service][str(day)] = float(cost)
    return series


def find_spikes(series):
    spikes = []
    for (cloud, service), costs in series.items():
        days = list(costs)
        for i in range(WINDOW, len(days)):       # 처음 28일은 비교할 과거가 없어 건너뛴다
            past = [costs[d] for d in days[i - WINDOW:i]]
            usual = median(past)
            spread = 1.4826 * median(abs(c - usual) for c in past)
            increase = costs[days[i]] - usual
            if increase >= MIN_INCREASE and increase > THRESHOLD * spread:
                spikes.append({"cloud": cloud, "service": service, "date": days[i], "cost": costs[days[i]],
                               "usual": usual, "increase": increase})
    return sorted(spikes, key=lambda s: s["date"])


def plant(series):
    """급증을 심은 복사본과 정답 {(클라우드, 서비스, 날짜): (배수, 추가 금액)}을 만든다."""
    copy = {key: dict(costs) for key, costs in series.items()}
    places = [(*key, day) for key in sorted(copy) for day in list(copy[key])[WINDOW:]]
    answers = {}
    picked = random.Random(SEED).sample(places, len(MULTIPLIERS) * PER_MULTIPLIER)
    for n, (cloud, service, day) in enumerate(picked):
        times = MULTIPLIERS[n % len(MULTIPLIERS)]
        answers[cloud, service, day] = (times, copy[cloud, service][day] * (times - 1))
        copy[cloud, service][day] *= times
    return copy, answers


def main():
    conn = connect("months")
    series = daily_usage(conn)
    conn.close()
    original = find_spikes(series)
    original_keys = {spike_key(s) for s in original}
    planted, answers = plant(series)
    found = {spike_key(s) for s in find_spikes(planted)}
    checked = sum(max(0, len(costs) - WINDOW) for costs in series.values())

    text = f"""# 6개월 급증 탐지 결과 (11단계)

`src/detect_months.py`가 만든 파일이다. 규칙: 직전 {WINDOW}일치와 비교, 점수 {THRESHOLD} 초과, 증가액 {MIN_INCREASE}달러 이상.

## 심은 급증 {len(answers)}건 중 {len(found & set(answers))}건 찾음, 잘못 찾음 {len(found - set(answers))}건

| 크기 | 심음 | 찾음 | 놓침: 추가 금액 {MIN_INCREASE}달러 미만 | 놓침: 추가 금액 {MIN_INCREASE}달러 이상 |
|---|---|---|---|---|
"""
    for times in MULTIPLIERS:
        keys = [k for k, (t, _) in answers.items() if t == times]
        missed = [k for k in keys if k not in found]
        small = sum(answers[k][1] < MIN_INCREASE for k in missed)
        text += f"| {times}배 | {len(keys)} | {len(keys) - len(missed)} | {small} | {len(missed) - small} |\n"
    text += f"\n## 원본에서 찾은 급증 {len(original)}건\n\n검사한 서비스·날짜는 {checked:,}개다.\n\n"
    text += "| 날짜 | 클라우드 | 서비스 | 평소 | 그날 | 증가액 | 배수 |\n|---|---|---|---|---|---|---|\n"
    for s in original:
        text += (f"| {s['date']} | {s['cloud']} | {s['service']} | {s['usual']:,.2f} | {s['cost']:,.2f} "
                 f"| {s['increase']:,.2f} | {s['cost'] / s['usual']:.1f} |\n")
    text += "\n## 심은 급증 전체\n\n| 날짜 | 클라우드 | 서비스 | 크기 | 추가 금액 | 결과 |\n|---|---|---|---|---|---|\n"
    for (cloud, service, day), (times, added) in sorted(answers.items(), key=lambda a: a[0][2]):
        key = (cloud, service, day)
        result = "찾음" if key in found else "놓침"
        if key in original_keys:
            result += " (원본에서도 급증)"
        text += f"| {day} | {cloud} | {service} | {times}배 | {added:,.2f} | {result} |\n"
    Path("docs/spike_months_results.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
