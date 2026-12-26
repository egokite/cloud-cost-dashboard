# AWS·GCP 비용 통합과 급증 탐지

AWS와 GCP의 청구 데이터를 MySQL 한 곳에 모아 팀·서비스별로 비교하고, 평소보다 크게 뛴 비용을 찾아 대시보드로 보여주는 개인 포트폴리오 프로젝트입니다.

> **가상 데이터를 사용합니다.** 예산도 임의로 정한 값입니다. 어느 클라우드가 더 싸다는 결론은 내리지 않습니다.

![대시보드](docs/dashboard.png)

## 결과

| 확인한 것 | 결과 |
|---|---|
| MySQL 적재 전후 | 행 수와 금액 일치(소수 15자리까지) |
| 월 단위 비용을 31일로 나누기 전후 | 금액 차이 0 (20,000행 → 32,780행) |
| 일부러 심은 중복 20건, 태그 누락 30건 | 모두 찾음, 잘못 찾은 것 0건 |
| 일부러 심은 급증 3건 | **2건 찾음, 1건 놓침, 1건 잘못 찾음** |
| 공식 FOCUS 데이터 1만 행 | 정제와 적재 성공, 금액 일치 |

놓친 급증은 원래 변동이 큰 서비스에 심은 3배짜리였습니다. 기준을 낮추면 3건을 모두 찾지만 잘못 찾은 것이 4건으로 늘어납니다. 자세한 내용은 [급증 탐지 결과](docs/spike_results.md)에 있습니다.

## 처리 과정

```
FOCUS CSV (AWS, GCP 각 1만 행)
  → Python 정제: 태그 이름 통일, 월 단위 비용 배분, 중복·누락 검사
  → MySQL: cost_raw, cost_clean, dq_issue, team
  → SQL 분석, 급증 탐지
  → Streamlit 대시보드
```

[FOCUS](https://focus.finops.org)는 클라우드마다 다른 청구 데이터를 같은 칸으로 맞춘 공개 표준입니다.

## 주요 설계 결정

- **한 달 요금이 1일에 몰려 생기는 가짜 급증**을 없애려고 31일로 나누고, 반올림 차액은 마지막 날에 더했습니다.
- **적재는 여러 번 실행해도 결과가 같습니다.** 행 수나 금액이 다르면 취소되어 이전 데이터가 남습니다.
- **급증 탐지는 사용료만 봅니다.** 비용의 절반 이상인 구독료는 날마다 크게 달라 급증으로 착각하기 쉽습니다.
- **탐지 기준은 채점 전에 정했고** 결과를 본 뒤 바꾸지 않았습니다.

전체 이유는 [설계 결정](docs/decisions.md), 데이터의 특징은 [데이터 탐색 기록](docs/data_notes.md)에 있습니다.

## 실행 방법

Windows, Python 3.11, MySQL 8 이상이 필요합니다. PowerShell에서 프로젝트 폴더를 열고 실행합니다.

```powershell
# 1. 설치
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env      # .env를 열어 MySQL 비밀번호를 입력

# 2. 가상 데이터 생성
.venv\Scripts\focus-toolkit.exe generate --provider aws --focus-version 1.3 --rows 10000 --out data\raw
.venv\Scripts\focus-toolkit.exe generate --provider gcp --focus-version 1.3 --rows 10000 --out data\raw
.venv\Scripts\python.exe -X utf8 src\plant_errors.py

# 3. 정제와 적재 (raw: 원본, planted: 오류를 심은 복사본)
.venv\Scripts\python.exe -X utf8 src\clean.py raw
.venv\Scripts\python.exe -X utf8 src\clean.py planted
.venv\Scripts\python.exe -X utf8 src\load.py raw
.venv\Scripts\python.exe -X utf8 src\load.py planted

# 4. 분석과 채점
.venv\Scripts\python.exe -X utf8 src\analyze.py
.venv\Scripts\python.exe -X utf8 src\check_dq.py
.venv\Scripts\python.exe -X utf8 src\detect.py

# 5. 대시보드
.venv\Scripts\streamlit.exe run src\dashboard.py
```

공식 데이터로 확인하려면 [파일](https://raw.githubusercontent.com/FinOps-Open-Cost-and-Usage-Spec/FOCUS-Sample-Data/main/FOCUS-1.0/focus_sample_10000.csv)을 `data\official`에 저장하고 실행합니다.

```powershell
.venv\Scripts\python.exe -X utf8 src\clean.py official
.venv\Scripts\python.exe -X utf8 src\load.py official
.venv\Scripts\python.exe -X utf8 src\check_official.py
```

## 한계

- 심은 급증이 3건뿐이라 일반적인 탐지 성능으로 볼 수 없습니다.
- 한 달 전체를 보고 평소 수준을 정하므로 지난달을 점검하는 용도입니다. 실시간 경보는 아닙니다.
- 데이터가 한 달 치라 전월 대비나 요일별 차이는 볼 수 없습니다.
- 공식 데이터에는 GCP가 없고 총액이 약 151달러라, 급증 탐지 성능은 확인하지 못했습니다.
- 대시보드와 일부 분석 SQL은 AWS와 GCP만 보여줍니다.
