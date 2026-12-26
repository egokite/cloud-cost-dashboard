"""8단계: 공식 FOCUS 1만 행을 같은 과정으로 처리한 결과를 MySQL에서 읽어 보여준다."""
from db import connect
from detect import daily_usage, find_spikes

QUESTIONS = {
    "클라우드별 (원본 행 수, BilledCost, EffectiveCost)": """
        SELECT cloud, COUNT(DISTINCT source_row), SUM(billed_cost), SUM(effective_cost)
        FROM cost_clean GROUP BY cloud""",
    "청구액 상위 5개 서비스": """
        SELECT cloud, service, SUM(billed_cost) FROM cost_clean
        GROUP BY cloud, service ORDER BY 3 DESC LIMIT 5""",
    "청구액이 있는데 EffectiveCost가 0인 행": """
        SELECT ProviderName, COUNT(*) FROM cost_raw
        WHERE BilledCost + 0 <> 0 AND EffectiveCost + 0 = 0 GROUP BY ProviderName""",
    "검증에 걸린 건수": """
        SELECT cloud, issue, IF(issue = 'missing_tag', detail, ''), COUNT(*)
        FROM dq_issue GROUP BY 1, 2, 3 ORDER BY 1, 2, 3""",
}

conn = connect("official")
cursor = conn.cursor()
for title, sql in QUESTIONS.items():
    cursor.execute(sql)
    print(f"\n[{title}]")
    for row in cursor.fetchall():
        print("  ", *row)
print(f"\n[급증] 같은 규칙으로 찾은 수: {len(find_spikes(daily_usage(conn)))}건")
conn.close()
