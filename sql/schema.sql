-- 4단계: 테이블 4개. 이미 있으면 그대로 둔다.

-- 원본 그대로. 값이 바뀌지 않도록 65개 칸을 모두 글자(TEXT)로 저장한다.
CREATE TABLE IF NOT EXISTS cost_raw (
    source_file VARCHAR(100) NOT NULL,
    source_row INT NOT NULL,
    ProviderName TEXT,
    PublisherName TEXT,
    ServiceProviderName TEXT,
    HostProviderName TEXT,
    InvoiceIssuerName TEXT,
    InvoiceId TEXT,
    BillingAccountId TEXT,
    BillingAccountName TEXT,
    BillingAccountType TEXT,
    SubAccountId TEXT,
    SubAccountName TEXT,
    SubAccountType TEXT,
    BillingPeriodStart TEXT,
    BillingPeriodEnd TEXT,
    ChargePeriodStart TEXT,
    ChargePeriodEnd TEXT,
    ChargeCategory TEXT,
    ChargeClass TEXT,
    ChargeDescription TEXT,
    ChargeFrequency TEXT,
    BilledCost TEXT,
    EffectiveCost TEXT,
    ListCost TEXT,
    ContractedCost TEXT,
    ListUnitPrice TEXT,
    ContractedUnitPrice TEXT,
    PricingCategory TEXT,
    PricingQuantity TEXT,
    PricingUnit TEXT,
    PricingCurrency TEXT,
    PricingCurrencyContractedUnitPrice TEXT,
    PricingCurrencyEffectiveCost TEXT,
    PricingCurrencyListUnitPrice TEXT,
    BillingCurrency TEXT,
    ConsumedQuantity TEXT,
    ConsumedUnit TEXT,
    ServiceName TEXT,
    ServiceCategory TEXT,
    ServiceSubcategory TEXT,
    SkuId TEXT,
    SkuMeter TEXT,
    SkuPriceId TEXT,
    SkuPriceDetails TEXT,
    ResourceId TEXT,
    ResourceName TEXT,
    ResourceType TEXT,
    RegionId TEXT,
    RegionName TEXT,
    AvailabilityZone TEXT,
    CommitmentDiscountId TEXT,
    CommitmentDiscountName TEXT,
    CommitmentDiscountCategory TEXT,
    CommitmentDiscountType TEXT,
    CommitmentDiscountStatus TEXT,
    CommitmentDiscountQuantity TEXT,
    CommitmentDiscountUnit TEXT,
    ContractApplied TEXT,
    CapacityReservationId TEXT,
    CapacityReservationStatus TEXT,
    AllocatedMethodId TEXT,
    AllocatedMethodDetails TEXT,
    AllocatedResourceId TEXT,
    AllocatedResourceName TEXT,
    AllocatedTags TEXT,
    Tags TEXT,
    PRIMARY KEY (source_file, source_row)
);

-- 정제한 데이터. 월 단위 비용은 하루에 한 행이므로 날짜까지 합쳐야 한 행이 정해진다.
CREATE TABLE IF NOT EXISTS cost_clean (
    charge_date DATE NOT NULL,
    cloud VARCHAR(10) NOT NULL,
    account VARCHAR(100) NOT NULL,
    service VARCHAR(100) NOT NULL,
    service_category VARCHAR(100) NOT NULL,
    charge_category VARCHAR(20) NOT NULL,
    team VARCHAR(50) NOT NULL,
    environment VARCHAR(20) NOT NULL,
    cost_center VARCHAR(20) NOT NULL,
    billed_cost DECIMAL(30, 15) NOT NULL,
    effective_cost DECIMAL(30, 15) NOT NULL,
    source_file VARCHAR(100) NOT NULL,
    source_row INT NOT NULL,
    PRIMARY KEY (source_file, source_row, charge_date)
);

-- 검증에 걸린 행과 이유.
CREATE TABLE IF NOT EXISTS dq_issue (
    cloud VARCHAR(10) NOT NULL,
    source_file VARCHAR(100) NOT NULL,
    source_row INT NOT NULL,
    issue VARCHAR(30) NOT NULL,
    detail VARCHAR(100) NOT NULL,
    PRIMARY KEY (source_file, source_row, issue, detail)
);

-- 팀과 한 달 예산(USD). 예산은 연습용으로 정한 가상 값이다.
CREATE TABLE IF NOT EXISTS team (
    team VARCHAR(50) PRIMARY KEY,
    monthly_budget DECIMAL(12, 2) NOT NULL
);
