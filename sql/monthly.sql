-- 11단계: 6개월 분석(finops_months). 금액은 effective_cost, 증감률은 전월 대비 %.
-- LAG는 바로 앞 달의 값을 가져온다.

-- name: 1. 클라우드별 월 비용과 전월 대비
WITH monthly AS (
    SELECT DATE_FORMAT(charge_date, '%Y-%m') AS month,
           SUM(IF(cloud = 'aws', effective_cost, 0)) AS aws,
           SUM(IF(cloud = 'gcp', effective_cost, 0)) AS gcp,
           SUM(effective_cost) AS total
    FROM cost_clean
    GROUP BY month
)
SELECT month, aws, gcp, total,
       (aws / LAG(aws) OVER (ORDER BY month) - 1) * 100 AS aws_change_pct,
       (gcp / LAG(gcp) OVER (ORDER BY month) - 1) * 100 AS gcp_change_pct,
       (total / LAG(total) OVER (ORDER BY month) - 1) * 100 AS total_change_pct
FROM monthly
ORDER BY month;

-- name: 2. 팀별 월 비용과 예산
-- 예산 = 직전 3개월 평균 x 1.1. 앞의 석 달이 없는 12~2월은 예산을 정할 수 없어 뺀다.
WITH monthly AS (
    SELECT team, DATE_FORMAT(charge_date, '%Y-%m') AS month, SUM(effective_cost) AS cost
    FROM cost_clean
    GROUP BY team, month
), budgeted AS (
    SELECT team, month, cost,
           LAG(cost) OVER w AS last_month,
           AVG(cost) OVER (w ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING) * 1.1 AS budget,
           ROW_NUMBER() OVER w AS month_no
    FROM monthly
    WINDOW w AS (PARTITION BY team ORDER BY month)
)
SELECT month, team, cost, (cost / last_month - 1) * 100 AS change_pct, budget, cost / budget * 100 AS budget_used_pct
FROM budgeted
WHERE month_no > 3
ORDER BY month, team;

-- name: 3. 5월에 가장 많이 늘어난 서비스 5개
WITH monthly AS (
    SELECT cloud, service,
           SUM(IF(charge_date >= '2026-05-01', effective_cost, 0)) AS may,
           SUM(IF(charge_date < '2026-05-01', effective_cost, 0)) AS april,
           SUM(IF(charge_category = 'Usage', IF(charge_date >= '2026-05-01', 1, -1) * effective_cost, 0)) AS usage_change,
           SUM(IF(charge_category = 'Purchase', IF(charge_date >= '2026-05-01', 1, -1) * effective_cost, 0)) AS subscription_change
    FROM cost_clean
    WHERE charge_date >= '2026-04-01'
    GROUP BY cloud, service
)
SELECT cloud, service, april, may, may - april AS total_change, usage_change, subscription_change
FROM monthly
ORDER BY total_change DESC
LIMIT 5;
