# 프로젝트 B: AWS·GCP 비용 비교와 급증 탐지

AWS와 GCP 청구 데이터(FOCUS 형식)를 MySQL 한 곳에 모아 비교하고, 비용 급증을 찾아 대시보드로 보여주는 개인 포트폴리오 프로젝트.

## 작업 원칙
- 짧고 읽기 쉬운 코드를 쓰고, 중요한 설계 결정은 `docs/decisions.md`에 이유와 함께 적는다.
- 아래 숫자는 기대값이다. 다르면 맞추려고 고치지 말고 차이를 먼저 알린다.

## 환경
- Windows, PowerShell, Python 3.11, MySQL 8 이상, Streamlit
- 가상환경은 `.venv`. 활성화가 막히면 `.venv\Scripts\python.exe`를 직접 쓴다.
- DB 비밀번호는 `.env`에만 둔다. 코드에 적지 않는다. `.env`, `.venv/`, `data/`는 `.gitignore`에 넣는다.

## 데이터
주 데이터는 `focus-data-toolkit`(0.14.1)이 만드는 **가상 데이터**다. 시드가 고정돼 있어 같은 명령은 같은 파일을 만든다.

```
.venv\Scripts\python.exe -m pip install focus-data-toolkit==0.14.1
.venv\Scripts\focus-toolkit.exe generate --provider aws --focus-version 1.3 --rows 10000 --out data\raw
.venv\Scripts\focus-toolkit.exe generate --provider gcp --focus-version 1.3 --rows 10000 --out data\raw
```

사용할 파일은 `focus_1_3_cost_and_usage_aws.csv`, `focus_1_3_cost_and_usage_gcp.csv`. 함께 생기는 `contract_commitment` 파일은 쓰지 않는다.

| 기대값 | AWS | GCP |
|---|---|---|
| 행 / 컬럼 | 10,000 / 65 | 10,000 / 65 |
| BilledCost 합계(USD) | 204,637.387428 | 253,879.468376 |
| EffectiveCost 합계(USD) | 204,637.387428 | 253,879.468376 |
| 청구 시작일 범위 | 2026-05-01 ~ 05-28 | 같음 |
| ProviderName | AWS | Google Cloud |

검증용은 8단계에서만 쓴다: 공식 FOCUS 1만 행(익명화된 실제 데이터, GCP 없음)
https://raw.githubusercontent.com/FinOps-Open-Cost-and-Usage-Spec/FOCUS-Sample-Data/main/FOCUS-1.0/focus_sample_10000.csv

### 데이터의 함정
1. **5월 1일 가짜 급증.** 한 달(744시간)짜리 요금이 모두 1일에 기록된다(AWS 202행 15,690달러, GCP 224행 15,174달러). 5월 31일로 나눠 배분한다. 5월 29~31일에는 배분액만 남으므로 추이와 탐지는 1~28일만 쓰고, 총액 검증은 31일 전체로 한다.
2. **약정 구매(`Purchase`)가 크다.** 청구액은 `BilledCost`, 팀별·추이 분석은 `EffectiveCost`를 쓰고 섞지 않는다. 급증 탐지는 `ChargeCategory = 'Usage'`만 대상으로 한다.
3. **태그 이름이 다르다.** AWS `CostCenter`/`Environment`/`Owner`, GCP `cost-center`/`environment`/`owner`. 팀은 Owner 값(`team-data`, `team-payments`, `team-platform`)이다.
4. **서비스는 `ServiceCategory`로 비교한다.** 단 Glue는 Analytics, BigQuery는 Databases라서 완벽하지 않다.
5. **원본이 너무 깨끗하다.** 복사본에 중복 20행, 태그 누락 30행, 급증 3건을 심고 정답표를 따로 저장한 뒤 몇 건을 찾는지 잰다. 원본은 수정하지 않는다.

가상 데이터이므로 "어느 클라우드가 더 싸다"는 결론은 내리지 않는다.

## 테이블
- `cost_raw`: 원본 그대로. 출처 파일과 행 번호 포함
- `cost_clean`: 날짜, 클라우드, 계정, 서비스, 분류, 청구 종류, 팀, 환경, 비용센터, 두 가지 비용
- `team`: 팀당 한 행. 팀, 예산(가상 값). 비용센터는 팀과 1:1이 아니어서 `cost_clean`에만 둔다

예산은 비용을 팀별로 합친 뒤에 붙인다. 먼저 붙이면 팀이 두 행일 때 비용이 중복된다.
- `dq_issue`: 검증에 걸린 행과 이유

금액은 FLOAT이 아니라 DECIMAL을 쓰고, 원본 소수 자릿수를 확인해 잘리지 않게 정한다.

## 단계
- [x] 1. 준비: 폴더, Git, 가상환경, 데이터 생성
- [x] 2. 탐색: 행 수·기간·합계를 기대값과 비교하고 `docs/data_notes.md` 작성
- [x] 3. 정제·검증: 컬럼 선택, 태그 통일, 월 단위 비용 배분, 중복·누락 검사
- [x] 4. MySQL 적재: 적재 전후 행 수와 금액 비교. 다시 실행해도 중복되지 않게
- [x] 5. SQL 분석: 클라우드별, 클라우드별 상위 5개 서비스, 팀별, 일별, 분류별
- [x] 6. 급증 탐지: 서비스별로 평소와 비교. 심은 3건 중 찾은 수와 오탐 수 기록
- [x] 7. 대시보드: Streamlit 한 화면(요약, 추이, 상위 서비스, 급증 목록)
- [x] 8. 마무리: 공식 1만 행으로 재실행, README, 화면 캡처

기간 확장(6개월, 2025-12 ~ 2026-05):
- [x] 9. 데이터: 앞의 5개월을 만들고 날짜, 행 수, 5월 원본 일치 확인
- [x] 10. 정제·적재: 월마다 다른 일수로 배분하고, 적재 전후 비교
- [x] 11. 분석·탐지: 전월 대비 증감, 직전 3개월 평균 기준 예산, 급증 탐지
- [x] 12. 대시보드·README: 월 선택과 월별 추이 추가

챗봇:
- [x] 13. 대시보드에 Gemini 챗봇 추가. 정답을 아는 질문 28개로 채점

1~3단계는 MySQL 없이 진행한다. 단계가 끝나면 위 칸을 체크하고 커밋한다.

## 완성 기준
- 적재 전후 행 수와 금액이 일치한다. 월 단위 비용을 나눠 행이 늘어난 경우에는 원본 행 수와 배분 전후 금액으로 비교한다.
- 심은 오류와 급증을 몇 건 찾았는지 숫자로 말할 수 있다.
- 어느 클라우드의 어느 팀이 어떤 서비스에 얼마를 썼는지 화면에서 보인다.
