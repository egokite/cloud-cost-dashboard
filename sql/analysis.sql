-- 5단계: 비용 분석. 청구액은 billed_cost, 나머지 분석은 effective_cost를 쓴다.
-- 구독료 = Purchase의 effective_cost. 약정 구매는 effective_cost가 0이라 구독료만 남는다.

-- name: 1. 클라우드별 비용
SELECT cloud,
       SUM(billed_cost) AS billed,
       SUM(effective_cost) AS effective,
       SUM(IF(charge_category = 'Usage', effective_cost, 0)) AS usage_cost,
       SUM(IF(charge_category = 'Purchase', effective_cost, 0)) AS subscription,
       SUM(IF(charge_category = 'Tax', effective_cost, 0)) AS tax
FROM cost_clean
GROUP BY cloud
ORDER BY cloud;

-- name: 2. 클라우드별 상위 5개 서비스
WITH ranked AS (
    SELECT cloud, service,
           SUM(effective_cost) AS effective,
           SUM(IF(charge_category = 'Usage', effective_cost, 0)) AS usage_cost,
           SUM(IF(charge_category = 'Purchase', effective_cost, 0)) AS subscription,
           RANK() OVER (PARTITION BY cloud ORDER BY SUM(effective_cost) DESC) AS ranking
    FROM cost_clean
    GROUP BY cloud, service
)
SELECT cloud, ranking, service, effective, usage_cost, subscription
FROM ranked
WHERE ranking <= 5
ORDER BY cloud, ranking;

-- name: 3. 팀별 비용과 예산
SELECT c.team,
       SUM(IF(c.cloud = 'aws', c.effective_cost, 0)) AS aws,
       SUM(IF(c.cloud = 'gcp', c.effective_cost, 0)) AS gcp,
       SUM(c.effective_cost) AS effective,
       SUM(IF(c.charge_category = 'Purchase', c.effective_cost, 0)) AS subscription,
       t.monthly_budget AS budget,
       SUM(c.effective_cost) / t.monthly_budget * 100 AS budget_used_pct
FROM cost_clean c
LEFT JOIN team t ON t.team = c.team      -- 예산이 없는 unassigned도 빠지지 않게 한다
GROUP BY c.team, t.monthly_budget
ORDER BY effective DESC;

-- name: 4. 일별 비용
-- 29~31일에는 나눠 놓은 월 단위 비용만 있어 추이에서 뺀다.
SELECT charge_date,
       SUM(IF(cloud = 'aws', effective_cost, 0)) AS aws,
       SUM(IF(cloud = 'gcp', effective_cost, 0)) AS gcp,
       SUM(IF(charge_category = 'Usage', effective_cost, 0)) AS usage_cost,
       SUM(IF(charge_category = 'Purchase', effective_cost, 0)) AS subscription
FROM cost_clean
WHERE charge_date <= '2026-05-28'
GROUP BY charge_date
ORDER BY charge_date;

-- name: 5. 서비스 분류별 비용
SELECT service_category,
       SUM(IF(cloud = 'aws', effective_cost, 0)) AS aws,
       SUM(IF(cloud = 'gcp', effective_cost, 0)) AS gcp,
       SUM(effective_cost) AS effective
FROM cost_clean
GROUP BY service_category
ORDER BY effective DESC;
