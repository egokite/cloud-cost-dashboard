"""9단계: 2025년 12월 ~ 2026년 5월, 6개월치 가상 데이터를 만든다.

생성 도구는 2026년 5월만 만들 수 있다. 그래서 달마다 다른 시드로 만든 뒤 날짜를 그 달로 옮긴다.
5월은 data/raw의 파일을 그대로 복사한다. 결과: data/months/<월>/
"""
import calendar
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

from clean import TAGS, file_name, read_csv, write_csv

# 월: (다음 달, 클라우드마다 만들 행 수, 시드). 매달 500행씩 늘려 사용량 증가를 흉내 낸다.
MONTHS = {
    "2025-12": ("2026-01", 7500, 1197),
    "2026-01": ("2026-02", 8000, 1198),
    "2026-02": ("2026-03", 8500, 1199),
    "2026-03": ("2026-04", 9000, 1200),
    "2026-04": ("2026-05", 9500, 1201),
}
LAST_MONTH = "2026-05"
DATE_COLUMNS = ["BillingPeriodStart", "BillingPeriodEnd", "ChargePeriodStart", "ChargePeriodEnd", "InvoiceId"]
OUT = Path("data/months")


def generate(cloud, rows, seed, folder):
    subprocess.run([r".venv\Scripts\focus-toolkit.exe", "generate", "--provider", cloud, "--focus-version", "1.3",
                    "--rows", str(rows), "--seed", str(seed), "--out", folder], check=True, stdout=subprocess.DEVNULL)
    return read_csv(Path(folder) / file_name(cloud))


def move_dates(rows, month, next_month):
    """2026-05는 해당 월로, 2026-06(월 단위 요금의 끝)은 그 다음 달로 바꾼다. 날짜와 시각은 그대로다."""
    year, number = map(int, month.split("-"))
    day_after_end = f"{month}-{calendar.monthrange(year, number)[1] + 1:02d}"   # 2월이면 없는 날짜인 02-29
    for row in rows:
        for column in DATE_COLUMNS:
            # 6월을 먼저 바꾸면 "2026-05"가 될 수 있어, 한 칸에 하나만 바꾼다.
            if "2026-06" in row[column]:
                row[column] = row[column].replace("2026-06", next_month)
            else:
                row[column] = row[column].replace("2026-05", month)
                row[column] = row[column].replace(day_after_end, f"{next_month}-01")


def make_month(month, cloud):
    next_month, count, seed = MONTHS[month]
    with tempfile.TemporaryDirectory() as folder:
        rows = generate(cloud, count, seed, folder)
    move_dates(rows, month, next_month)
    write_csv(OUT / month / file_name(cloud), list(rows[0]), rows)


def main():
    with ThreadPoolExecutor(4) as pool:      # 서로 독립적이라 4개씩 동시에 만든다
        jobs = [pool.submit(make_month, month, cloud) for month in MONTHS for cloud in TAGS]
    for job in jobs:
        job.result()                         # 실패한 작업이 있으면 여기서 오류를 낸다
    (OUT / LAST_MONTH).mkdir(parents=True, exist_ok=True)
    for cloud in TAGS:
        shutil.copy(Path("data/raw") / file_name(cloud), OUT / LAST_MONTH / file_name(cloud))

    print("월 / 클라우드 / 행 수 / EffectiveCost / 시작일 범위 / 끝나는 날 중 가장 늦은 날")
    for month in [*MONTHS, LAST_MONTH]:
        for cloud in TAGS:
            rows = read_csv(OUT / month / file_name(cloud))
            total = sum(Decimal(r["EffectiveCost"]) for r in rows)
            starts = [r["ChargePeriodStart"][:10] for r in rows]
            last = max(r["ChargePeriodEnd"][:10] for r in rows)
            print(f"{month} {cloud} {len(rows):,} {total:,.2f} {min(starts)}~{max(starts)} {last}")


if __name__ == "__main__":
    main()
