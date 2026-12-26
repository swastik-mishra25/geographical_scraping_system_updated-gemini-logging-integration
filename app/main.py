import asyncio
from contextlib import asynccontextmanager
import hmac
import logging
import os
from pathlib import Path
import time
from typing import Any, Optional
import uuid
import warnings

# Suppress known Pydantic V1 compat UserWarning on Python 3.14+
warnings.filterwarnings(
    "ignore",
    category=UserWarning,
    module=r"fastapi\._compat\.v1",
)
warnings.filterwarnings(
    "ignore",
    message=r".*Core Pydantic V1 functionality isn't compatible.*",
)

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.types import ASGIApp, Receive, Scope, Send

from app.auth_api import (
    build_auth_router,
    get_current_user,
    get_optional_user,
    require_admin_or_api_key,
    set_account_summary_builder,
)
from app.config import DATABASE_PATH, DATA_DIR, INDUSTRY_CONFIG
from app.saas_api import build_saas_router, quota_error_to_http
from app.services.auth import set_on_user_created_hook
from app.services.usage import (
    QuotaError,
    build_account_summary,
    check_feature_access,
    consume_export_quota,
    ensure_user_subscription,
    reserve_job_quota,
    settle_job_quota,
)
from app.logging_config import (
    EXECUTION_LOG_FILE,
    configure_execution_logging,
    get_recent_execution_logs,
    log_execution,
    request_id_var,
    tenant_id_var,
    user_id_var,
)
from app.models import (
    CRMDestinationCreate,
    CRMDestinationUpdate,
    CRMExportRequest,
    CRMTestConnectionRequest,
    CampaignStartRequest,
    ScrapeRequest,
    ScrapeResponse,
    WebhookStreamBatchRequest,
    WebhookStreamBatchResponse,
)
from app.services.autonomous_worker import AUTONOMOUS_ENGINE
from app.services.webhook_batch_pipeline import process_items_through_batch_pipeline
from app.services.crm_service import (
    export_city_leads_to_all_destinations,
    export_leads_dynamic,
    export_leads_to_destination,
    test_crm_connection,
)
from app.services.env_config import (
    get_env_config_status,
    reload_runtime_environment,
    test_gemini_connection,
    update_env_config,
)
from app.services.orchestrator import execute_autonomous_run
from app.services.persistence import (
    create_research_run,
    delete_crm_destination,
    get_crm_destination,
    get_latest_checkpoint,
    get_research_run,
    list_crm_destinations,
    list_crm_export_logs,
    list_research_runs,
    save_crm_destination,
    update_crm_destination,
)
from app.services.pipeline import run_pipeline
from app.cde.api import _run_summary as _cde_run_summary, build_cde_router
from app.cde.config import Settings as CDESettings
from app.cde.llm import LLMUnavailable, NullProvider, get_llm as get_cde_llm
from app.cde.store import Store as CDEStore
from app.cde.supervisor import Engine as CDEEngine
from app.email_outreach.api import _client_is_loopback, _extract_token, build_email_router
from app.email_outreach.config import get_email_settings
from app.email_outreach.email_queue import recover_stale_in_flight_messages
from app.email_outreach.email_service import get_email_service


from app.services.legal_pages import render_legal_page
from app.services.observability import init_sentry, setup_metrics
from app.services.security import (
    PayloadSizeLimitMiddleware,
    ProxyAwareRateLimitMiddleware,
    RequestTimeoutMiddleware,
    SecurityHeadersMiddleware,
    get_cors_origins,
)

configure_execution_logging()
init_sentry()
api_logger = logging.getLogger("dakini.api")

# Wire Stage 2 subscription provisioning & account enrichment into Stage 1 auth hooks
set_on_user_created_hook(ensure_user_subscription)
set_account_summary_builder(build_account_summary)


class ExecutionLoggingMiddleware:
    """Attach X-Request-ID and record structured HTTP execution traces."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers_in = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
        req_id = (headers_in.get("x-request-id") or "").strip()[:36] or uuid.uuid4().hex[:12]
        token = request_id_var.set(req_id)
        uid_tok = user_id_var.set("-")
        tid_tok = tenant_id_var.set("-")

        method = scope.get("method", "GET")
        path = scope.get("path", "")
        is_noisy_static = path.startswith("/static/") or path.startswith("/cde/assets/")
        t0 = time.perf_counter()
        status_holder = {"code": 500}

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status_holder["code"] = int(message.get("status", 200))
                resp_headers = list(message.get("headers", []))
                resp_headers.append((b"x-request-id", req_id.encode("latin1")))
                message["headers"] = resp_headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            log_execution(
                api_logger,
                "HTTP_REQUEST_ERROR",
                f"{method} {path} raised {type(exc).__name__}",
                level=logging.ERROR,
                method=method,
                path=path,
                duration_ms=duration_ms,
                error=str(exc)[:200],
            )
            raise
        else:
            if not is_noisy_static and path != "/api/logs/recent":
                state_user = (scope.get("state") or {}).get("user") if isinstance(scope.get("state"), dict) else None
                if isinstance(state_user, dict):
                    s_uid = str(state_user.get("user_id") or "-")
                    s_tid = str(state_user.get("tenant_id") or s_uid or "-")
                    user_id_var.set(s_uid)
                    tenant_id_var.set(s_tid)
                duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                code = status_holder["code"]
                lvl = logging.ERROR if code >= 500 else (logging.WARNING if code >= 400 else logging.INFO)
                log_execution(
                    api_logger,
                    "HTTP_REQUEST",
                    f"{method} {path} -> HTTP {code}",
                    level=lvl,
                    method=method,
                    path=path,
                    status_code=code,
                    duration_ms=duration_ms,
                )
        finally:
            request_id_var.reset(token)
            user_id_var.reset(uid_tok)
            tenant_id_var.reset(tid_tok)


class GracefulCancellationMiddleware:
    """Intercept cancellations and keyboard interrupts so server shutdown/reload is clean."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        try:
            await self.app(scope, receive, send)
        except (asyncio.CancelledError, KeyboardInterrupt):
            # Cleanly absorb cancellation without logging raw ASGI exceptions
            pass


@asynccontextmanager
async def _app_lifespan(_app: FastAPI):
    svc = get_email_service()
    try:
        recover_stale_in_flight_messages(db_path=svc.db_path)
        svc.worker.start()
    except Exception:
        pass
    try:
        yield
    finally:
        try:
            svc.worker.stop(timeout=3.0)
        except Exception:
            pass


app = FastAPI(
    title="Dakini AI - Autonomous Public-Web Business Discovery System",
    version="2.0.0",
    description=(
        "Industry and Location-Driven Autonomous Public-Web Discovery, "
        "Crawling, Business Data Extraction and Validation System."
    ),
    lifespan=_app_lifespan,
)

# Middleware order (Starlette runs last-added outermost):
# SecurityHeaders -> CORS -> Prometheus -> ExecutionLogging -> RequestTimeout -> PayloadCap (413) -> RateLimit (429) -> GracefulCancel -> App
app.add_middleware(GracefulCancellationMiddleware)
app.add_middleware(ProxyAwareRateLimitMiddleware)
app.add_middleware(PayloadSizeLimitMiddleware)
app.add_middleware(RequestTimeoutMiddleware)
app.add_middleware(ExecutionLoggingMiddleware)
setup_metrics(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SecurityHeadersMiddleware)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
CDE_FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"


def get_cde_engine() -> CDEEngine:
    """Return singleton Customer Discovery Engine instance bound to the unified database."""
    if not getattr(app.state, "cde_engine", None):
        settings = CDESettings(
            research_provider=os.getenv("CDE_RESEARCH_PROVIDER", "auto"),
            llm_provider=os.getenv("CDE_LLM_PROVIDER", "none"),
        )
        try:
            llm = get_cde_llm(settings)
        except LLMUnavailable:
            llm = NullProvider()
        app.state.cde_engine = CDEEngine(
            settings,
            CDEStore(settings.database_url, settings.runs_dir),
            llm=llm,
        )
    return app.state.cde_engine


def trigger_cde_for_top_leads(
    leads: list[dict],
    top_n: int,
    city: str = "",
    category: str = "",
    campaign_id: str = "",
    icp_id: str = "",
    icp_profile: dict | None = None,
    tenant_id: str = "default",
    async_mode: bool = False,
    progress_cb: Optional[Any] = None,
) -> list[dict]:
    """Run Customer Discovery Engine multi-agent pipeline on top-N scraped leads with websites."""
    if top_n <= 0 or not leads:
        return []
    engine = get_cde_engine()
    from app.services.persistence import find_company_by_website_or_name

    eligible_targets = [
        lead for lead in leads
        if (lead.get("website") or "").strip() and (lead.get("company_name") or "").strip()
    ][:top_n]
    total_targets = len(eligible_targets)
    triggered: list[dict] = []
    for idx, lead in enumerate(eligible_targets, start=1):
        website = (lead.get("website") or "").strip()
        cname = (lead.get("company_name") or "").strip()
        if progress_cb:
            try:
                progress_cb(idx, total_targets, cname)
            except Exception:
                pass
        cid = lead.get("company_id") or ""
        if not cid:
            rec = find_company_by_website_or_name(website=website, company_name=cname, db_path=engine.settings.dakini_db_path)
            if rec:
                cid = rec.get("company_id", "")
        try:
            wf = engine.start(
                company=cname,
                website=website,
                instruction=f"Automated post-scrape deep discovery for {cname} ({city or lead.get('city', '')}).",
                company_id=cid,
                city=city or lead.get("city", ""),
                industry=category or lead.get("sector", ""),
                campaign_id=campaign_id,
                icp_id=icp_id,
                icp_profile=icp_profile,
                tenant_id=tenant_id,
                async_mode=async_mode,
            )
            summary = _cde_run_summary(wf)
            triggered.append(summary)
            if not async_mode:
                lead.update({
                    "company_id": cid or lead.get("company_id", ""),
                    "cde_run_id": wf.run_id,
                    "bda_status": wf.status,
                    "cde_score": summary.get("reported_score"),
                    "cde_tier": summary.get("reported_tier") or "",
                    "unified_priority_score": wf.unified_priority_score,
                    "priority_band": wf.priority_band or "",
                })
        except Exception as exc:
            triggered.append({"company": cname, "website": website, "status": "FAILED", "error": str(exc)})
    return triggered


class NoCacheStaticFiles(StaticFiles):
    """Static file handler that enforces immediate cache revalidation in browsers."""

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response


app.mount(
    "/static",
    NoCacheStaticFiles(directory=STATIC_DIR),
    name="static",
)


@app.get("/")
def home():
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/home", include_in_schema=False)
@app.get("/landing", include_in_schema=False)
def public_landing_page():
    """Serve the public-facing SaaS marketing homepage."""
    return FileResponse(
        STATIC_DIR / "landing.html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/about", include_in_schema=False)
def public_about_page():
    """Serve the public About Dakini AI page."""
    return FileResponse(
        STATIC_DIR / "about.html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/login", include_in_schema=False)
@app.get("/signup", include_in_schema=False)
@app.get("/register", include_in_schema=False)
@app.get("/forgot-password", include_in_schema=False)
@app.get("/reset-password", include_in_schema=False)
@app.get("/verify-email", include_in_schema=False)
def auth_pages():
    """Serve authentication views (login, signup, forgot/reset password, email verification)."""
    return FileResponse(
        STATIC_DIR / "auth.html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/pricing", include_in_schema=False)
def pricing_page():
    """Serve the dynamic SaaS pricing and feature comparison page."""
    return FileResponse(
        STATIC_DIR / "pricing.html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/usage", include_in_schema=False)
@app.get("/subscription", include_in_schema=False)
@app.get("/profile", include_in_schema=False)
def account_console_pages():
    """Serve the Account Console (Usage Dashboard, Subscription Management, Profile & History)."""
    return FileResponse(
        STATIC_DIR / "account.html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/api-docs", include_in_schema=False)
def api_limits_docs_page():
    """Serve the in-app API Limits & Plan Allowances documentation viewer."""
    return FileResponse(
        STATIC_DIR / "api_docs.html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/privacy", include_in_schema=False)
def privacy_policy_page():
    return HTMLResponse(render_legal_page("privacy"))


@app.get("/terms", include_in_schema=False)
def terms_of_service_page():
    return HTMLResponse(render_legal_page("terms"))


@app.get("/refund", include_in_schema=False)
def refund_policy_page():
    return HTMLResponse(render_legal_page("refund"))


@app.get("/billing-policy", include_in_schema=False)
def billing_policy_page():
    return HTMLResponse(render_legal_page("billing-policy"))


@app.get("/credits", include_in_schema=False)
def credits_page():
    """Serve the dedicated Buy Credits / Credit Packages page."""
    return FileResponse(
        STATIC_DIR / "credits.html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/checkout", include_in_schema=False)
def checkout_page():
    """Serve the simple Credit Checkout Order Summary page (no Razorpay SDK added)."""
    return FileResponse(
        STATIC_DIR / "checkout.html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/help", include_in_schema=False)
def help_faq_page():
    """Serve the Support, FAQ & Policies overview page."""
    return FileResponse(
        STATIC_DIR / "help.html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/cookies", include_in_schema=False)
def cookie_policy_page():
    return HTMLResponse(render_legal_page("cookies"))


@app.get("/acceptable-use", include_in_schema=False)
def acceptable_use_policy_page():
    return HTMLResponse(render_legal_page("acceptable-use"))


@app.get("/api/docs/api-limits.md", include_in_schema=False)
def raw_api_limits_markdown():
    """Serve docs/API_LIMITS.md markdown source safely."""
    doc_path = BASE_DIR.parent / "docs" / "API_LIMITS.md"
    if not doc_path.is_file():
        raise HTTPException(status_code=404, detail="docs/API_LIMITS.md not found.")
    return FileResponse(doc_path, media_type="text/markdown; charset=utf-8", filename="API_LIMITS.md")


@app.get("/health")
@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/logs/recent", dependencies=[Depends(require_admin_or_api_key)])
def get_recent_logs(
    limit: int = Query(default=100, ge=1, le=500),
    logger_prefix: str = Query(default="", description="Optional logger prefix filter, e.g. dakini.extraction or dakini.cde"),
    level: str = Query(default="", description="Optional level filter: INFO, WARNING, ERROR"),
    event: str = Query(default="", description="Optional event name substring filter, e.g. GEMINI or CDE_STAGE"),
):
    """Return recent structured execution logs (secrets automatically redacted; admin/API-key only)."""
    items = get_recent_execution_logs(limit=limit, logger_prefix=logger_prefix, level=level, event=event)
    return {
        "count": len(items),
        "log_file": str(EXECUTION_LOG_FILE),
        "logs": items,
    }


@app.get("/api/industries")
def get_industries():
    """Return all configured industry categories and their active/disabled status."""
    return [
        {
            "name": cfg["name"],
            "identifier": cfg["identifier"],
            "status": cfg["status"],
            "subcategories": cfg.get("subcategories", []),
        }
        for cfg in INDUSTRY_CONFIG.values()
    ]


@app.post("/api/scrape", response_model=ScrapeResponse)
def scrape(request: ScrapeRequest, current_user: dict[str, Any] = Depends(get_current_user)):
    """Primary web discovery endpoint with atomic backend quota enforcement."""
    eff_tenant = str(current_user["user_id"])
    db_file = os.getenv("DATABASE_PATH", DATABASE_PATH) or DATABASE_PATH
    use_multi = bool(request.multi_locality or (request.limit > 100 and not request.locality))
    cde_n = int(getattr(request, "run_cde_top_n", 0) or 0)
    extra_cde_credits = cde_n * 5
    try:
        reservation = reserve_job_quota(
            eff_tenant,
            job_type="scrape",
            requested_limit=int(request.limit),
            credits_to_reserve=int(request.limit) + extra_cde_credits,
            ai_requests_estimate=1 if (os.getenv("GEMINI_API_KEY", "").strip() and os.getenv("GEMINI_API_KEY", "").strip() != "your-gemini-api-key-here") else 0,
            multi_locality=use_multi,
            cde_top_n=cde_n,
            metadata={"city": request.city, "category": request.category, "limit": request.limit, "cde_top_n": cde_n},
            db_path=db_file,
        )
    except QuotaError as exc:
        raise quota_error_to_http(exc) from exc

    try:
        from app.services.persistence import reset_city_scrape_state, save_campaign_icp
        reset_city_scrape_state(request.city, clear_companies=False)
        eff_icp_id = (getattr(request, "icp_id", "") or "").strip()
        eff_icp_profile = getattr(request, "icp_profile", None)
        if eff_icp_profile:
            saved_icp = save_campaign_icp({**eff_icp_profile, "tenant_id": eff_tenant})
            eff_icp_id = saved_icp.get("icp_id", eff_icp_id)
        result = run_pipeline(
            city=request.city,
            category=request.category,
            limit=request.limit,
            state=request.state,
            country=request.country,
            locality=request.locality,
            phone_required=request.phone_required or request.phone_only,
            multi_locality=use_multi,
            webhook_url=request.webhook_url,
            batch_size=request.batch_size,
            icp_id=eff_icp_id,
            tenant_id=eff_tenant,
            defer_email_automation=True,
        )
        cde_triggered: list[dict[str, Any]] = []
        if cde_n > 0:
            cde_triggered = trigger_cde_for_top_leads(
                result.get("leads", []),
                top_n=cde_n,
                city=request.city,
                category=request.category,
                campaign_id=result.get("run_id", ""),
                icp_id=eff_icp_id,
                icp_profile=eff_icp_profile,
                tenant_id=eff_tenant,
                async_mode=bool(getattr(request, "run_cde_async", False)),
            )
            result["cde_runs_triggered"] = cde_triggered

        delivered_leads = len(result.get("leads") or [])
        ok_cde = sum(1 for r in cde_triggered if r.get("status") != "FAILED")
        actual_credits = min(int(request.limit), delivered_leads) + (ok_cde * 5)
        settle_status = "completed" if delivered_leads >= int(request.limit) else ("partial" if delivered_leads > 0 else "completed")
        settle_job_quota(
            reservation,
            actual_results=delivered_leads,
            actual_credits=actual_credits,
            status=settle_status,
            db_path=db_file,
        )

        # Record per-user unlocked leads & completion notification
        try:
            from app.services.product_features import create_notification, record_unlocked_leads
            cids = [str(l.get("company_id") or "") for l in (result.get("leads") or []) if l.get("company_id")]
            if cids:
                record_unlocked_leads(uid, cids, run_id=result.get("run_id", ""), db_path=db_file)
            create_notification(
                user_id=uid,
                kind="success" if delivered_leads > 0 else "info",
                title=f"Scrape finished: {request.city}",
                message=f"Found {delivered_leads} lead(s) for {request.category} in {request.city}. Unused credits refunded automatically.",
                link_url="/",
                db_path=db_file,
            )
        except Exception:
            pass

        eff_camp_id = result.get("campaign_id") or result.get("run_id", "")
        if eff_camp_id:
            try:
                from app.email_outreach.email_campaign import schedule_scrape_completion_hook
                schedule_scrape_completion_hook(
                    scrape_campaign_id=eff_camp_id,
                    city=request.city,
                    category=request.category,
                    tenant_id=eff_tenant,
                    was_cancelled=False,
                )
            except Exception:
                pass
        return result
    except (asyncio.CancelledError, KeyboardInterrupt):
        settle_job_quota(reservation, actual_results=0, actual_credits=0, status="failed", error_message="Request cancelled", db_path=db_file)
        raise
    except HTTPException:
        settle_job_quota(reservation, actual_results=0, actual_credits=0, status="failed", error_message="HTTP error", db_path=db_file)
        raise
    except Exception as exc:
        settle_job_quota(reservation, actual_results=0, actual_credits=0, status="failed", error_message=str(exc), db_path=db_file)
        raise HTTPException(
            status_code=500,
            detail=str(exc),
        ) from exc


@app.get("/api/runs")
def get_runs(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict[str, Any] = Depends(get_current_user),
):
    """Retrieve history of autonomous research runs belonging to the authenticated user."""
    return list_research_runs(limit=limit, tenant_id=str(current_user["user_id"]))


@app.get("/api/runs/{run_id}")
def get_run_details(run_id: str, current_user: dict[str, Any] = Depends(get_current_user)):
    """Retrieve execution metrics and latest checkpoint for a user's research run."""
    run = get_research_run(run_id, tenant_id=str(current_user["user_id"]))
    if not run:
        raise HTTPException(status_code=404, detail=f"Research run '{run_id}' not found.")
    checkpoint = get_latest_checkpoint(run_id)
    return {
        "run": run,
        "latest_checkpoint": checkpoint,
    }


@app.post("/api/runs")
def queue_research_run(request: ScrapeRequest, current_user: dict[str, Any] = Depends(get_current_user)):
    """Queue an autonomous research run after validating subscription plan allowances."""
    uid = str(current_user["user_id"])
    db_file = os.getenv("DATABASE_PATH", DATABASE_PATH) or DATABASE_PATH
    try:
        from app.services.usage import ensure_user_subscription
        sub = ensure_user_subscription(uid, db_path=db_file)
        plan = sub["effective_plan"]
        if request.limit > int(plan["max_results_per_request"]):
            raise QuotaError(
                f"Requested limit ({request.limit}) exceeds your {plan['name']} plan maximum of {plan['max_results_per_request']} results per request.",
                status_code=403,
                code="max_results_exceeded",
                details={"requested": request.limit, "max_results_per_request": int(plan["max_results_per_request"]), "plan_id": plan["plan_id"], "upgrade_url": "/pricing"},
            )
    except QuotaError as exc:
        raise quota_error_to_http(exc) from exc

    run_id = f"run_{uuid.uuid4().hex[:12]}"
    run_record = create_research_run(
        run_id=run_id,
        industry=request.category,
        city=request.city,
        state=request.state,
        country=request.country,
        trigger_type="api_queue",
        tenant_id=uid,
        owner_user_id=uid,
        requested_limit=request.limit,
    )
    return {
        "status": "queued",
        "run_id": run_id,
        "details": run_record,
        "message": "Run queued successfully. The autonomous worker will process it independently of the UI.",
    }


@app.post("/api/runs/{run_id}/resume")
def resume_run(run_id: str, current_user: dict[str, Any] = Depends(get_current_user)):
    """Resume an interrupted or partially completed research run owned by the authenticated user."""
    uid = str(current_user["user_id"])
    db_file = os.getenv("DATABASE_PATH", DATABASE_PATH) or DATABASE_PATH
    run = get_research_run(run_id, tenant_id=uid)
    if not run:
        raise HTTPException(status_code=404, detail=f"Research run '{run_id}' not found.")
    if run.get("execution_status") == "completed":
        return {"status": "already_completed", "run_id": run_id}

    req_limit = int(run.get("requested_limit") or 25)
    try:
        reservation = reserve_job_quota(
            uid,
            job_type="scrape",
            requested_limit=req_limit,
            metadata={"run_id": run_id, "resume": True},
            db_path=db_file,
        )
    except QuotaError as exc:
        raise quota_error_to_http(exc) from exc

    try:
        result = execute_autonomous_run(
            city=run["city"],
            category=run["industry"],
            limit=req_limit,
            state=run.get("state", ""),
            country=run.get("country", "India"),
            locality=run.get("locality", ""),
            run_id=run_id,
            trigger_type="api_resume",
            tenant_id=uid,
        )
        delivered = len(result.get("leads") or [])
        settle_job_quota(reservation, actual_results=delivered, status="completed", db_path=db_file)
        return {
            "status": "resumed_and_completed",
            "run_id": run_id,
            "result": result,
        }
    except Exception as exc:
        settle_job_quota(reservation, actual_results=0, actual_credits=0, status="failed", error_message=str(exc), db_path=db_file)
        raise


@app.get("/api/download")
def download_csv(path: str, current_user: dict[str, Any] = Depends(get_current_user)):
    """Safely download a CSV/XLSX export strictly inside DATA_DIR owned by the authenticated user."""
    data_root = DATA_DIR.resolve()
    raw_path = Path(path)
    candidate = raw_path.resolve() if raw_path.is_absolute() else (BASE_DIR.parent / raw_path).resolve()

    if candidate != data_root and data_root not in candidate.parents:
        raise HTTPException(status_code=403, detail="Access denied: path must reside within the exports directory.")
    if candidate.suffix.lower() not in {".csv", ".xlsx"}:
        raise HTTPException(status_code=403, detail="Access denied: only CSV and XLSX export files may be downloaded.")

    # Enforce user export directory scoping for non-admin users
    uid = str(current_user["user_id"])
    user_export_dir = (data_root / "exports" / uid).resolve()
    is_admin = (current_user.get("role") or "user") == "admin"
    if not is_admin and user_export_dir not in candidate.parents:
        # Also allow files directly produced by a research_run owned by this user
        user_runs = list_research_runs(limit=500, tenant_id=uid)
        allowed_paths = {
            Path(r["export_location"]).resolve()
            for r in user_runs
            if r.get("export_location")
        }
        if candidate not in allowed_paths:
            raise HTTPException(status_code=403, detail="Access denied: you do not own this export file.")

    if not candidate.is_file():
        raise HTTPException(status_code=404, detail="CSV file not found")

    media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if candidate.suffix.lower() == ".xlsx" else "text/csv"
    return FileResponse(
        candidate,
        media_type=media,
        filename=candidate.name,
    )


@app.get("/architecture")
def view_architecture():
    """Interactive architecture diagram viewer with one-click SVG/PNG export."""
    html_path = BASE_DIR.parent / "docs" / "architecture_diagram.html"
    if not html_path.exists():
        raise HTTPException(status_code=404, detail="Architecture diagram HTML not found")
    return FileResponse(html_path, media_type="text/html")


@app.get("/architecture.svg")
@app.get("/api/architecture/diagram")
def download_architecture_diagram():
    """Download vector SVG architecture diagram."""
    svg_path = BASE_DIR.parent / "architecture_diagram.svg"
    if not svg_path.exists():
        raise HTTPException(status_code=404, detail="Architecture diagram SVG not found")
    return FileResponse(
        svg_path,
        media_type="image/svg+xml",
        filename="dakini_autonomous_architecture.svg",
    )


def _fetch_user_companies_for_export(user_id: str, city: str = "", phone_only: bool = False) -> list[dict[str, Any]]:
    import sqlite3
    import json as _json
    conn = sqlite3.connect(os.getenv("DATABASE_PATH", DATABASE_PATH))
    conn.row_factory = sqlite3.Row
    try:
        query = "SELECT * FROM companies WHERE COALESCE(tenant_id, 'default') = ?"
        params: list[Any] = [user_id]
        if city.strip():
            query += " AND LOWER(city) = LOWER(?)"
            params.append(city.strip())
        if phone_only:
            query += " AND phone IS NOT NULL AND phone != ''"
        query += " ORDER BY (phone != '') DESC, updated_at DESC LIMIT 5000"
        rows = conn.execute(query, params).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            if isinstance(d.get("services"), str):
                try:
                    d["services"] = _json.loads(d["services"])
                except Exception:
                    d["services"] = []
            out.append(d)
        return out
    finally:
        conn.close()


def _enforce_export_verification(current_user: dict[str, Any]) -> None:
    from app.services.product_features import is_export_verification_required
    if is_export_verification_required() and not bool(current_user.get("email_verified")):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "email_verification_required_for_export",
                "message": "Please verify your email address before exporting leads.",
            },
        )


def _log_export_safe(user_id: str, export_type: str, city: str, row_count: int, download_url: str) -> None:
    try:
        from app.services.product_features import record_export
        record_export(
            user_id=user_id,
            export_type=export_type,
            city=city,
            row_count=row_count,
            download_url=download_url,
            credits_charged=0,
            db_path=os.getenv("DATABASE_PATH", DATABASE_PATH) or DATABASE_PATH,
        )
    except Exception:
        pass


@app.get("/api/export/excel")
def download_excel_export(city: str = "", current_user: dict[str, Any] = Depends(get_current_user)):
    """Download the authenticated user's leads as a native Excel spreadsheet (.xlsx)."""
    from app.services.exporter import export_excel
    _enforce_export_verification(current_user)
    uid = str(current_user["user_id"])
    try:
        consume_export_quota(uid, export_format="xlsx", db_path=os.getenv("DATABASE_PATH", DATABASE_PATH) or DATABASE_PATH)
    except QuotaError as exc:
        raise quota_error_to_http(exc) from exc
    leads = _fetch_user_companies_for_export(uid, city=city)
    slug = f"{city.strip().lower().replace(' ', '_')}_" if city.strip() else ""
    out_path = export_excel(leads, f"exports/{uid}/{slug}companies_leads.xlsx")
    dl_url = f"/api/export/excel?city={city.strip()}" if city.strip() else "/api/export/excel"
    _log_export_safe(uid, "xlsx", city.strip(), len(leads), dl_url)
    return FileResponse(
        out_path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename="dakini_leads_export.xlsx",
    )


@app.get("/api/export/discovery")
@app.get("/api/export/discovery/csv")
def download_discovery_csv(current_user: dict[str, Any] = Depends(get_current_user)):
    """Download discovered candidate data scoped to the authenticated user's cities/runs."""
    from app.services.exporter import export_discovery_csv
    _enforce_export_verification(current_user)
    uid = str(current_user["user_id"])
    try:
        consume_export_quota(uid, export_format="csv", db_path=os.getenv("DATABASE_PATH", DATABASE_PATH) or DATABASE_PATH)
    except QuotaError as exc:
        raise quota_error_to_http(exc) from exc
    user_companies = _fetch_user_companies_for_export(uid)
    records = [
        {
            "url": c.get("website", ""),
            "domain": (c.get("website") or "").replace("https://", "").replace("http://", "").replace("www.", "").split("/")[0],
            "query": c.get("city", ""),
            "method": "public_web",
            "title": c.get("company_name", ""),
            "crawl_status": "completed",
            "pipeline_status": c.get("verification_status", "verified"),
            "industry_match": True,
            "location_verified": c.get("location_type") != "unverified",
            "location_type": c.get("location_type", "unverified"),
            "company_name": c.get("company_name", ""),
            "reason": c.get("score_reason", ""),
        }
        for c in user_companies
    ]
    out_path = export_discovery_csv(records, f"exports/{uid}/discovery_data.csv")
    _log_export_safe(uid, "discovery_csv", "", len(records), "/api/export/discovery/csv")
    return FileResponse(
        out_path,
        media_type="text/csv",
        filename="dakini_discovery_data.csv",
    )


@app.get("/api/export/discovery/excel")
def download_discovery_excel(current_user: dict[str, Any] = Depends(get_current_user)):
    """Download the authenticated user's discovery dataset in Excel format."""
    return download_excel_export(city="", current_user=current_user)


@app.get("/api/export/companies")
def download_companies_csv(city: str = "", current_user: dict[str, Any] = Depends(get_current_user)):
    """Download the authenticated user's companies as CSV, optionally filtered by city."""
    from app.services.exporter import export_csv
    _enforce_export_verification(current_user)
    uid = str(current_user["user_id"])
    try:
        consume_export_quota(uid, export_format="csv", db_path=os.getenv("DATABASE_PATH", DATABASE_PATH) or DATABASE_PATH)
    except QuotaError as exc:
        raise quota_error_to_http(exc) from exc
    leads = _fetch_user_companies_for_export(uid, city=city)
    slug = f"{city.strip().lower().replace(' ', '_')}_" if city.strip() else ""
    out_path = export_csv(leads, f"exports/{uid}/{slug}companies_leads.csv")
    dl_url = f"/api/export/companies?city={city.strip()}" if city.strip() else "/api/export/companies"
    _log_export_safe(uid, "companies_csv", city.strip(), len(leads), dl_url)
    return FileResponse(
        out_path,
        media_type="text/csv",
        filename=f"{slug}companies_leads.csv",
    )


@app.get("/api/database/status", dependencies=[Depends(require_admin_or_api_key)])
def get_database_status():
    """Retrieve operational database status, connection metrics, and active provider (admin only)."""
    from app.config import DATABASE_PATH, USE_SUPABASE, SUPABASE_URL
    from app.services.supabase_client import SUPABASE_CLIENT
    
    supabase_test = SUPABASE_CLIENT.test_connection()
    import sqlite3
    sqlite_ok = False
    sqlite_companies = 0
    try:
        with sqlite3.connect(DATABASE_PATH) as conn:
            sqlite_companies = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
            sqlite_ok = True
    except Exception:
        pass

    active_provider = "supabase" if (USE_SUPABASE and supabase_test.get("connected")) else "sqlite"

    return {
        "active_provider": active_provider,
        "supabase": {
            "enabled": USE_SUPABASE,
            "configured": SUPABASE_CLIENT.is_configured,
            "connected": supabase_test.get("connected", False),
            "project_url": SUPABASE_URL if SUPABASE_CLIENT.is_configured else None,
            "message": supabase_test.get("message", ""),
        },
        "sqlite": {
            "available": sqlite_ok,
            "database_path": DATABASE_PATH,
            "total_companies_preserved": sqlite_companies,
        },
    }


@app.get("/api/data/counts")
def get_database_counts(city: str = "", current_user: dict[str, Any] = Depends(get_current_user)):
    """Return phone, qualified, and discovery record counts scoped to the authenticated user."""
    import sqlite3
    uid = str(current_user["user_id"])
    conn = sqlite3.connect(os.getenv("DATABASE_PATH", DATABASE_PATH))
    try:
        clean_city = city.strip()
        if clean_city:
            phone_count = conn.execute(
                "SELECT COUNT(*) FROM companies WHERE phone IS NOT NULL AND phone != '' AND LOWER(city) = LOWER(?) AND COALESCE(tenant_id, 'default') = ?",
                (clean_city, uid),
            ).fetchone()[0]
            qualified_count = conn.execute(
                "SELECT COUNT(*) FROM companies WHERE LOWER(city) = LOWER(?) AND COALESCE(tenant_id, 'default') = ?",
                (clean_city, uid),
            ).fetchone()[0]
            discovery_count = qualified_count
        else:
            phone_count = conn.execute(
                "SELECT COUNT(*) FROM companies WHERE phone IS NOT NULL AND phone != '' AND COALESCE(tenant_id, 'default') = ?",
                (uid,),
            ).fetchone()[0]
            qualified_count = conn.execute(
                "SELECT COUNT(*) FROM companies WHERE COALESCE(tenant_id, 'default') = ?",
                (uid,),
            ).fetchone()[0]
            discovery_count = qualified_count

        return {
            "city": clean_city,
            "phone_leads": phone_count,
            "qualified_companies": qualified_count,
            "discovery_records": discovery_count,
        }
    finally:
        conn.close()


@app.get("/api/data/qualified")
@app.get("/api/data/qualified-companies")
def get_database_qualified(
    city: str = "",
    campaign_id: str = "",
    tenant_id: str = "",
    limit: int = Query(default=1000, ge=1, le=5000),
    current_user: dict[str, Any] = Depends(get_current_user),
):
    """Retrieve qualified leads strictly belonging to the authenticated user."""
    int_limit = getattr(limit, "default", limit)
    try:
        int_limit = int(int_limit)
    except (ValueError, TypeError):
        int_limit = 1000

    import sqlite3
    uid = str(current_user["user_id"])
    conn = sqlite3.connect(os.getenv("DATABASE_PATH", DATABASE_PATH))
    conn.row_factory = sqlite3.Row
    try:
        clean_city = city.strip() if isinstance(city, str) else ""
        clean_camp = campaign_id.strip() if isinstance(campaign_id, str) else ""

        if clean_camp:
            query = (
                "SELECT c.* FROM companies c "
                "INNER JOIN campaign_companies cc ON c.company_id = cc.company_id "
                "WHERE cc.campaign_id = ? AND COALESCE(c.tenant_id, 'default') = ?"
            )
            params: list[Any] = [clean_camp, uid]
            alias = "c."
        else:
            query = "SELECT * FROM companies WHERE COALESCE(tenant_id, 'default') = ?"
            params = [uid]
            alias = ""

        if clean_city:
            query += f" AND LOWER({alias}city) = LOWER(?)"
            params.append(clean_city)

        query += (
            f" ORDER BY COALESCE({alias}unified_priority_score, 0) DESC, "
            f"{alias}lead_quality_score DESC, ({alias}phone != '') DESC, {alias}updated_at DESC LIMIT ?"
        )
        params.append(int_limit)
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@app.get("/api/data/discovery")
@app.get("/api/data/discovery-candidates")
def get_database_discovery(
    city: str = "",
    limit: int = Query(default=1000, ge=1, le=5000),
    current_user: dict[str, Any] = Depends(get_current_user),
):
    """Retrieve discovery records scoped to the authenticated user."""
    int_limit = getattr(limit, "default", limit)
    try:
        int_limit = int(int_limit)
    except (ValueError, TypeError):
        int_limit = 1000

    uid = str(current_user["user_id"])
    rows = _fetch_user_companies_for_export(uid, city=city)[:int_limit]
    return [
        {
            "url": c.get("website", ""),
            "normalized_url": c.get("website", ""),
            "domain": (c.get("website") or "").replace("https://", "").replace("http://", "").replace("www.", "").split("/")[0],
            "discovery_query": c.get("city", ""),
            "query": c.get("city", ""),
            "method": "public_web",
            "title": c.get("company_name", ""),
            "crawl_status": "completed",
            "pipeline_status": c.get("verification_status", "verified"),
            "verified_city": c.get("city", ""),
            "location_type": c.get("location_type", "unverified"),
            "company_name": c.get("company_name", ""),
            "reason": c.get("score_reason", ""),
        }
        for c in rows
    ]


@app.get("/api/data/phone-leads")
def get_database_phone_leads(
    city: str = "",
    limit: int = Query(default=1000, ge=1, le=5000),
    current_user: dict[str, Any] = Depends(get_current_user),
):
    """Retrieve verified leads with phone numbers belonging to the authenticated user."""
    int_limit = getattr(limit, "default", limit)
    try:
        int_limit = int(int_limit)
    except (ValueError, TypeError):
        int_limit = 1000

    from app.services.persistence import get_companies_with_phone
    return get_companies_with_phone(city=city, tenant_id=str(current_user["user_id"]), limit=int_limit)


@app.get("/api/export/phone-leads")
def download_phone_leads_csv(city: str = "", current_user: dict[str, Any] = Depends(get_current_user)):
    """Download CSV file containing the authenticated user's phone-verified leads."""
    from app.services.exporter import export_csv
    uid = str(current_user["user_id"])
    try:
        consume_export_quota(uid, export_format="csv", db_path=os.getenv("DATABASE_PATH", DATABASE_PATH) or DATABASE_PATH)
    except QuotaError as exc:
        raise quota_error_to_http(exc) from exc
    leads = _fetch_user_companies_for_export(uid, city=city, phone_only=True)
    slug = f"{city.strip().lower().replace(' ', '_')}_" if city.strip() else ""
    out_path = export_csv(leads, f"exports/{uid}/{slug}leads_with_phone.csv")
    return FileResponse(
        out_path,
        media_type="text/csv",
        filename=f"{slug}leads_with_phone.csv",
    )


@app.get("/api/stats/phone")
def get_phone_coverage_stats(current_user: dict[str, Any] = Depends(get_current_user)):
    """Retrieve overall phone number coverage metrics for the authenticated user."""
    from app.services.persistence import get_phone_stats
    return get_phone_stats(tenant_id=str(current_user["user_id"]))


# =========================================================================
# CRM Integration REST Endpoints (Authenticated & Tenant-Isolated)
# =========================================================================

def _active_db_path() -> str:
    return os.getenv("DATABASE_PATH", DATABASE_PATH) or DATABASE_PATH


@app.post("/api/crm/destinations")
def create_destination(payload: CRMDestinationCreate, current_user: dict[str, Any] = Depends(get_current_user)):
    """Register a new customer CRM endpoint scoped to the authenticated user."""
    uid = str(current_user["user_id"])
    db_p = _active_db_path()
    try:
        check_feature_access(uid, "crm_sync_enabled", db_path=db_p)
    except QuotaError as exc:
        raise quota_error_to_http(exc) from exc
    if payload.destination_id:
        existing = get_crm_destination(payload.destination_id, db_path=db_p)
        if existing and (existing.get("tenant_id") or "default") != uid:
            raise HTTPException(status_code=404, detail="Destination not found.")
    dest = save_crm_destination(
        destination_id=payload.destination_id,
        customer_name=payload.customer_name,
        crm_type=payload.crm_type,
        target_url=payload.target_url,
        api_key=payload.api_key or "",
        city_filter=payload.city_filter or "*",
        headers=payload.headers or {},
        field_mapping=payload.field_mapping or {},
        auto_sync=payload.auto_sync,
        is_active=payload.is_active,
        tenant_id=uid,
        owner_user_id=uid,
        db_path=db_p,
    )
    return dest


@app.get("/api/crm/destinations")
def get_destinations(
    city: str = "",
    active_only: bool = False,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    """List CRM destinations belonging to the authenticated user."""
    return list_crm_destinations(city=city, active_only=active_only, tenant_id=str(current_user["user_id"]), db_path=_active_db_path())


@app.get("/api/crm/destinations/{destination_id}")
def get_destination_by_id(destination_id: str, current_user: dict[str, Any] = Depends(get_current_user)):
    """Retrieve details of a registered CRM destination owned by the authenticated user."""
    dest = get_crm_destination(destination_id, tenant_id=str(current_user["user_id"]), db_path=_active_db_path())
    if not dest:
        raise HTTPException(status_code=404, detail=f"Destination '{destination_id}' not found.")
    return dest


@app.put("/api/crm/destinations/{destination_id}")
def update_destination(
    destination_id: str,
    payload: CRMDestinationUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    """Update settings or credentials for a registered CRM destination owned by the user."""
    db_p = _active_db_path()
    dest = get_crm_destination(destination_id, tenant_id=str(current_user["user_id"]), db_path=db_p)
    if not dest:
        raise HTTPException(status_code=404, detail=f"Destination '{destination_id}' not found.")
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    updated = update_crm_destination(destination_id, updates, db_path=db_p)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Destination '{destination_id}' not found.")
    return updated


@app.delete("/api/crm/destinations/{destination_id}")
def delete_destination(destination_id: str, current_user: dict[str, Any] = Depends(get_current_user)):
    """Remove a customer CRM destination owned by the authenticated user."""
    db_p = _active_db_path()
    dest = get_crm_destination(destination_id, tenant_id=str(current_user["user_id"]), db_path=db_p)
    if not dest:
        raise HTTPException(status_code=404, detail=f"Destination '{destination_id}' not found.")
    deleted = delete_crm_destination(destination_id, db_path=db_p)
    return {"success": deleted, "destination_id": destination_id}


@app.post("/api/crm/export")
def export_leads_to_crm(request: CRMExportRequest, current_user: dict[str, Any] = Depends(get_current_user)):
    """Export user's own leads to a specified destination ID or dynamic endpoint."""
    uid = str(current_user["user_id"])
    db_p = _active_db_path()
    try:
        check_feature_access(uid, "crm_sync_enabled", db_path=db_p)
    except QuotaError as exc:
        raise quota_error_to_http(exc) from exc
    scoped_leads = request.leads if request.leads is not None else _fetch_user_companies_for_export(
        uid, city=request.city, phone_only=request.phone_only
    )[: max(1, int(request.limit or 100))]
    if request.destination_id:
        dest = get_crm_destination(request.destination_id, tenant_id=uid, db_path=db_p)
        if not dest:
            raise HTTPException(status_code=404, detail=f"Destination '{request.destination_id}' not found.")
        return export_leads_to_destination(
            destination_id=request.destination_id,
            city=request.city,
            leads=scoped_leads,
            limit=request.limit,
            phone_only=request.phone_only,
            category=request.category,
            trigger_type="api_export",
            db_path=db_p,
        )
    elif request.target_url:
        return export_leads_dynamic(
            city=request.city,
            target_url=request.target_url,
            crm_type=request.crm_type or "webhook",
            api_key=request.api_key or "",
            headers=request.headers,
            field_mapping=request.field_mapping,
            leads=scoped_leads,
            limit=request.limit,
            phone_only=request.phone_only,
            category=request.category,
            trigger_type="api_dynamic",
            db_path=db_p,
        )
    elif request.city:
        return export_city_leads_to_all_destinations(
            city=request.city,
            leads=scoped_leads,
            limit=request.limit,
            phone_only=request.phone_only,
            category=request.category,
            trigger_type="api_broadcast",
            tenant_id=uid,
            db_path=db_p,
        )
    else:
        raise HTTPException(
            status_code=400,
            detail="Either 'destination_id', 'target_url', or 'city' must be specified for CRM export.",
        )


@app.post("/api/crm/test")
def check_crm_connection(
    request: CRMTestConnectionRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    """Test endpoint connectivity and authentication credentials with a ping payload."""
    return test_crm_connection(
        target_url=request.target_url,
        crm_type=request.crm_type,
        api_key=request.api_key or "",
        headers=request.headers,
        timeout=request.timeout,
    )


@app.get("/api/crm/logs")
def get_crm_logs(
    destination_id: str = "",
    city: str = "",
    limit: int = Query(default=50, ge=1, le=500),
    current_user: dict[str, Any] = Depends(get_current_user),
):
    """Retrieve audit history and telemetry logs scoped to the authenticated user."""
    int_limit = getattr(limit, "default", limit)
    try:
        int_limit = int(int_limit)
    except (ValueError, TypeError):
        int_limit = 50
    return list_crm_export_logs(
        destination_id=destination_id or None,
        city=city or None,
        limit=int_limit,
        tenant_id=str(current_user["user_id"]),
        db_path=_active_db_path(),
    )


# =========================================================================
# Webhook Streaming & Batch Deduplication Pipeline
# =========================================================================

@app.post("/api/webhook/stream-batch", response_model=WebhookStreamBatchResponse)
def stream_batch_to_webhook(
    request: WebhookStreamBatchRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    """
    Deduplicate a stream of scraper items and dispatch immediate batches of size N
    to the target webhook URL with delivery validation.
    """
    summary = process_items_through_batch_pipeline(
        items=request.items,
        webhook_url=request.webhook_url,
        batch_size=request.batch_size,
        auto_flush=request.auto_flush,
    )
    delivery_results = summary.get("delivery_results", [])
    all_delivered = bool(delivery_results) and all(r.get("delivered", False) for r in delivery_results)
    return {
        "success": all_delivered if delivery_results else True,
        "target_webhook_url": summary.get("target_webhook_url", ""),
        "batch_size_N": summary.get("batch_size_N", request.batch_size),
        "total_received": summary.get("total_received", 0),
        "unique_accumulated": summary.get("unique_accumulated", 0),
        "duplicates_filtered": summary.get("duplicates_filtered", 0),
        "batches_dispatched": summary.get("batches_dispatched", 0),
        "pending_in_buffer": summary.get("pending_in_buffer", 0),
        "delivery_results": delivery_results,
    }


# =========================================================================
# Autonomous Multi-Locality Campaign & Worker Telemetry (Strategy A + B)
# =========================================================================

@app.post("/api/campaign/start")
def start_multi_locality_campaign(
    request: CampaignStartRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    """Launch an autonomous multi-locality deep campaign with atomic quota enforcement."""
    from app.services.persistence import reset_city_scrape_state
    uid = str(current_user["user_id"])
    db_file = os.getenv("DATABASE_PATH", DATABASE_PATH) or DATABASE_PATH
    cde_n = int(getattr(request, "run_cde_top_n", 0) or 0)
    try:
        reservation = reserve_job_quota(
            uid,
            job_type="campaign",
            requested_limit=int(request.target_limit),
            credits_to_reserve=int(request.target_limit) + (cde_n * 5),
            multi_locality=True,
            cde_top_n=cde_n,
            metadata={"city": request.city, "category": request.category, "target_limit": request.target_limit},
            db_path=db_file,
        )
    except QuotaError as exc:
        raise quota_error_to_http(exc) from exc

    def _on_camp_done(status: str = "completed", actual_results: int = 0, error_message: str = "") -> None:
        settle_job_quota(
            reservation,
            actual_results=actual_results,
            actual_credits=min(int(request.target_limit), actual_results) if status != "failed" else 0,
            status=status,
            error_message=error_message,
            db_path=db_file,
        )

    reset_city_scrape_state(request.city, clear_companies=False)
    started = AUTONOMOUS_ENGINE.start_campaign(
        city=request.city,
        category=request.category,
        target_limit=request.target_limit,
        phone_required=request.phone_required,
        state=request.state,
        country=request.country,
        run_cde_top_n=request.run_cde_top_n,
        run_cde_async=getattr(request, "run_cde_async", False),
        icp_id=getattr(request, "icp_id", ""),
        icp_profile=getattr(request, "icp_profile", None),
        tenant_id=uid,
        on_complete_callback=_on_camp_done,
    )
    if not started:
        settle_job_quota(reservation, actual_results=0, actual_credits=0, status="failed", error_message="Campaign already active", db_path=db_file)
        raise HTTPException(
            status_code=409,
            detail="A multi-locality campaign is already actively running. Check /api/campaign/status.",
        )
    return {
        "status": "started",
        "job_id": reservation["job_id"],
        "city": request.city,
        "category": request.category,
        "target_limit": request.target_limit,
        "message": f"Autonomous campaign started for {request.city}. Telemetry available at /api/campaign/status.",
    }


@app.get("/api/campaign/status")
def get_campaign_status(current_user: dict[str, Any] = Depends(get_current_user)):
    """Retrieve live progress telemetry for the authenticated user's multi-locality campaign."""
    return AUTONOMOUS_ENGINE.get_campaign_status(tenant_id=str(current_user["user_id"]))


@app.post("/api/campaign/stop")
def stop_active_campaign(current_user: dict[str, Any] = Depends(get_current_user)):
    """Stop the running multi-locality campaign owned by the authenticated user."""
    stopped = AUTONOMOUS_ENGINE.stop_campaign(tenant_id=str(current_user["user_id"]))
    return {"success": stopped, "status": "stopping" if stopped else "not_running"}


@app.get("/api/worker/status", dependencies=[Depends(require_admin_or_api_key)])
def get_worker_status():
    """Retrieve status of the continuous autonomous scraping worker (admin only)."""
    return AUTONOMOUS_ENGINE.get_status()


@app.post("/api/worker/start", dependencies=[Depends(require_admin_or_api_key)])
def start_worker(interval_seconds: int = 45, default_limit: int = 25):
    """Start continuous autonomous scraping daemon (admin only)."""
    started = AUTONOMOUS_ENGINE.start(interval_seconds=interval_seconds, default_limit=default_limit)
    return {"started": started, "status": AUTONOMOUS_ENGINE.get_status()}


@app.post("/api/worker/stop", dependencies=[Depends(require_admin_or_api_key)])
def stop_worker():
    """Stop continuous autonomous scraping daemon (admin only)."""
    stopped = AUTONOMOUS_ENGINE.stop()
    return {"stopped": stopped, "status": AUTONOMOUS_ENGINE.get_status()}


# =========================================================================
# Runtime Environment & .env Configuration (UI-Configurable, Secret-Safe)
# =========================================================================


class EnvConfigUpdateRequest(BaseModel):
    updates: dict[str, Any] = Field(default_factory=dict)
    clear_keys: list[str] = Field(default_factory=list)


class GeminiTestRequest(BaseModel):
    api_key: Optional[str] = None
    model: Optional[str] = None


def _require_settings_access(request: Request) -> None:
    """Restrict global .env configuration APIs to authenticated admins or X-Outreach-API-Key."""
    require_admin_or_api_key(request)


@app.get("/api/settings/env", dependencies=[Depends(_require_settings_access)], tags=["Configuration"])
def read_env_settings():
    """Return masked status and non-secret configuration values from .env and runtime."""
    return get_env_config_status()


@app.put("/api/settings/env", dependencies=[Depends(_require_settings_access)], tags=["Configuration"])
def save_env_settings(payload: EnvConfigUpdateRequest):
    """Validate and save allowlisted configuration changes to .env and hot-reload services."""
    try:
        return update_env_config(
            payload.updates,
            clear_keys=payload.clear_keys,
            cde_engine=get_cde_engine(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/settings/reload", dependencies=[Depends(_require_settings_access)], tags=["Configuration"])
def reload_env_settings():
    """Reload .env from disk into active modules and return refreshed configuration status."""
    info = reload_runtime_environment(cde_engine=get_cde_engine())
    status = get_env_config_status()
    status["warnings"] = info.get("warnings", [])
    return status


@app.post("/api/settings/test-gemini", dependencies=[Depends(_require_settings_access)], tags=["Configuration"])
def test_gemini_api_key(payload: Optional[GeminiTestRequest] = None):
    """Verify configured or candidate Gemini API key without logging or echoing credentials."""
    return test_gemini_connection(
        api_key=payload.api_key if payload else None,
        model=payload.model if payload else None,
    )


# =========================================================================
# Authentication & User Account Management
# =========================================================================

app.include_router(
    build_auth_router(),
    prefix="/api/auth",
    tags=["Authentication"],
)

# =========================================================================
# SaaS Pricing, Subscriptions, Usage Tracking & Credit Management
# =========================================================================

app.include_router(
    build_saas_router(),
    prefix="/api",
    tags=["SaaS Subscriptions & Usage"],
)

from app.product_api import router as product_enhancements_router
app.include_router(product_enhancements_router)

# =========================================================================
# AI-Powered Personalized Email Outreach Integration
# =========================================================================

app.include_router(
    build_email_router(get_email_service(), require_user_auth=True),
    prefix="/api/email",
    tags=["Email Outreach"],
)

# =========================================================================
# Customer Discovery Engine (CDE) Integration
# =========================================================================

app.include_router(
    build_cde_router(get_cde_engine(), require_auth=True),
    prefix="/api/cde",
    tags=["Customer Discovery Engine"],
)

if (CDE_FRONTEND_DIST / "assets").is_dir():
    app.mount(
        "/cde/assets",
        NoCacheStaticFiles(directory=CDE_FRONTEND_DIST / "assets"),
        name="cde-frontend-assets",
    )


@app.get("/cde", include_in_schema=False)
@app.get("/cde/", include_in_schema=False)
def cde_workbench_index(request: Request):
    """Serve the built React Customer Discovery Engine UI (protected by user session)."""
    if get_optional_user(request) is None:
        return RedirectResponse(url="/login?next=/cde", status_code=302)
    index_file = CDE_FRONTEND_DIST / "index.html"
    if not index_file.is_file():
        raise HTTPException(
            status_code=503,
            detail="CDE Workbench frontend is not built yet. Run 'cd frontend && npm run build'.",
        )
    return FileResponse(
        index_file,
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/cde/{full_path:path}", include_in_schema=False)
def cde_workbench_spa(full_path: str, request: Request):
    """Serve static assets or SPA fallback under /cde (protected by user session)."""
    if not CDE_FRONTEND_DIST.is_dir():
        if get_optional_user(request) is None:
            return RedirectResponse(url="/login?next=/cde", status_code=302)
        raise HTTPException(
            status_code=503,
            detail="CDE Workbench frontend is not built yet. Run 'cd frontend && npm run build'.",
        )
    candidate = (CDE_FRONTEND_DIST / full_path).resolve()
    if full_path and candidate.is_file() and CDE_FRONTEND_DIST.resolve() in candidate.parents:
        return FileResponse(candidate)
    if get_optional_user(request) is None:
        return RedirectResponse(url="/login?next=/cde", status_code=302)
    index_file = CDE_FRONTEND_DIST / "index.html"
    if not index_file.is_file():
        raise HTTPException(status_code=404, detail="CDE Workbench index.html not found.")
    return FileResponse(index_file)






