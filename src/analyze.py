"""SQL 파일의 질문을 차례로 실행해 화면과 문서에 남긴다.

사용법: python src/analyze.py raw     (5단계, 5월 한 달)
        python src/analyze.py months  (11단계, 6개월)
"""
import sys
from decimal import Decimal
from pathlib import Path

from db import connect

# 데이터: (SQL 파일, 결과 문서, 제목)
REPORTS = {
    "raw": ("sql/analysis.sql", "docs/analysis_results.md", "분석 결과 (5단계)"),
    "months": ("sql/monthly.sql", "docs/monthly_results.md", "6개월 분석 결과 (11단계)"),
}


def read_queries(path):
    """'-- name:' 줄을 기준으로 {제목: SQL}을 만든다."""
    parts = Path(path).read_text(encoding="utf-8").split("-- name: ")[1:]
    return dict(part.split("\n", 1) for part in parts)


def to_markdown(columns, rows):
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for row in rows:
        cells = [f"{v:,.2f}" if isinstance(v, Decimal) else ("-" if v is None else str(v)) for v in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main(name):
    sql_file, output, heading = REPORTS[name]
    conn = connect(name)
    cursor = conn.cursor()
    text = f"# {heading}\n\n`src/analyze.py`가 만든 파일이다. 가상 데이터이며 금액은 USD다.\n"
    for title, sql in read_queries(sql_file).items():
        cursor.execute(sql)
        rows = cursor.fetchall()
        text += f"\n## {title}\n\n{to_markdown(cursor.column_names, rows)}\n"
    conn.close()
    Path(output).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "raw")
