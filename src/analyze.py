"""5단계: sql/analysis.sql의 질문을 차례로 실행해 화면과 docs/analysis_results.md에 남긴다."""
from decimal import Decimal
from pathlib import Path

from db import connect


def read_queries():
    """'-- name:' 줄을 기준으로 {제목: SQL}을 만든다."""
    parts = Path("sql/analysis.sql").read_text(encoding="utf-8").split("-- name: ")[1:]
    return dict(part.split("\n", 1) for part in parts)


def to_markdown(columns, rows):
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for row in rows:
        cells = [f"{v:,.2f}" if isinstance(v, Decimal) else str(v) for v in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main():
    conn = connect("raw")
    cursor = conn.cursor()
    text = "# 분석 결과 (5단계)\n\n`src/analyze.py`가 만든 파일이다. 가상 데이터이며 금액은 USD다.\n"
    for title, sql in read_queries().items():
        cursor.execute(sql)
        rows = cursor.fetchall()
        text += f"\n## {title}\n\n{to_markdown(cursor.column_names, rows)}\n"
    conn.close()
    Path("docs/analysis_results.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
