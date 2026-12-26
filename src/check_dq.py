"""심은 중복과 태그 누락을 정제 과정이 몇 건 찾았는지 정답표와 비교한다."""
from clean import read_csv

answers = read_csv("data/planted/answers.csv")
issues = read_csv("data/clean/planted/dq_issue.csv")

for kind in ("duplicate", "missing_tag"):
    # 누락은 어느 태그가 빠졌는지까지 맞아야 정답으로 센다.
    detail = (lambda r: r["detail"]) if kind == "missing_tag" else (lambda r: "")
    planted = {(r["cloud"], r["source_row"], detail(r)) for r in answers if r["type"] == kind}
    found = {(r["cloud"], r["source_row"], detail(r)) for r in issues if r["issue"] == kind}
    print(f"{kind}: 심은 {len(planted)}건 중 {len(planted & found)}건 찾음, "
          f"놓침 {len(planted - found)}건, 잘못 찾음 {len(found - planted)}건")
