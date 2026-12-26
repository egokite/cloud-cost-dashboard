"""2단계: 원본 CSV를 읽기만 하면서 기대값과 비교하고 데이터 특징을 출력한다."""
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal

# 클라우드별 (기대 합계, Owner 태그 이름, CostCenter 태그 이름)
CLOUDS = {
    "aws": (Decimal("204637.387428"), "Owner", "CostCenter"),
    "gcp": (Decimal("253879.468376"), "owner", "cost-center"),
}


def read_rows(cloud):
    path = f"data/raw/focus_1_3_cost_and_usage_{cloud}.csv"
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def hours(row):
    """청구 기간의 길이(시간)."""
    start = datetime.fromisoformat(row["ChargePeriodStart"])
    end = datetime.fromisoformat(row["ChargePeriodEnd"])
    return int((end - start).total_seconds() // 3600)


def total(rows, column):
    return sum((Decimal(r[column]) for r in rows), Decimal(0))


def show_groups(title, rows, key):
    """key로 묶어 행 수, 청구액, 유효 비용을 출력한다."""
    groups = defaultdict(list)
    for r in rows:
        groups[key(r)].append(r)
    print(f"\n[{title}] 행 수 / BilledCost / EffectiveCost")
    for name, g in sorted(groups.items(), key=lambda x: str(x[0])):
        print(f"  {name}: {len(g):,} / {total(g, 'BilledCost'):,.2f} / {total(g, 'EffectiveCost'):,.2f}")


for cloud, (expected, owner, cost_center) in CLOUDS.items():
    rows = read_rows(cloud)
    days = [r["ChargePeriodStart"][:10] for r in rows]
    print(f"\n========== {cloud.upper()} ==========")
    print(f"행 / 컬럼: {len(rows):,} / {len(rows[0])}")
    print(f"청구 시작일: {min(days)} ~ {max(days)}")
    for column in ("BilledCost", "EffectiveCost"):
        value = total(rows, column)
        result = "일치" if round(value, 6) == expected else "다름"
        print(f"{column}: {value} (기대 {expected}) {result}")

    scale = max(-Decimal(r[c]).as_tuple().exponent for r in rows for c in ("BilledCost", "EffectiveCost"))
    print(f"비용 최대 소수 자릿수: {scale}")
    print(f"완전히 같은 행: {len(rows) - len(set(tuple(r.values()) for r in rows))}")

    show_groups("청구 기간(시간)", rows, hours)
    show_groups("청구 종류", rows, lambda r: r["ChargeCategory"])
    show_groups("구매·사용을 약정 여부로 구분", [r for r in rows if r["ChargeCategory"] != "Tax"],
                lambda r: (r["ChargeCategory"], "약정" if r["CommitmentDiscountId"] else "약정 아님"))
    show_groups("월 단위 행의 청구 종류", [r for r in rows if hours(r) == 744], lambda r: r["ChargeCategory"])
    show_groups("서비스", rows, lambda r: (r["ServiceCategory"], r["ServiceName"]))
    show_groups("팀", rows, lambda r: json.loads(r["Tags"])[owner])
    show_groups("일별", rows, lambda r: r["ChargePeriodStart"][:10])

    pairs = Counter((json.loads(r["Tags"])[owner], json.loads(r["Tags"])[cost_center]) for r in rows)
    print("\n[팀과 비용센터 조합] 행 수")
    for pair, count in sorted(pairs.items()):
        print(f"  {pair}: {count:,}")
