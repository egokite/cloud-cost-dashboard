"""3단계: 두 CSV를 같은 형식으로 정제하고, 문제가 있는 행을 따로 기록한다.

사용법: python src/clean.py raw      (원본)
        python src/clean.py planted  (오류를 심은 복사본)
        python src/clean.py months   (6개월치)
        python src/clean.py official (공식 FOCUS 1만 행, 8단계 검증용)
결과:   data/clean/<이름>/cost_clean.csv, dq_issue.csv
"""
import csv
import json
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

# 클라우드마다 다른 태그 이름을 공통 이름으로 바꾸기 위한 표
TAGS = {
    "aws": {"team": "Owner", "environment": "Environment", "cost_center": "CostCenter"},
    "gcp": {"team": "owner", "environment": "environment", "cost_center": "cost-center"},
}
# 공식 데이터에는 Owner 태그가 없어 가장 비슷한 태그를 팀으로 쓴다. AWS·Oracle에는 비용센터가 없다.
OFFICIAL_TAGS = {
    "aws": {"team": "business_unit", "environment": "environment", "cost_center": "CostCenter"},
    "microsoft": {"team": "org", "environment": "env", "cost_center": "CostCenter"},
    "oracle": {"team": "business_unit", "environment": "environment", "cost_center": "CostCenter"},
}
OFFICIAL_FILE = "focus_sample_10000.csv"
EMPTY = ("", "NULL")              # 공식 데이터는 빈 값을 NULL이라는 글자로 적는다
CLEAN_COLUMNS = [
    "charge_date", "cloud", "account", "service", "service_category", "charge_category",
    "team", "environment", "cost_center", "billed_cost", "effective_cost",
    "source_file", "source_row",
]
ISSUE_COLUMNS = ["cloud", "source_file", "source_row", "issue", "detail"]
UNKNOWN = "unassigned"            # 태그가 없을 때 넣는 값
SCALE = Decimal("1E-15")          # 원본과 같은 소수 15자리


def file_name(cloud):
    return f"focus_1_3_cost_and_usage_{cloud}.csv"


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_source(name):
    """데이터를 {클라우드: [(파일 이름, 행 번호, 행)]}으로 읽는다."""
    if name == "months":          # 월마다 파일 이름이 같아, 앞에 월을 붙여 구분한다
        folders = sorted(Path("data/months").iterdir())
        return {cloud: [(f"{folder.name}/{file_name(cloud)}", n, row) for folder in folders
                        for n, row in enumerate(read_csv(folder / file_name(cloud)), start=1)] for cloud in TAGS}
    if name != "official":
        return {cloud: [(file_name(cloud), n, row) for n, row in
                        enumerate(read_csv(Path("data") / name / file_name(cloud)), start=1)] for cloud in TAGS}
    source = {cloud: [] for cloud in OFFICIAL_TAGS}
    for n, row in enumerate(read_csv(Path("data/official") / OFFICIAL_FILE), start=1):
        del row["Id"]             # 행마다 붙은 일련번호라, 남겨 두면 중복을 찾을 수 없다
        source[row["ProviderName"].lower()].append((OFFICIAL_FILE, n, row))
    return source


def count_days(start, end):
    """청구 기간이 걸쳐 있는 날짜 수. 끝 시각은 기간에 포함되지 않는다."""
    return max(1, ((end - timedelta(microseconds=1)).date() - start.date()).days + 1)


def write_csv(path, columns, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, columns)
        writer.writeheader()
        writer.writerows(rows)


def split_cost(cost, days):
    """비용을 날짜 수로 나눈다. 반올림으로 생긴 차액은 마지막 날에 더한다."""
    if days == 1:
        return [cost]
    daily = (cost / days).quantize(SCALE)
    return [daily] * (days - 1) + [cost - daily * (days - 1)]


def clean_cloud(cloud, items, tag_names):
    """한 클라우드의 행을 정제해 (정제 행, 문제 행, 중복으로 뺀 금액)을 돌려준다."""
    clean, issues, seen = [], [], set()
    removed = {"BilledCost": Decimal(0), "EffectiveCost": Decimal(0)}

    for file, number, row in items:
        source = {"source_file": file, "source_row": number}

        # 1. 모든 컬럼이 같은 행은 첫 행만 남긴다.
        key = tuple(row.values())
        if key in seen:
            issues.append({"cloud": cloud, **source, "issue": "duplicate", "detail": "앞 행과 모든 값이 같음"})
            for column in removed:
                removed[column] += Decimal(row[column])
            continue
        seen.add(key)

        # 2. 태그 이름을 통일한다. 없으면 기록하되, 비용은 버리지 않는다.
        tags = {} if row["Tags"] in EMPTY else json.loads(row["Tags"])
        labels = {}
        for name, original in tag_names.items():
            labels[name] = tags.get(original) or UNKNOWN
            if labels[name] == UNKNOWN:
                issues.append({"cloud": cloud, **source, "issue": "missing_tag", "detail": name})

        # 3. 여러 날에 걸친 비용은 하루씩 나눈다. 1시간·24시간 행은 그대로 하루다.
        start = datetime.fromisoformat(row["ChargePeriodStart"])
        end = datetime.fromisoformat(row["ChargePeriodEnd"])
        days = count_days(start, end)
        billed = split_cost(Decimal(row["BilledCost"]), days)
        effective = split_cost(Decimal(row["EffectiveCost"]), days)
        for i in range(days):
            clean.append({
                "charge_date": (start + timedelta(days=i)).date(),
                "cloud": cloud,
                "account": row["SubAccountName"],
                "service": row["ServiceName"],
                "service_category": row["ServiceCategory"],
                "charge_category": row["ChargeCategory"],
                **labels,
                "billed_cost": f"{billed[i]:f}",
                "effective_cost": f"{effective[i]:f}",
                **source,
            })
    return clean, issues, removed


def main(name):
    all_clean, all_issues = [], []
    tag_names = OFFICIAL_TAGS if name == "official" else TAGS
    for cloud, items in read_source(name).items():
        rows = [row for _, _, row in items]
        clean, issues, removed = clean_cloud(cloud, items, tag_names[cloud])
        all_clean += clean
        all_issues += issues

        duplicates = sum(i["issue"] == "duplicate" for i in issues)
        missing = sum(i["issue"] == "missing_tag" for i in issues)
        kept = len({(r["source_file"], r["source_row"]) for r in clean})
        print(f"\n[{cloud}] 입력 {len(rows):,}행 - 중복 {duplicates}행 = 남은 원본 {kept:,}행 -> 배분 후 {len(clean):,}행")
        print(f"  태그 누락: {missing}건")
        for before, after in (("BilledCost", "billed_cost"), ("EffectiveCost", "effective_cost")):
            expected = sum(Decimal(r[before]) for r in rows) - removed[before]
            actual = sum(Decimal(r[after]) for r in clean)
            print(f"  {before}: 배분 전 {expected} / 배분 후 {actual} / 차이 {actual - expected:f}")

    out = Path("data/clean") / name
    write_csv(out / "cost_clean.csv", CLEAN_COLUMNS, all_clean)
    write_csv(out / "dq_issue.csv", ISSUE_COLUMNS, all_issues)
    print(f"\n저장: {out} (정제 {len(all_clean):,}행, 문제 {len(all_issues)}건)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "raw")
