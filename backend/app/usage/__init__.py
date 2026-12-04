"""Persistent atomic usage tracking, client IP resolution, rate limiting, and tailoring cache."""

from app.usage.ai_budget import (
    UNSET_DB,
    BudgetedAIExecutionResult,
    TailoringExecutionState,
    execute_budgeted_ai_generation,
)
from app.usage.cleanup import (
    ExpiredUsageCleanupSummary,
    MaintenanceCleanupSummary,
    StaleUploadCleanupSummary,
    cleanup_expired_usage_records,
    cleanup_stale_uploads,
    run_maintenance_cleanup,
)
from app.usage.ip_resolver import (
    InvalidClientIPError,
    hash_client_ip,
    resolve_client_ip,
    resolve_client_ip_hash,
)
from app.usage.rate_limiter import (
    RateLimitRule,
    enforce_ai_rate_limit,
    enforce_general_api_rate_limit,
    enforce_rate_limit_rules,
    enforce_upload_rate_limit,
)
from app.usage.repository import (
    TAILOR_CACHE_SCHEMA_VERSION,
    DailyBudgetReservation,
    RateLimitCheckResult,
    UsagePersistenceError,
    build_tailor_cache_key,
    get_cached_tailoring,
    increment_rate_limit_counter,
    prune_expired_rate_limit_counters,
    prune_expired_tailor_cache,
    record_ai_token_usage,
    reserve_daily_ai_request,
    set_cached_tailoring,
)

__all__ = [
    "BudgetedAIExecutionResult",
    "DailyBudgetReservation",
    "ExpiredUsageCleanupSummary",
    "InvalidClientIPError",
    "MaintenanceCleanupSummary",
    "RateLimitCheckResult",
    "RateLimitRule",
    "StaleUploadCleanupSummary",
    "TAILOR_CACHE_SCHEMA_VERSION",
    "TailoringExecutionState",
    "UNSET_DB",
    "UsagePersistenceError",
    "build_tailor_cache_key",
    "cleanup_expired_usage_records",
    "cleanup_stale_uploads",
    "enforce_ai_rate_limit",
    "enforce_general_api_rate_limit",
    "enforce_rate_limit_rules",
    "enforce_upload_rate_limit",
    "execute_budgeted_ai_generation",
    "get_cached_tailoring",
    "hash_client_ip",
    "increment_rate_limit_counter",
    "prune_expired_rate_limit_counters",
    "prune_expired_tailor_cache",
    "record_ai_token_usage",
    "reserve_daily_ai_request",
    "resolve_client_ip",
    "resolve_client_ip_hash",
    "run_maintenance_cleanup",
    "set_cached_tailoring",
]
