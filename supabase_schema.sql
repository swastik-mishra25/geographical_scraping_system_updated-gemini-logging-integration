-- =========================================================================
-- Dakini Geographical Lead Scraping & Autonomous Discovery Engine
-- Production Supabase PostgreSQL Schema
-- =========================================================================

-- Enable UUID extension if needed
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. COMPANIES (Master verified business leads table)
CREATE TABLE IF NOT EXISTS public.companies (
    company_id TEXT PRIMARY KEY,
    company_name TEXT NOT NULL,
    industry_category TEXT NOT NULL,
    industry_subcategory TEXT DEFAULT '',
    country TEXT DEFAULT 'India',
    state TEXT DEFAULT '',
    city TEXT DEFAULT '',
    locality TEXT DEFAULT '',
    website TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    email TEXT DEFAULT '',
    contact_person TEXT DEFAULT '',
    contact_role TEXT DEFAULT '',
    company_size TEXT DEFAULT 'unknown',
    company_age TEXT DEFAULT 'unknown',
    services JSONB DEFAULT '[]'::jsonb,
    location_type TEXT DEFAULT 'unverified',
    verification_status TEXT DEFAULT 'unverified',
    lead_quality_score INT DEFAULT 0,
    score_reason TEXT DEFAULT '',
    cde_run_id TEXT DEFAULT '',
    bda_status TEXT DEFAULT '',
    cde_score NUMERIC DEFAULT 0.0,
    cde_tier TEXT DEFAULT '',
    unified_priority_score NUMERIC DEFAULT 0.0,
    priority_band TEXT DEFAULT 'UNRESEARCHED',
    priority_reason TEXT DEFAULT '',
    tenant_id TEXT DEFAULT 'default',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_verified_at TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_companies_city ON public.companies(LOWER(city));
CREATE INDEX IF NOT EXISTS idx_companies_phone ON public.companies(phone) WHERE phone != '';
CREATE INDEX IF NOT EXISTS idx_companies_category ON public.companies(LOWER(industry_category));
CREATE INDEX IF NOT EXISTS idx_companies_updated ON public.companies(updated_at DESC);

-- 2. COMPANY EVIDENCE (Auditable proof & excerpts from crawled websites)
CREATE TABLE IF NOT EXISTS public.company_evidence (
    evidence_id BIGSERIAL PRIMARY KEY,
    company_id TEXT NOT NULL REFERENCES public.companies(company_id) ON DELETE CASCADE,
    field_name TEXT NOT NULL,
    field_value TEXT NOT NULL,
    source_url TEXT NOT NULL,
    evidence_excerpt TEXT DEFAULT '',
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    verification_status TEXT DEFAULT 'verified'
);

CREATE INDEX IF NOT EXISTS idx_evidence_company_id ON public.company_evidence(company_id);
CREATE INDEX IF NOT EXISTS idx_evidence_field ON public.company_evidence(field_name);

-- 3. DOMAIN POLICY (Robots.txt compliance, polite delay & safety blocks)
CREATE TABLE IF NOT EXISTS public.domain_policy (
    domain TEXT PRIMARY KEY,
    robots_status TEXT DEFAULT 'unknown',
    terms_review_status TEXT DEFAULT 'unreviewed',
    crawl_permission_status TEXT DEFAULT 'allowed',
    user_agent TEXT DEFAULT '',
    crawl_delay NUMERIC DEFAULT 0.0,
    last_policy_check TEXT DEFAULT '',
    block_reason TEXT DEFAULT ''
);

-- 4. DISCOVERED URLS (Public-web discovery candidates & discovery diagnostics)
CREATE TABLE IF NOT EXISTS public.discovered_urls (
    url_id BIGSERIAL PRIMARY KEY,
    normalized_url TEXT NOT NULL,
    domain TEXT NOT NULL,
    discovery_query TEXT DEFAULT '',
    discovery_method TEXT DEFAULT 'public_web',
    discovered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    relevance_status TEXT DEFAULT 'pending',
    crawl_status TEXT DEFAULT 'pending'
);

CREATE INDEX IF NOT EXISTS idx_disc_urls_domain ON public.discovered_urls(domain);
CREATE INDEX IF NOT EXISTS idx_disc_urls_crawl_status ON public.discovered_urls(crawl_status);

-- 5. CRAWL FRONTIER (Priority queue for parallel multi-metro crawler)
CREATE TABLE IF NOT EXISTS public.crawl_frontier (
    frontier_id BIGSERIAL PRIMARY KEY,
    url_id BIGINT,
    url TEXT NOT NULL,
    domain TEXT NOT NULL,
    priority INT DEFAULT 10,
    depth INT DEFAULT 0,
    status TEXT DEFAULT 'pending',
    retry_count INT DEFAULT 0,
    next_attempt_at NUMERIC DEFAULT 0,
    last_error TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_frontier_status ON public.crawl_frontier(status, priority DESC);

-- 6. RESEARCH RUNS (Audit trail for targeted & autonomous research runs)
CREATE TABLE IF NOT EXISTS public.research_runs (
    run_id TEXT PRIMARY KEY,
    industry TEXT NOT NULL,
    country TEXT DEFAULT 'India',
    state TEXT DEFAULT '',
    city TEXT NOT NULL,
    locality TEXT DEFAULT '',
    trigger_type TEXT DEFAULT 'api',
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TEXT DEFAULT '',
    execution_status TEXT DEFAULT 'queued',
    urls_discovered INT DEFAULT 0,
    urls_crawled INT DEFAULT 0,
    businesses_identified INT DEFAULT 0,
    businesses_validated INT DEFAULT 0,
    export_location TEXT DEFAULT '',
    error_message TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_runs_city ON public.research_runs(LOWER(city));
CREATE INDEX IF NOT EXISTS idx_runs_status ON public.research_runs(execution_status);

-- 7. RESEARCH CHECKPOINTS (Incremental recovery checkpoints)
CREATE TABLE IF NOT EXISTS public.research_checkpoints (
    checkpoint_id BIGSERIAL PRIMARY KEY,
    run_id TEXT NOT NULL,
    stage TEXT NOT NULL,
    last_processed_item TEXT DEFAULT '',
    checkpoint_data JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_checkpoints_run_id ON public.research_checkpoints(run_id);

-- Enable Row Level Security (RLS) and permit service/anon read policies
ALTER TABLE public.companies ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.company_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.domain_policy ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.discovered_urls ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.crawl_frontier ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.research_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.research_checkpoints ENABLE ROW LEVEL SECURITY;

-- Allow public read access (or authenticated) for leads viewing
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Allow public read access on companies') THEN
        CREATE POLICY "Allow public read access on companies" ON public.companies FOR SELECT USING (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Allow service role full access on companies') THEN
        CREATE POLICY "Allow service role full access on companies" ON public.companies FOR ALL USING (true);
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Allow public read access on company_evidence') THEN
        CREATE POLICY "Allow public read access on company_evidence" ON public.company_evidence FOR SELECT USING (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Allow service role full access on company_evidence') THEN
        CREATE POLICY "Allow service role full access on company_evidence" ON public.company_evidence FOR ALL USING (true);
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Allow service role full access on domain_policy') THEN
        CREATE POLICY "Allow service role full access on domain_policy" ON public.domain_policy FOR ALL USING (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Allow service role full access on discovered_urls') THEN
        CREATE POLICY "Allow service role full access on discovered_urls" ON public.discovered_urls FOR ALL USING (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Allow service role full access on crawl_frontier') THEN
        CREATE POLICY "Allow service role full access on crawl_frontier" ON public.crawl_frontier FOR ALL USING (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Allow service role full access on research_runs') THEN
        CREATE POLICY "Allow service role full access on research_runs" ON public.research_runs FOR ALL USING (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Allow service role full access on research_checkpoints') THEN
        CREATE POLICY "Allow service role full access on research_checkpoints" ON public.research_checkpoints FOR ALL USING (true);
    END IF;
END $$;

-- 8. CDE RUNS (Customer Discovery Engine multi-agent pipeline state)
CREATE TABLE IF NOT EXISTS public.cde_runs (
    run_id TEXT PRIMARY KEY,
    company_id TEXT DEFAULT '',
    company TEXT DEFAULT '',
    website TEXT DEFAULT '',
    city TEXT DEFAULT '',
    industry TEXT DEFAULT '',
    status TEXT DEFAULT 'RUNNING',
    reported_score NUMERIC,
    reported_tier TEXT DEFAULT '',
    campaign_id TEXT DEFAULT '',
    icp_id TEXT DEFAULT '',
    icp_hash TEXT DEFAULT '',
    tenant_id TEXT DEFAULT 'default',
    llm_tokens_in INT DEFAULT 0,
    llm_tokens_out INT DEFAULT 0,
    estimated_cost_usd NUMERIC DEFAULT 0.0,
    state_json TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_cde_runs_company_id ON public.cde_runs(company_id);
CREATE INDEX IF NOT EXISTS idx_cde_runs_status ON public.cde_runs(status);

-- 9. CDE EVENTS (Customer Discovery Engine audit trace events)
CREATE TABLE IF NOT EXISTS public.cde_events (
    id BIGSERIAL PRIMARY KEY,
    run_id TEXT NOT NULL,
    ts TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    type TEXT,
    stage TEXT,
    agent TEXT,
    payload TEXT
);

CREATE INDEX IF NOT EXISTS idx_cde_events_run_id ON public.cde_events(run_id);

-- 10. CAMPAIGN ICPS (Campaign-specific Ideal Customer Profiles)
CREATE TABLE IF NOT EXISTS public.campaign_icps (
    icp_id TEXT PRIMARY KEY,
    campaign_id TEXT DEFAULT '',
    icp_name TEXT NOT NULL,
    description TEXT DEFAULT '',
    industry_category TEXT DEFAULT '',
    target_cities JSONB DEFAULT '[]'::jsonb,
    target_localities JSONB DEFAULT '[]'::jsonb,
    target_offerings JSONB DEFAULT '[]'::jsonb,
    required_signals JSONB DEFAULT '[]'::jsonb,
    exclusion_signals JSONB DEFAULT '[]'::jsonb,
    criteria_weights JSONB DEFAULT '{}'::jsonb,
    tenant_id TEXT DEFAULT 'default',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
-- =========================================================================

-- =========================================================================
-- Stage 1 & Stage 2 SaaS Upgrade: Authentication, Subscriptions & Quotas
-- =========================================================================

-- Additive tenant/owner columns on existing tables (safe on existing DBs)
ALTER TABLE public.companies ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';
ALTER TABLE public.research_runs ADD COLUMN IF NOT EXISTS tenant_id TEXT DEFAULT 'default';
ALTER TABLE public.research_runs ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';
ALTER TABLE public.research_runs ADD COLUMN IF NOT EXISTS requested_limit INT DEFAULT 0;
ALTER TABLE public.email_events ADD COLUMN IF NOT EXISTS tenant_id TEXT DEFAULT 'default';
ALTER TABLE public.email_events ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';
ALTER TABLE public.email_followups ADD COLUMN IF NOT EXISTS tenant_id TEXT DEFAULT 'default';
ALTER TABLE public.email_followups ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';

CREATE INDEX IF NOT EXISTS idx_companies_tenant_city ON public.companies(tenant_id, LOWER(city));
CREATE INDEX IF NOT EXISTS idx_research_runs_tenant ON public.research_runs(tenant_id, started_at DESC);

-- 19. USERS (Authentication & Profile)
CREATE TABLE IF NOT EXISTS public.users (
    user_id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    email_verified_at TEXT DEFAULT '',
    terms_accepted_at TEXT DEFAULT '',
    last_login_at TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_email_lower ON public.users(LOWER(email));

-- 20. USER SESSIONS (Hashed opaque session, reset & verification tokens)
CREATE TABLE IF NOT EXISTS public.user_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    token_type TEXT NOT NULL DEFAULT 'session',
    remember_me BOOLEAN NOT NULL DEFAULT FALSE,
    ip_address TEXT DEFAULT '',
    user_agent TEXT DEFAULT '',
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ DEFAULT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_sessions_user ON public.user_sessions(user_id, token_type);
CREATE INDEX IF NOT EXISTS idx_user_sessions_expires ON public.user_sessions(expires_at);

-- 21. AUTH RATE LIMITS (Persistent brute-force protection)
CREATE TABLE IF NOT EXISTS public.auth_rate_limits (
    bucket_key TEXT PRIMARY KEY,
    attempts INT NOT NULL DEFAULT 0,
    window_start DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    blocked_until DOUBLE PRECISION NOT NULL DEFAULT 0.0
);

-- 22. SUBSCRIPTION PLANS (Centralized configurable pricing & quotas)
CREATE TABLE IF NOT EXISTS public.subscription_plans (
    plan_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    tagline TEXT DEFAULT '',
    monthly_price NUMERIC DEFAULT NULL,
    annual_price NUMERIC DEFAULT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    is_custom_pricing BOOLEAN NOT NULL DEFAULT FALSE,
    contact_sales_required BOOLEAN NOT NULL DEFAULT FALSE,
    is_highlighted BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    reset_interval TEXT NOT NULL DEFAULT 'monthly',
    monthly_credits INT NOT NULL DEFAULT 100,
    daily_request_limit INT NOT NULL DEFAULT 10,
    max_results_per_request INT NOT NULL DEFAULT 25,
    max_concurrent_jobs INT NOT NULL DEFAULT 1,
    max_cde_per_run INT NOT NULL DEFAULT 1,
    max_cities_per_job INT NOT NULL DEFAULT 1,
    max_ai_requests_per_month INT NOT NULL DEFAULT 20,
    max_exports_per_day INT NOT NULL DEFAULT 2,
    history_retention_days INT NOT NULL DEFAULT 7,
    requests_per_minute INT NOT NULL DEFAULT 15,
    features_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    sort_order INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 23. USER SUBSCRIPTIONS
CREATE TABLE IF NOT EXISTS public.user_subscriptions (
    subscription_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL UNIQUE REFERENCES public.users(user_id) ON DELETE CASCADE,
    plan_id TEXT NOT NULL REFERENCES public.subscription_plans(plan_id),
    billing_cycle TEXT NOT NULL DEFAULT 'monthly',
    status TEXT NOT NULL DEFAULT 'active',
    current_period_start TIMESTAMPTZ NOT NULL,
    current_period_end TIMESTAMPTZ NOT NULL,
    cancel_at_period_end BOOLEAN NOT NULL DEFAULT FALSE,
    cancelled_at TEXT DEFAULT '',
    payment_provider TEXT NOT NULL DEFAULT 'none',
    external_subscription_id TEXT DEFAULT '',
    pending_plan_id TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_subs_status ON public.user_subscriptions(status);

-- 24. USAGE PERIODS (Daily & monthly counters per user)
CREATE TABLE IF NOT EXISTS public.usage_periods (
    id BIGSERIAL PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    period_type TEXT NOT NULL,
    period_key TEXT NOT NULL,
    credits_used INT NOT NULL DEFAULT 0,
    credits_reserved INT NOT NULL DEFAULT 0,
    requests_count INT NOT NULL DEFAULT 0,
    ai_requests_count INT NOT NULL DEFAULT 0,
    exports_count INT NOT NULL DEFAULT 0,
    jobs_started INT NOT NULL DEFAULT 0,
    jobs_succeeded INT NOT NULL DEFAULT 0,
    jobs_failed INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(user_id, period_type, period_key)
);

CREATE INDEX IF NOT EXISTS idx_usage_periods_lookup ON public.usage_periods(user_id, period_type, period_key);

-- 25. USAGE LEDGER (Idempotent reserve / settle / refund audit log)
CREATE TABLE IF NOT EXISTS public.usage_ledger (
    entry_id TEXT PRIMARY KEY,
    idempotency_key TEXT UNIQUE NOT NULL,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    job_id TEXT DEFAULT '',
    action_type TEXT NOT NULL,
    resource_type TEXT NOT NULL DEFAULT 'scraping_credit',
    credits_delta INT NOT NULL DEFAULT 0,
    reserved_amount INT NOT NULL DEFAULT 0,
    settled_amount INT NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'reserved',
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_usage_ledger_user ON public.usage_ledger(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_usage_ledger_job ON public.usage_ledger(job_id);

-- 26. ACTIVE JOBS (Concurrency cap enforcement)
CREATE TABLE IF NOT EXISTS public.active_jobs (
    job_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running',
    reserved_credits INT NOT NULL DEFAULT 0,
    committed_credits INT NOT NULL DEFAULT 0,
    requested_limit INT NOT NULL DEFAULT 0,
    actual_results INT NOT NULL DEFAULT 0,
    error_message TEXT DEFAULT '',
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_active_jobs_user_status ON public.active_jobs(user_id, status);

-- 27. API REQUEST WINDOWS (Per-minute rate limit buckets)
CREATE TABLE IF NOT EXISTS public.api_request_windows (
    bucket_key TEXT PRIMARY KEY,
    count INT NOT NULL DEFAULT 0,
    window_start DOUBLE PRECISION NOT NULL DEFAULT 0.0
);

-- 28. PAYMENT TRANSACTIONS (Verified webhook-backed audit log)
CREATE TABLE IF NOT EXISTS public.payment_transactions (
    transaction_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    plan_id TEXT NOT NULL,
    billing_cycle TEXT NOT NULL DEFAULT 'monthly',
    amount NUMERIC DEFAULT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    provider TEXT NOT NULL DEFAULT 'none',
    provider_reference TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending_provider_setup',
    idempotency_key TEXT UNIQUE NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pay_tx_user ON public.payment_transactions(user_id, created_at DESC);

-- 29. PLAN CHANGE REQUESTS (Pending upgrades & Enterprise Contact Sales inquiries)
CREATE TABLE IF NOT EXISTS public.plan_change_requests (
    request_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    current_plan_id TEXT NOT NULL,
    requested_plan_id TEXT NOT NULL,
    billing_cycle TEXT NOT NULL DEFAULT 'monthly',
    request_type TEXT NOT NULL,
    status TEXT NOT NULL,
    notes TEXT DEFAULT '',
    contact_email TEXT DEFAULT '',
    organization TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_plan_req_user ON public.plan_change_requests(user_id, created_at DESC);

-- Enable RLS on all auth & SaaS tables (restrict access strictly to service_role; never public read)
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.auth_rate_limits ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.subscription_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_subscriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.usage_periods ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.usage_ledger ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.active_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.api_request_windows ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payment_transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.plan_change_requests ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'users', 'user_sessions', 'auth_rate_limits', 'subscription_plans',
        'user_subscriptions', 'usage_periods', 'usage_ledger', 'active_jobs',
        'api_request_windows', 'payment_transactions', 'plan_change_requests'
    ] LOOP
        IF NOT EXISTS (
            SELECT 1 FROM pg_policies
            WHERE tablename = tbl AND policyname = 'Service role only on ' || tbl
        ) THEN
            EXECUTE format(
                'CREATE POLICY "Service role only on %s" ON public.%I FOR ALL USING (auth.role() = ''service_role'')',
                tbl, tbl
            );
        END IF;
    END LOOP;
END $$;

-- 11. CAMPAIGN COMPANIES (Many-to-many campaign-to-company references)
CREATE TABLE IF NOT EXISTS public.campaign_companies (
    id BIGSERIAL PRIMARY KEY,
    campaign_id TEXT NOT NULL,
    company_id TEXT NOT NULL REFERENCES public.companies(company_id) ON DELETE CASCADE,
    run_id TEXT DEFAULT '',
    city TEXT DEFAULT '',
    locality_matched TEXT DEFAULT '',
    industry_category TEXT DEFAULT '',
    icp_id TEXT DEFAULT '',
    tenant_id TEXT DEFAULT 'default',
    discovered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(campaign_id, company_id)
);

ALTER TABLE public.cde_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.cde_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.campaign_icps ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.campaign_companies ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Allow service role full access on cde_runs') THEN
        CREATE POLICY "Allow service role full access on cde_runs" ON public.cde_runs FOR ALL USING (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Allow service role full access on cde_events') THEN
        CREATE POLICY "Allow service role full access on cde_events" ON public.cde_events FOR ALL USING (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Allow service role full access on campaign_icps') THEN
        CREATE POLICY "Allow service role full access on campaign_icps" ON public.campaign_icps FOR ALL USING (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Allow service role full access on campaign_companies') THEN
        CREATE POLICY "Allow service role full access on campaign_companies" ON public.campaign_companies FOR ALL USING (true);
    END IF;
END $$;

-- 12. COMPANY CLIENTS (Discovered downstream clients of a target company)
CREATE TABLE IF NOT EXISTS public.company_clients (
    client_id TEXT PRIMARY KEY,
    parent_company_key TEXT NOT NULL,
    parent_company_id TEXT DEFAULT '',
    parent_company_name TEXT NOT NULL,
    parent_website TEXT DEFAULT '',
    parent_cde_run_id TEXT DEFAULT '',
    client_name TEXT NOT NULL,
    normalized_client_name TEXT NOT NULL,
    client_website TEXT DEFAULT '',
    client_industry TEXT DEFAULT '',
    service_provided TEXT DEFAULT '',
    relationship_type TEXT DEFAULT 'client',
    evidence_type TEXT DEFAULT 'case_study_text',
    evidence_url TEXT DEFAULT '',
    evidence_snippet TEXT DEFAULT '',
    confidence NUMERIC DEFAULT 0.7,
    extraction_method TEXT DEFAULT 'deterministic',
    enrichment_status TEXT DEFAULT 'discovered',
    client_company_id TEXT DEFAULT '',
    client_cde_run_id TEXT DEFAULT '',
    client_phone TEXT DEFAULT '',
    client_email TEXT DEFAULT '',
    client_city TEXT DEFAULT '',
    client_contact_person TEXT DEFAULT '',
    client_contact_role TEXT DEFAULT '',
    tenant_id TEXT DEFAULT 'default',
    discovered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(parent_company_key, normalized_client_name)
);

CREATE INDEX IF NOT EXISTS idx_comp_clients_parent_id ON public.company_clients(parent_company_id);
CREATE INDEX IF NOT EXISTS idx_comp_clients_parent_key ON public.company_clients(parent_company_key);
ALTER TABLE public.company_clients ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Allow service role full access on company_clients') THEN
        CREATE POLICY "Allow service role full access on company_clients" ON public.company_clients FOR ALL USING (true);
    END IF;
END $$;

-- 13. EMAIL SENDER PROFILES (Business identity & value proposition; never stores SMTP passwords)
CREATE TABLE IF NOT EXISTS public.email_sender_profiles (
    profile_id TEXT PRIMARY KEY,
    profile_name TEXT NOT NULL,
    sender_name TEXT NOT NULL,
    sender_email TEXT NOT NULL,
    company_name TEXT NOT NULL,
    company_website TEXT DEFAULT '',
    designation TEXT DEFAULT '',
    company_description TEXT DEFAULT '',
    products_services TEXT DEFAULT '',
    usp TEXT DEFAULT '',
    target_customer_profile TEXT DEFAULT '',
    value_proposition TEXT DEFAULT '',
    preferred_tone TEXT DEFAULT 'professional',
    default_signature TEXT DEFAULT '',
    is_default BOOLEAN DEFAULT FALSE,
    tenant_id TEXT DEFAULT 'default',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
-- =========================================================================

-- =========================================================================
-- Stage 1 & Stage 2 SaaS Upgrade: Authentication, Subscriptions & Quotas
-- =========================================================================

-- Additive tenant/owner columns on existing tables (safe on existing DBs)
ALTER TABLE public.companies ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';
ALTER TABLE public.research_runs ADD COLUMN IF NOT EXISTS tenant_id TEXT DEFAULT 'default';
ALTER TABLE public.research_runs ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';
ALTER TABLE public.research_runs ADD COLUMN IF NOT EXISTS requested_limit INT DEFAULT 0;
ALTER TABLE public.email_events ADD COLUMN IF NOT EXISTS tenant_id TEXT DEFAULT 'default';
ALTER TABLE public.email_events ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';
ALTER TABLE public.email_followups ADD COLUMN IF NOT EXISTS tenant_id TEXT DEFAULT 'default';
ALTER TABLE public.email_followups ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';

CREATE INDEX IF NOT EXISTS idx_companies_tenant_city ON public.companies(tenant_id, LOWER(city));
CREATE INDEX IF NOT EXISTS idx_research_runs_tenant ON public.research_runs(tenant_id, started_at DESC);

-- 19. USERS (Authentication & Profile)
CREATE TABLE IF NOT EXISTS public.users (
    user_id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    email_verified_at TEXT DEFAULT '',
    terms_accepted_at TEXT DEFAULT '',
    last_login_at TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_email_lower ON public.users(LOWER(email));

-- 20. USER SESSIONS (Hashed opaque session, reset & verification tokens)
CREATE TABLE IF NOT EXISTS public.user_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    token_type TEXT NOT NULL DEFAULT 'session',
    remember_me BOOLEAN NOT NULL DEFAULT FALSE,
    ip_address TEXT DEFAULT '',
    user_agent TEXT DEFAULT '',
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ DEFAULT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_sessions_user ON public.user_sessions(user_id, token_type);
CREATE INDEX IF NOT EXISTS idx_user_sessions_expires ON public.user_sessions(expires_at);

-- 21. AUTH RATE LIMITS (Persistent brute-force protection)
CREATE TABLE IF NOT EXISTS public.auth_rate_limits (
    bucket_key TEXT PRIMARY KEY,
    attempts INT NOT NULL DEFAULT 0,
    window_start DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    blocked_until DOUBLE PRECISION NOT NULL DEFAULT 0.0
);

-- 22. SUBSCRIPTION PLANS (Centralized configurable pricing & quotas)
CREATE TABLE IF NOT EXISTS public.subscription_plans (
    plan_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    tagline TEXT DEFAULT '',
    monthly_price NUMERIC DEFAULT NULL,
    annual_price NUMERIC DEFAULT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    is_custom_pricing BOOLEAN NOT NULL DEFAULT FALSE,
    contact_sales_required BOOLEAN NOT NULL DEFAULT FALSE,
    is_highlighted BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    reset_interval TEXT NOT NULL DEFAULT 'monthly',
    monthly_credits INT NOT NULL DEFAULT 100,
    daily_request_limit INT NOT NULL DEFAULT 10,
    max_results_per_request INT NOT NULL DEFAULT 25,
    max_concurrent_jobs INT NOT NULL DEFAULT 1,
    max_cde_per_run INT NOT NULL DEFAULT 1,
    max_cities_per_job INT NOT NULL DEFAULT 1,
    max_ai_requests_per_month INT NOT NULL DEFAULT 20,
    max_exports_per_day INT NOT NULL DEFAULT 2,
    history_retention_days INT NOT NULL DEFAULT 7,
    requests_per_minute INT NOT NULL DEFAULT 15,
    features_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    sort_order INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 23. USER SUBSCRIPTIONS
CREATE TABLE IF NOT EXISTS public.user_subscriptions (
    subscription_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL UNIQUE REFERENCES public.users(user_id) ON DELETE CASCADE,
    plan_id TEXT NOT NULL REFERENCES public.subscription_plans(plan_id),
    billing_cycle TEXT NOT NULL DEFAULT 'monthly',
    status TEXT NOT NULL DEFAULT 'active',
    current_period_start TIMESTAMPTZ NOT NULL,
    current_period_end TIMESTAMPTZ NOT NULL,
    cancel_at_period_end BOOLEAN NOT NULL DEFAULT FALSE,
    cancelled_at TEXT DEFAULT '',
    payment_provider TEXT NOT NULL DEFAULT 'none',
    external_subscription_id TEXT DEFAULT '',
    pending_plan_id TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_subs_status ON public.user_subscriptions(status);

-- 24. USAGE PERIODS (Daily & monthly counters per user)
CREATE TABLE IF NOT EXISTS public.usage_periods (
    id BIGSERIAL PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    period_type TEXT NOT NULL,
    period_key TEXT NOT NULL,
    credits_used INT NOT NULL DEFAULT 0,
    credits_reserved INT NOT NULL DEFAULT 0,
    requests_count INT NOT NULL DEFAULT 0,
    ai_requests_count INT NOT NULL DEFAULT 0,
    exports_count INT NOT NULL DEFAULT 0,
    jobs_started INT NOT NULL DEFAULT 0,
    jobs_succeeded INT NOT NULL DEFAULT 0,
    jobs_failed INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(user_id, period_type, period_key)
);

CREATE INDEX IF NOT EXISTS idx_usage_periods_lookup ON public.usage_periods(user_id, period_type, period_key);

-- 25. USAGE LEDGER (Idempotent reserve / settle / refund audit log)
CREATE TABLE IF NOT EXISTS public.usage_ledger (
    entry_id TEXT PRIMARY KEY,
    idempotency_key TEXT UNIQUE NOT NULL,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    job_id TEXT DEFAULT '',
    action_type TEXT NOT NULL,
    resource_type TEXT NOT NULL DEFAULT 'scraping_credit',
    credits_delta INT NOT NULL DEFAULT 0,
    reserved_amount INT NOT NULL DEFAULT 0,
    settled_amount INT NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'reserved',
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_usage_ledger_user ON public.usage_ledger(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_usage_ledger_job ON public.usage_ledger(job_id);

-- 26. ACTIVE JOBS (Concurrency cap enforcement)
CREATE TABLE IF NOT EXISTS public.active_jobs (
    job_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running',
    reserved_credits INT NOT NULL DEFAULT 0,
    committed_credits INT NOT NULL DEFAULT 0,
    requested_limit INT NOT NULL DEFAULT 0,
    actual_results INT NOT NULL DEFAULT 0,
    error_message TEXT DEFAULT '',
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_active_jobs_user_status ON public.active_jobs(user_id, status);

-- 27. API REQUEST WINDOWS (Per-minute rate limit buckets)
CREATE TABLE IF NOT EXISTS public.api_request_windows (
    bucket_key TEXT PRIMARY KEY,
    count INT NOT NULL DEFAULT 0,
    window_start DOUBLE PRECISION NOT NULL DEFAULT 0.0
);

-- 28. PAYMENT TRANSACTIONS (Verified webhook-backed audit log)
CREATE TABLE IF NOT EXISTS public.payment_transactions (
    transaction_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    plan_id TEXT NOT NULL,
    billing_cycle TEXT NOT NULL DEFAULT 'monthly',
    amount NUMERIC DEFAULT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    provider TEXT NOT NULL DEFAULT 'none',
    provider_reference TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending_provider_setup',
    idempotency_key TEXT UNIQUE NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pay_tx_user ON public.payment_transactions(user_id, created_at DESC);

-- 29. PLAN CHANGE REQUESTS (Pending upgrades & Enterprise Contact Sales inquiries)
CREATE TABLE IF NOT EXISTS public.plan_change_requests (
    request_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    current_plan_id TEXT NOT NULL,
    requested_plan_id TEXT NOT NULL,
    billing_cycle TEXT NOT NULL DEFAULT 'monthly',
    request_type TEXT NOT NULL,
    status TEXT NOT NULL,
    notes TEXT DEFAULT '',
    contact_email TEXT DEFAULT '',
    organization TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_plan_req_user ON public.plan_change_requests(user_id, created_at DESC);

-- Enable RLS on all auth & SaaS tables (restrict access strictly to service_role; never public read)
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.auth_rate_limits ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.subscription_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_subscriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.usage_periods ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.usage_ledger ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.active_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.api_request_windows ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payment_transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.plan_change_requests ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'users', 'user_sessions', 'auth_rate_limits', 'subscription_plans',
        'user_subscriptions', 'usage_periods', 'usage_ledger', 'active_jobs',
        'api_request_windows', 'payment_transactions', 'plan_change_requests'
    ] LOOP
        IF NOT EXISTS (
            SELECT 1 FROM pg_policies
            WHERE tablename = tbl AND policyname = 'Service role only on ' || tbl
        ) THEN
            EXECUTE format(
                'CREATE POLICY "Service role only on %s" ON public.%I FOR ALL USING (auth.role() = ''service_role'')',
                tbl, tbl
            );
        END IF;
    END LOOP;
END $$;

-- 14. EMAIL CAMPAIGNS
CREATE TABLE IF NOT EXISTS public.email_campaigns (
    campaign_id TEXT PRIMARY KEY,
    campaign_name TEXT NOT NULL,
    objective TEXT DEFAULT '',
    source_scrape_campaign_id TEXT DEFAULT '',
    sender_profile_id TEXT DEFAULT '',
    sender_profile_json JSONB DEFAULT '{}'::jsonb,
    target_industry TEXT DEFAULT '',
    target_city TEXT DEFAULT '',
    selected_company_ids_json JSONB DEFAULT '[]'::jsonb,
    qualification_filters_json JSONB DEFAULT '{}'::jsonb,
    promoted_offering TEXT DEFAULT '',
    value_proposition TEXT DEFAULT '',
    email_tone TEXT DEFAULT 'professional',
    call_to_action TEXT DEFAULT '',
    max_recipients INT DEFAULT 50,
    daily_sending_limit INT DEFAULT 25,
    generation_settings_json JSONB DEFAULT '{}'::jsonb,
    approval_mode TEXT DEFAULT 'manual',
    auto_send_enabled BOOLEAN DEFAULT FALSE,
    status TEXT DEFAULT 'draft',
    total_selected_leads INT DEFAULT 0,
    total_eligible_leads INT DEFAULT 0,
    total_generated_emails INT DEFAULT 0,
    total_approved_emails INT DEFAULT 0,
    total_queued_emails INT DEFAULT 0,
    total_sent_emails INT DEFAULT 0,
    total_failed_emails INT DEFAULT 0,
    total_suppressed_emails INT DEFAULT 0,
    tenant_id TEXT DEFAULT 'default',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TEXT DEFAULT ''
);

-- 15. EMAIL MESSAGES (Persistent sending queue & personalization audit)
CREATE TABLE IF NOT EXISTS public.email_messages (
    email_id TEXT PRIMARY KEY,
    campaign_id TEXT NOT NULL REFERENCES public.email_campaigns(campaign_id) ON DELETE CASCADE,
    company_id TEXT NOT NULL REFERENCES public.companies(company_id) ON DELETE CASCADE,
    recipient_email TEXT NOT NULL,
    recipient_name TEXT DEFAULT '',
    recipient_role TEXT DEFAULT '',
    recipient_company TEXT DEFAULT '',
    subject TEXT NOT NULL,
    body_text TEXT NOT NULL,
    body_html TEXT DEFAULT '',
    personalization_context_json JSONB DEFAULT '{}'::jsonb,
    evidence_references_json JSONB DEFAULT '[]'::jsonb,
    cde_run_id TEXT DEFAULT '',
    email_status TEXT DEFAULT 'draft',
    approval_status TEXT DEFAULT 'pending',
    provider_name TEXT DEFAULT 'smtp',
    provider_message_id TEXT DEFAULT '',
    provider_response TEXT DEFAULT '',
    idempotency_key TEXT UNIQUE NOT NULL,
    unsubscribe_token TEXT UNIQUE NOT NULL,
    dispatch_phase TEXT DEFAULT '',
    retry_count INT DEFAULT 0,
    max_retries INT DEFAULT 3,
    next_attempt_at NUMERIC DEFAULT 0,
    locked_at TEXT DEFAULT '',
    last_error TEXT DEFAULT '',
    is_followup BOOLEAN DEFAULT FALSE,
    parent_email_id TEXT DEFAULT '',
    followup_step INT DEFAULT 0,
    sent_at TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(campaign_id, company_id, recipient_email, followup_step)
);

-- 16. EMAIL SUPPRESSIONS (Permanent opt-out & bounce registry)
CREATE TABLE IF NOT EXISTS public.email_suppressions (
    suppression_id BIGSERIAL PRIMARY KEY,
    email_address TEXT UNIQUE NOT NULL,
    reason TEXT NOT NULL,
    source TEXT DEFAULT 'system',
    company_id TEXT DEFAULT '',
    campaign_id TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    suppressed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 17. EMAIL EVENTS (Delivery & outreach audit log)
CREATE TABLE IF NOT EXISTS public.email_events (
    event_id BIGSERIAL PRIMARY KEY,
    campaign_id TEXT DEFAULT '',
    email_id TEXT DEFAULT '',
    company_id TEXT DEFAULT '',
    recipient_email TEXT DEFAULT '',
    event_type TEXT NOT NULL,
    details_json JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 18. EMAIL FOLLOWUPS (Extensible follow-up scheduling & reply/opt-out guard)
CREATE TABLE IF NOT EXISTS public.email_followups (
    followup_id TEXT PRIMARY KEY,
    campaign_id TEXT NOT NULL REFERENCES public.email_campaigns(campaign_id) ON DELETE CASCADE,
    parent_email_id TEXT NOT NULL REFERENCES public.email_messages(email_id) ON DELETE CASCADE,
    company_id TEXT NOT NULL,
    recipient_email TEXT NOT NULL,
    step_number INT DEFAULT 1,
    delay_days INT DEFAULT 3,
    scheduled_for TEXT NOT NULL,
    template_name TEXT DEFAULT 'gentle_checkin',
    status TEXT DEFAULT 'scheduled',
    reply_detected BOOLEAN DEFAULT FALSE,
    reply_detection_source TEXT DEFAULT '',
    cancellation_reason TEXT DEFAULT '',
    generated_email_id TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =========================================================================
-- Stage 1 & Stage 2 SaaS Upgrade: Authentication, Subscriptions & Quotas
-- =========================================================================

-- Additive tenant/owner columns on existing tables (safe on existing DBs)
ALTER TABLE public.companies ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';
ALTER TABLE public.research_runs ADD COLUMN IF NOT EXISTS tenant_id TEXT DEFAULT 'default';
ALTER TABLE public.research_runs ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';
ALTER TABLE public.research_runs ADD COLUMN IF NOT EXISTS requested_limit INT DEFAULT 0;
ALTER TABLE public.email_events ADD COLUMN IF NOT EXISTS tenant_id TEXT DEFAULT 'default';
ALTER TABLE public.email_events ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';
ALTER TABLE public.email_followups ADD COLUMN IF NOT EXISTS tenant_id TEXT DEFAULT 'default';
ALTER TABLE public.email_followups ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';

CREATE INDEX IF NOT EXISTS idx_companies_tenant_city ON public.companies(tenant_id, LOWER(city));
CREATE INDEX IF NOT EXISTS idx_research_runs_tenant ON public.research_runs(tenant_id, started_at DESC);

-- 19. USERS (Authentication & Profile)
CREATE TABLE IF NOT EXISTS public.users (
    user_id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    email_verified_at TEXT DEFAULT '',
    terms_accepted_at TEXT DEFAULT '',
    last_login_at TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_email_lower ON public.users(LOWER(email));

-- 20. USER SESSIONS (Hashed opaque session, reset & verification tokens)
CREATE TABLE IF NOT EXISTS public.user_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    token_type TEXT NOT NULL DEFAULT 'session',
    remember_me BOOLEAN NOT NULL DEFAULT FALSE,
    ip_address TEXT DEFAULT '',
    user_agent TEXT DEFAULT '',
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ DEFAULT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_sessions_user ON public.user_sessions(user_id, token_type);
CREATE INDEX IF NOT EXISTS idx_user_sessions_expires ON public.user_sessions(expires_at);

-- 21. AUTH RATE LIMITS (Persistent brute-force protection)
CREATE TABLE IF NOT EXISTS public.auth_rate_limits (
    bucket_key TEXT PRIMARY KEY,
    attempts INT NOT NULL DEFAULT 0,
    window_start DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    blocked_until DOUBLE PRECISION NOT NULL DEFAULT 0.0
);

-- 22. SUBSCRIPTION PLANS (Centralized configurable pricing & quotas)
CREATE TABLE IF NOT EXISTS public.subscription_plans (
    plan_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    tagline TEXT DEFAULT '',
    monthly_price NUMERIC DEFAULT NULL,
    annual_price NUMERIC DEFAULT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    is_custom_pricing BOOLEAN NOT NULL DEFAULT FALSE,
    contact_sales_required BOOLEAN NOT NULL DEFAULT FALSE,
    is_highlighted BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    reset_interval TEXT NOT NULL DEFAULT 'monthly',
    monthly_credits INT NOT NULL DEFAULT 100,
    daily_request_limit INT NOT NULL DEFAULT 10,
    max_results_per_request INT NOT NULL DEFAULT 25,
    max_concurrent_jobs INT NOT NULL DEFAULT 1,
    max_cde_per_run INT NOT NULL DEFAULT 1,
    max_cities_per_job INT NOT NULL DEFAULT 1,
    max_ai_requests_per_month INT NOT NULL DEFAULT 20,
    max_exports_per_day INT NOT NULL DEFAULT 2,
    history_retention_days INT NOT NULL DEFAULT 7,
    requests_per_minute INT NOT NULL DEFAULT 15,
    features_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    sort_order INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 23. USER SUBSCRIPTIONS
CREATE TABLE IF NOT EXISTS public.user_subscriptions (
    subscription_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL UNIQUE REFERENCES public.users(user_id) ON DELETE CASCADE,
    plan_id TEXT NOT NULL REFERENCES public.subscription_plans(plan_id),
    billing_cycle TEXT NOT NULL DEFAULT 'monthly',
    status TEXT NOT NULL DEFAULT 'active',
    current_period_start TIMESTAMPTZ NOT NULL,
    current_period_end TIMESTAMPTZ NOT NULL,
    cancel_at_period_end BOOLEAN NOT NULL DEFAULT FALSE,
    cancelled_at TEXT DEFAULT '',
    payment_provider TEXT NOT NULL DEFAULT 'none',
    external_subscription_id TEXT DEFAULT '',
    pending_plan_id TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_subs_status ON public.user_subscriptions(status);

-- 24. USAGE PERIODS (Daily & monthly counters per user)
CREATE TABLE IF NOT EXISTS public.usage_periods (
    id BIGSERIAL PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    period_type TEXT NOT NULL,
    period_key TEXT NOT NULL,
    credits_used INT NOT NULL DEFAULT 0,
    credits_reserved INT NOT NULL DEFAULT 0,
    requests_count INT NOT NULL DEFAULT 0,
    ai_requests_count INT NOT NULL DEFAULT 0,
    exports_count INT NOT NULL DEFAULT 0,
    jobs_started INT NOT NULL DEFAULT 0,
    jobs_succeeded INT NOT NULL DEFAULT 0,
    jobs_failed INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(user_id, period_type, period_key)
);

CREATE INDEX IF NOT EXISTS idx_usage_periods_lookup ON public.usage_periods(user_id, period_type, period_key);

-- 25. USAGE LEDGER (Idempotent reserve / settle / refund audit log)
CREATE TABLE IF NOT EXISTS public.usage_ledger (
    entry_id TEXT PRIMARY KEY,
    idempotency_key TEXT UNIQUE NOT NULL,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    job_id TEXT DEFAULT '',
    action_type TEXT NOT NULL,
    resource_type TEXT NOT NULL DEFAULT 'scraping_credit',
    credits_delta INT NOT NULL DEFAULT 0,
    reserved_amount INT NOT NULL DEFAULT 0,
    settled_amount INT NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'reserved',
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_usage_ledger_user ON public.usage_ledger(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_usage_ledger_job ON public.usage_ledger(job_id);

-- 26. ACTIVE JOBS (Concurrency cap enforcement)
CREATE TABLE IF NOT EXISTS public.active_jobs (
    job_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running',
    reserved_credits INT NOT NULL DEFAULT 0,
    committed_credits INT NOT NULL DEFAULT 0,
    requested_limit INT NOT NULL DEFAULT 0,
    actual_results INT NOT NULL DEFAULT 0,
    error_message TEXT DEFAULT '',
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_active_jobs_user_status ON public.active_jobs(user_id, status);

-- 27. API REQUEST WINDOWS (Per-minute rate limit buckets)
CREATE TABLE IF NOT EXISTS public.api_request_windows (
    bucket_key TEXT PRIMARY KEY,
    count INT NOT NULL DEFAULT 0,
    window_start DOUBLE PRECISION NOT NULL DEFAULT 0.0
);

-- 28. PAYMENT TRANSACTIONS (Verified webhook-backed audit log)
CREATE TABLE IF NOT EXISTS public.payment_transactions (
    transaction_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    plan_id TEXT NOT NULL,
    billing_cycle TEXT NOT NULL DEFAULT 'monthly',
    amount NUMERIC DEFAULT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    provider TEXT NOT NULL DEFAULT 'none',
    provider_reference TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending_provider_setup',
    idempotency_key TEXT UNIQUE NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pay_tx_user ON public.payment_transactions(user_id, created_at DESC);

-- 29. PLAN CHANGE REQUESTS (Pending upgrades & Enterprise Contact Sales inquiries)
CREATE TABLE IF NOT EXISTS public.plan_change_requests (
    request_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    current_plan_id TEXT NOT NULL,
    requested_plan_id TEXT NOT NULL,
    billing_cycle TEXT NOT NULL DEFAULT 'monthly',
    request_type TEXT NOT NULL,
    status TEXT NOT NULL,
    notes TEXT DEFAULT '',
    contact_email TEXT DEFAULT '',
    organization TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_plan_req_user ON public.plan_change_requests(user_id, created_at DESC);

-- Enable RLS on all auth & SaaS tables (restrict access strictly to service_role; never public read)
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.auth_rate_limits ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.subscription_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_subscriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.usage_periods ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.usage_ledger ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.active_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.api_request_windows ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payment_transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.plan_change_requests ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'users', 'user_sessions', 'auth_rate_limits', 'subscription_plans',
        'user_subscriptions', 'usage_periods', 'usage_ledger', 'active_jobs',
        'api_request_windows', 'payment_transactions', 'plan_change_requests'
    ] LOOP
        IF NOT EXISTS (
            SELECT 1 FROM pg_policies
            WHERE tablename = tbl AND policyname = 'Service role only on ' || tbl
        ) THEN
            EXECUTE format(
                'CREATE POLICY "Service role only on %s" ON public.%I FOR ALL USING (auth.role() = ''service_role'')',
                tbl, tbl
            );
        END IF;
    END LOOP;
END $$;

-- Additive tenant/owner columns on existing tables (safe on existing DBs)
ALTER TABLE public.companies ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';
ALTER TABLE public.research_runs ADD COLUMN IF NOT EXISTS tenant_id TEXT DEFAULT 'default';
ALTER TABLE public.research_runs ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';
ALTER TABLE public.research_runs ADD COLUMN IF NOT EXISTS requested_limit INT DEFAULT 0;
ALTER TABLE public.email_events ADD COLUMN IF NOT EXISTS tenant_id TEXT DEFAULT 'default';
ALTER TABLE public.email_events ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';
ALTER TABLE public.email_followups ADD COLUMN IF NOT EXISTS tenant_id TEXT DEFAULT 'default';
ALTER TABLE public.email_followups ADD COLUMN IF NOT EXISTS owner_user_id TEXT DEFAULT '';

CREATE INDEX IF NOT EXISTS idx_companies_tenant_city ON public.companies(tenant_id, LOWER(city));
CREATE INDEX IF NOT EXISTS idx_research_runs_tenant ON public.research_runs(tenant_id, started_at DESC);

-- 19. USERS (Authentication & Profile)
CREATE TABLE IF NOT EXISTS public.users (
    user_id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    email_verified_at TEXT DEFAULT '',
    terms_accepted_at TEXT DEFAULT '',
    last_login_at TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_email_lower ON public.users(LOWER(email));

-- 20. USER SESSIONS (Hashed opaque session, reset & verification tokens)
CREATE TABLE IF NOT EXISTS public.user_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    token_type TEXT NOT NULL DEFAULT 'session',
    remember_me BOOLEAN NOT NULL DEFAULT FALSE,
    ip_address TEXT DEFAULT '',
    user_agent TEXT DEFAULT '',
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ DEFAULT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_sessions_user ON public.user_sessions(user_id, token_type);
CREATE INDEX IF NOT EXISTS idx_user_sessions_expires ON public.user_sessions(expires_at);

-- 21. AUTH RATE LIMITS (Persistent brute-force protection)
CREATE TABLE IF NOT EXISTS public.auth_rate_limits (
    bucket_key TEXT PRIMARY KEY,
    attempts INT NOT NULL DEFAULT 0,
    window_start DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    blocked_until DOUBLE PRECISION NOT NULL DEFAULT 0.0
);

-- 22. SUBSCRIPTION PLANS (Centralized configurable pricing & quotas)
CREATE TABLE IF NOT EXISTS public.subscription_plans (
    plan_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    tagline TEXT DEFAULT '',
    monthly_price NUMERIC DEFAULT NULL,
    annual_price NUMERIC DEFAULT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    is_custom_pricing BOOLEAN NOT NULL DEFAULT FALSE,
    contact_sales_required BOOLEAN NOT NULL DEFAULT FALSE,
    is_highlighted BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    reset_interval TEXT NOT NULL DEFAULT 'monthly',
    monthly_credits INT NOT NULL DEFAULT 100,
    daily_request_limit INT NOT NULL DEFAULT 10,
    max_results_per_request INT NOT NULL DEFAULT 25,
    max_concurrent_jobs INT NOT NULL DEFAULT 1,
    max_cde_per_run INT NOT NULL DEFAULT 1,
    max_cities_per_job INT NOT NULL DEFAULT 1,
    max_ai_requests_per_month INT NOT NULL DEFAULT 20,
    max_exports_per_day INT NOT NULL DEFAULT 2,
    history_retention_days INT NOT NULL DEFAULT 7,
    requests_per_minute INT NOT NULL DEFAULT 15,
    features_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    sort_order INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 23. USER SUBSCRIPTIONS
CREATE TABLE IF NOT EXISTS public.user_subscriptions (
    subscription_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL UNIQUE REFERENCES public.users(user_id) ON DELETE CASCADE,
    plan_id TEXT NOT NULL REFERENCES public.subscription_plans(plan_id),
    billing_cycle TEXT NOT NULL DEFAULT 'monthly',
    status TEXT NOT NULL DEFAULT 'active',
    current_period_start TIMESTAMPTZ NOT NULL,
    current_period_end TIMESTAMPTZ NOT NULL,
    cancel_at_period_end BOOLEAN NOT NULL DEFAULT FALSE,
    cancelled_at TEXT DEFAULT '',
    payment_provider TEXT NOT NULL DEFAULT 'none',
    external_subscription_id TEXT DEFAULT '',
    pending_plan_id TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_subs_status ON public.user_subscriptions(status);

-- 24. USAGE PERIODS (Daily & monthly counters per user)
CREATE TABLE IF NOT EXISTS public.usage_periods (
    id BIGSERIAL PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    period_type TEXT NOT NULL,
    period_key TEXT NOT NULL,
    credits_used INT NOT NULL DEFAULT 0,
    credits_reserved INT NOT NULL DEFAULT 0,
    requests_count INT NOT NULL DEFAULT 0,
    ai_requests_count INT NOT NULL DEFAULT 0,
    exports_count INT NOT NULL DEFAULT 0,
    jobs_started INT NOT NULL DEFAULT 0,
    jobs_succeeded INT NOT NULL DEFAULT 0,
    jobs_failed INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(user_id, period_type, period_key)
);

CREATE INDEX IF NOT EXISTS idx_usage_periods_lookup ON public.usage_periods(user_id, period_type, period_key);

-- 25. USAGE LEDGER (Idempotent reserve / settle / refund audit log)
CREATE TABLE IF NOT EXISTS public.usage_ledger (
    entry_id TEXT PRIMARY KEY,
    idempotency_key TEXT UNIQUE NOT NULL,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    job_id TEXT DEFAULT '',
    action_type TEXT NOT NULL,
    resource_type TEXT NOT NULL DEFAULT 'scraping_credit',
    credits_delta INT NOT NULL DEFAULT 0,
    reserved_amount INT NOT NULL DEFAULT 0,
    settled_amount INT NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'reserved',
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_usage_ledger_user ON public.usage_ledger(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_usage_ledger_job ON public.usage_ledger(job_id);

-- 26. ACTIVE JOBS (Concurrency cap enforcement)
CREATE TABLE IF NOT EXISTS public.active_jobs (
    job_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running',
    reserved_credits INT NOT NULL DEFAULT 0,
    committed_credits INT NOT NULL DEFAULT 0,
    requested_limit INT NOT NULL DEFAULT 0,
    actual_results INT NOT NULL DEFAULT 0,
    error_message TEXT DEFAULT '',
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_active_jobs_user_status ON public.active_jobs(user_id, status);

-- 27. API REQUEST WINDOWS (Per-minute rate limit buckets)
CREATE TABLE IF NOT EXISTS public.api_request_windows (
    bucket_key TEXT PRIMARY KEY,
    count INT NOT NULL DEFAULT 0,
    window_start DOUBLE PRECISION NOT NULL DEFAULT 0.0
);

-- 28. PAYMENT TRANSACTIONS (Verified webhook-backed audit log)
CREATE TABLE IF NOT EXISTS public.payment_transactions (
    transaction_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    plan_id TEXT NOT NULL,
    billing_cycle TEXT NOT NULL DEFAULT 'monthly',
    amount NUMERIC DEFAULT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    provider TEXT NOT NULL DEFAULT 'none',
    provider_reference TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending_provider_setup',
    idempotency_key TEXT UNIQUE NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pay_tx_user ON public.payment_transactions(user_id, created_at DESC);

-- 29. PLAN CHANGE REQUESTS (Pending upgrades & Enterprise Contact Sales inquiries)
CREATE TABLE IF NOT EXISTS public.plan_change_requests (
    request_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    current_plan_id TEXT NOT NULL,
    requested_plan_id TEXT NOT NULL,
    billing_cycle TEXT NOT NULL DEFAULT 'monthly',
    request_type TEXT NOT NULL,
    status TEXT NOT NULL,
    notes TEXT DEFAULT '',
    contact_email TEXT DEFAULT '',
    organization TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_plan_req_user ON public.plan_change_requests(user_id, created_at DESC);

-- Enable RLS on all auth & SaaS tables (restrict access strictly to service_role; never public read)
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.auth_rate_limits ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.subscription_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_subscriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.usage_periods ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.usage_ledger ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.active_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.api_request_windows ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payment_transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.plan_change_requests ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'users', 'user_sessions', 'auth_rate_limits', 'subscription_plans',
        'user_subscriptions', 'usage_periods', 'usage_ledger', 'active_jobs',
        'api_request_windows', 'payment_transactions', 'plan_change_requests'
    ] LOOP
        IF NOT EXISTS (
            SELECT 1 FROM pg_policies
            WHERE tablename = tbl AND policyname = 'Service role only on ' || tbl
        ) THEN
            EXECUTE format(
                'CREATE POLICY "Service role only on %s" ON public.%I FOR ALL USING (auth.role() = ''service_role'')',
                tbl, tbl
            );
        END IF;
    END LOOP;
END $$;

