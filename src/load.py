"""4단계: 원본과 정제 결과를 MySQL에 넣고, 넣기 전후의 행 수와 금액을 비교한다.

사용법: python src/load.py raw      (원본 -> finops)
        python src/load.py planted  (오류를 심은 복사본 -> finops_planted)
        python src/load.py months   (6개월치 -> finops_months)
        python src/load.py official (공식 FOCUS 1만 행 -> finops_official)
"""
import sys
from decimal import Decimal
from pathlib import Path

from clean import read_csv, read_source
from db import DATABASES, connect

BUDGETS = [("team-data", 150000), ("team-payments", 150000), ("team-platform", 150000)]  # 가상 값
BATCH = 1000


def insert(cursor, table, rows):
    """행을 1,000개씩 묶어 넣는다."""
    if not rows:
        return
    columns = list(rows[0])
    sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(['%s'] * len(columns))})"
    values = [tuple(r.values()) for r in rows]
    for i in range(0, len(values), BATCH):
        cursor.executemany(sql, values[i:i + BATCH])


def compare(cursor, table, rows, billed, effective):
    """CSV와 MySQL의 행 수, 두 금액 합계를 비교한다."""
    before = (len(rows), sum(Decimal(r[billed]) for r in rows), sum(Decimal(r[effective]) for r in rows))
    cursor.execute(f"SELECT COUNT(*), SUM(CAST({billed} AS DECIMAL(30, 15))), "
                   f"SUM(CAST({effective} AS DECIMAL(30, 15))) FROM {table}")
    after = cursor.fetchone()
    print(f"\n[{table}] 적재 전 / 적재 후")
    for label, b, a in zip(("행 수", "BilledCost", "EffectiveCost"), before, after):
        print(f"  {label}: {b} / {a} -> {'일치' if a == b else '다름'}")
    return before == after


def main(name):
    raw = [{"source_file": file, "source_row": number, **row}
           for items in read_source(name).values() for file, number, row in items]
    clean = read_csv(Path("data/clean") / name / "cost_clean.csv")
    issues = read_csv(Path("data/clean") / name / "dq_issue.csv")

    conn = connect(name, create=True)
    cursor = conn.cursor()
    for statement in Path("sql/schema.sql").read_text(encoding="utf-8").split(";"):
        if statement.strip():
            cursor.execute(statement)

    # 비우고 다시 넣는다. 비교까지 통과해야 확정(commit)하므로, 실패하면 이전 데이터가 그대로 남는다.
    for table in ("cost_raw", "cost_clean", "dq_issue", "team"):
        cursor.execute(f"DELETE FROM {table}")
    insert(cursor, "cost_raw", raw)
    insert(cursor, "cost_clean", clean)
    insert(cursor, "dq_issue", issues)
    if name in ("raw", "planted"):   # 6개월치 예산은 SQL로 계산하고, 공식 데이터에는 예산이 없다
        insert(cursor, "team", [{"team": t, "monthly_budget": b} for t, b in BUDGETS])

    ok = compare(cursor, "cost_raw", raw, "BilledCost", "EffectiveCost")
    ok = compare(cursor, "cost_clean", clean, "billed_cost", "effective_cost") and ok
    cursor.execute("SELECT COUNT(*) FROM dq_issue")
    count = cursor.fetchone()[0]
    print(f"\n[dq_issue] {len(issues)} / {count} -> {'일치' if count == len(issues) else '다름'}")

    if not ok or count != len(issues):
        conn.rollback()
        sys.exit("\n값이 달라서 저장을 취소했습니다.")
    conn.commit()
    conn.close()
    print(f"\n저장 완료: 데이터베이스 {DATABASES[name]}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "raw")
