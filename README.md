# AWS·GCP 비용 통합과 급증 탐지

AWS와 GCP의 청구 데이터를 MySQL 한 곳에 모아 팀·서비스별로 비교하고, 평소보다 크게 뛴 비용을 찾아 대시보드로 보여주는 개인 포트폴리오 프로젝트입니다.

> **가상 데이터를 사용합니다**(2025년 12월 ~ 2026년 5월). 비용이 매달 늘어나는 추세도 직접 가정한 것입니다. 어느 클라우드가 더 싸다는 결론은 내리지 않습니다.

**사용 기술:** Python 3.11, MySQL 8.4, SQL(윈도 함수), Streamlit, Altair, Google Gemini API

![대시보드](docs/dashboard.png)

## 대시보드로 답할 수 있는 질문

- 이번 달 비용은 얼마이고, 지난달보다 무엇이 늘었나? (구독료와 사용료, 서비스별로 표시)
- 어느 팀이 예산을 넘었나? (직전 3개월 평균의 110%와 비교)
- 어느 클라우드의 어느 팀이 어떤 서비스에 얼마를 썼나? (월, 클라우드, 부서 선택)
- 평소보다 비용이 크게 뛴 날이 있나?
- 그 밖의 비용 질문은 왼쪽 챗봇에 문장으로 물어볼 수 있습니다.

### 챗봇

문장으로 물으면 MySQL에서 숫자를 조회해 답하고, 조회한 표를 "근거"에서 보여줍니다. 예측이나 계약 이유처럼 데이터에 없는 내용은 확인할 수 없다고 답하게 했습니다.

![챗봇이 예산을 초과한 팀을 답한 화면](docs/chatbot.png)

## 결과

| 확인한 것 | 결과 |
|---|---|
| MySQL 적재 전후(6개월, 105,000행) | 행 수와 금액 일치(소수 15자리까지) |
| 월 단위 비용을 하루씩 나누기 전후 | 금액 차이 0 (105,000행 → 175,210행) |
| 일부러 심은 중복 20건, 태그 누락 30건 | 모두 찾음, 잘못 찾은 것 0건 |
| 일부러 심은 급증 60건 | **37건 찾음, 23건 놓침, 6건 잘못 찾음** |
| 챗봇에 정답을 아는 질문 28개 | 처음 23개 정답, 숫자 검사와 채점기의 오류를 고친 뒤 28개 정답 ([결과](docs/chatbot_results.md)) |
| 공식 FOCUS 데이터 1만 행 | 정제와 적재 성공, 금액 일치 |

놓친 급증 23건 중 16건은 추가 금액이 100달러 미만이라 알리지 않기로 정한 크기입니다. 100달러 이상인 44건 중에서는 37건을 찾았고, 놓친 7건은 3배(5건)와 5배(2건)였습니다. 자세한 내용은 [6개월 급증 탐지 결과](docs/spike_months_results.md)에 있습니다. 처음에는 한 달 데이터에 3건을 심어 2건을 찾았는데([결과](docs/spike_results.md)), 성능을 말하기에 적어 60건으로 늘렸습니다.

## 처리 과정

```
FOCUS CSV (AWS, GCP 6개월, 105,000행)
  → Python 정제: 태그 이름 통일, 월 단위 비용 배분, 중복·누락 검사
  → MySQL: cost_raw, cost_clean, dq_issue, team(5월 한 달용 예산)
  → SQL 분석, 급증 탐지
  → Streamlit 대시보드, 챗봇
```

[FOCUS](https://focus.finops.org)는 클라우드마다 다른 청구 데이터를 같은 칸으로 맞춘 공개 표준입니다.

## 주요 설계 결정

- **한 달 요금이 1일에 몰려 생기는 가짜 급증**을 없애려고 그 달의 일수로 나누고, 반올림 차액은 마지막 날에 더했습니다.
- **적재는 여러 번 실행해도 결과가 같습니다.** 행 수나 금액이 다르면 취소되어 이전 데이터가 남습니다.
- **급증 탐지는 사용료만 봅니다.** 비용의 절반 이상인 구독료는 날마다 크게 달라 급증으로 착각하기 쉽습니다.
- **예산은 팀별 직전 3개월 평균의 110%**로 계산해 근거를 설명할 수 있게 했습니다.
- **급증은 직전 28일과 비교합니다.** 그날까지의 데이터만으로 판단하고, 비용이 늘어나는 추세에도 맞습니다.
- **챗봇의 AI는 계산하지 않습니다.** 정해 둔 조회 기능 4개 중 하나를 고르고 문장만 씁니다. 숫자는 MySQL에서 나오며, 조회 결과에 없는 금액이나 비율이 답변에 있으면 표시하지 않습니다.
- **탐지 기준은 채점 전에 정했고** 결과를 본 뒤 바꾸지 않았습니다.

전체 이유는 [설계 결정](docs/decisions.md), 데이터의 특징은 [데이터 탐색 기록](docs/data_notes.md)에 있습니다.

## 실행 방법

Windows, Python 3.11, MySQL 8 이상이 필요합니다. PowerShell에서 프로젝트 폴더를 열고 실행합니다.

```powershell
# 1. 설치
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env      # .env를 열어 MySQL 비밀번호를 입력. 챗봇을 쓰려면 Gemini API 키도 입력

# 2. 가상 데이터 생성
.venv\Scripts\focus-toolkit.exe generate --provider aws --focus-version 1.3 --rows 10000 --out data\raw
.venv\Scripts\focus-toolkit.exe generate --provider gcp --focus-version 1.3 --rows 10000 --out data\raw
.venv\Scripts\python.exe -X utf8 src\make_months.py      # 나머지 5개월
.venv\Scripts\python.exe -X utf8 src\plant_errors.py     # 오류를 심은 복사본

# 3. 정제와 적재 (months: 6개월, raw: 5월, planted: 오류를 심은 5월)
.venv\Scripts\python.exe -X utf8 src\clean.py months
.venv\Scripts\python.exe -X utf8 src\load.py months
.venv\Scripts\python.exe -X utf8 src\clean.py raw
.venv\Scripts\python.exe -X utf8 src\clean.py planted
.venv\Scripts\python.exe -X utf8 src\load.py raw
.venv\Scripts\python.exe -X utf8 src\load.py planted

# 4. 분석과 채점
.venv\Scripts\python.exe -X utf8 src\analyze.py months
.venv\Scripts\python.exe -X utf8 src\analyze.py raw
.venv\Scripts\python.exe -X utf8 src\check_dq.py
.venv\Scripts\python.exe -X utf8 src\detect.py
.venv\Scripts\python.exe -X utf8 src\detect_months.py
.venv\Scripts\python.exe -X utf8 src\check_chatbot.py    # Gemini API 키 필요, 약 5분

# 5. 대시보드
.venv\Scripts\streamlit.exe run src\dashboard.py
```

공식 데이터로 확인하려면 [파일](https://raw.githubusercontent.com/FinOps-Open-Cost-and-Usage-Spec/FOCUS-Sample-Data/main/FOCUS-1.0/focus_sample_10000.csv)을 `data\official`에 저장하고 실행합니다.

```powershell
.venv\Scripts\python.exe -X utf8 src\clean.py official
.venv\Scripts\python.exe -X utf8 src\load.py official
.venv\Scripts\python.exe -X utf8 src\check_official.py
```

## 파일 구조

| 위치 | 내용 |
|---|---|
| `src/make_months.py`, `src/plant_errors.py` | 가상 데이터 생성, 시험용 오류 심기 |
| `src/clean.py`, `src/load.py` | 정제와 검증, MySQL 적재와 전후 비교 |
| `src/analyze.py`, `sql/` | 분석 SQL 실행, 테이블 정의 |
| `src/detect_months.py`, `src/detect.py` | 급증 탐지와 채점(6개월, 한 달) |
| `src/dashboard.py`, `src/names.py` | 대시보드, 화면에 보여줄 이름 |
| `src/chatbot.py`, `src/chat_tools.py`, `src/check_chatbot.py` | 챗봇, 조회 기능, 채점 |
| `docs/` | 데이터 탐색 기록, 설계 결정, 분석과 채점 결과 |

## 한계

- 가상 데이터에 심은 급증으로 잰 정확도라, 실제 청구 데이터에서는 다를 수 있습니다.
- 달마다 데이터를 따로 만들어 서버 하나를 여러 달 추적하는 분석은 할 수 없습니다.
- 예산은 과거 비용만 반영합니다. 과거에 많이 쓴 팀일수록 예산이 커집니다.
- 요일별 차이는 급증 탐지에 반영하지 않았습니다.
- 챗봇의 숫자 검사는 숫자가 조회 결과에 있는지만 봅니다. 맞는 숫자를 다른 항목에 붙이거나 증가를 감소로 쓴 문장은 걸러내지 못합니다.
- 챗봇의 질문과 조회 결과는 Google로 전송되고, 무료 등급에서는 Google의 제품 개선에 쓰일 수 있습니다. 실제 회사 데이터에는 이 설정을 그대로 쓰면 안 됩니다.
- 공식 데이터에는 GCP가 없고 총액이 약 151달러라, 급증 탐지 성능은 확인하지 못했습니다.
- 대시보드와 일부 분석 SQL은 AWS와 GCP만 보여줍니다.
