"""원본의 복사본에 중복 20행, 태그 누락 30행, 급증 3건을 심고 정답표를 저장한다. 원본은 읽기만 한다."""
import json
import random
from decimal import Decimal
from pathlib import Path

from clean import TAGS, file_name, read_csv, write_csv

SEED = 42                    # 같은 결과를 다시 만들기 위한 고정값
MULTIPLIERS = [3, 5, 10]     # 급증 3건의 크기(평소의 몇 배)
OUT = Path("data/planted")


def is_daily_usage(row):
    """급증을 심을 수 있는 행: 사용료이면서 월 단위가 아닌 것."""
    return row["ChargeCategory"] == "Usage" and not row["ChargePeriodEnd"].startswith("2026-06-01")


def main():
    rng = random.Random(SEED)
    data = {cloud: read_csv(Path("data/raw") / file_name(cloud)) for cloud in TAGS}
    answers = []

    # 급증: 서로 다른 서비스 3개를 골라, 8~28일 중 하루의 사용료를 몇 배로 키운다.
    services = sorted({(c, r["ServiceName"]) for c, rows in data.items() for r in rows if is_daily_usage(r)})
    for (cloud, service), times in zip(rng.sample(services, 3), MULTIPLIERS):
        date = f"2026-05-{rng.randint(8, 28):02d}"
        added = Decimal(0)
        for row in data[cloud]:
            if is_daily_usage(row) and row["ServiceName"] == service and row["ChargePeriodStart"].startswith(date):
                added += Decimal(row["EffectiveCost"]) * (times - 1)
                for column in ("BilledCost", "EffectiveCost"):
                    row[column] = str(Decimal(row[column]) * times)
        answers.append({"type": "spike", "cloud": cloud, "date": date, "detail": service,
                        "multiplier": times, "added_cost": round(added, 2)})

    # 태그 누락 30행과 중복 20행은 서로 겹치지 않는 행에서 고른다.
    positions = [(cloud, i) for cloud, rows in data.items() for i in range(len(rows))]
    picked = rng.sample(positions, 50)
    for n, (cloud, i) in enumerate(picked[:30]):
        name = list(TAGS[cloud])[n % 3]          # 팀, 환경, 비용센터를 10건씩
        tags = json.loads(data[cloud][i]["Tags"])
        del tags[TAGS[cloud][name]]
        data[cloud][i]["Tags"] = json.dumps(tags)
        answers.append({"type": "missing_tag", "cloud": cloud, "source_row": i + 1, "detail": name})
    for cloud, i in picked[30:]:
        data[cloud].append(dict(data[cloud][i]))  # 복사한 행은 파일 맨 끝에 붙인다
        answers.append({"type": "duplicate", "cloud": cloud, "source_row": len(data[cloud])})

    for cloud, rows in data.items():
        write_csv(OUT / file_name(cloud), list(rows[0]), rows)
    write_csv(OUT / "answers.csv",
              ["type", "cloud", "source_row", "date", "detail", "multiplier", "added_cost"], answers)
    for a in answers[:3]:
        print("급증:", a["cloud"], a["detail"], a["date"], f"{a['multiplier']}배, +{a['added_cost']}달러")
    print(f"저장: {OUT} (정답 {len(answers)}건)")


if __name__ == "__main__":
    main()
