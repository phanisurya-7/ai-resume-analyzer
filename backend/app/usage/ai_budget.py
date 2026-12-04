"""Global daily AI request budget reservation and token usage accounting helpers."""

from dataclasses import dataclass
from datetime import date
import logging
from typing import Literal

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.ai import AIGenerationRequest, AIGenerationResult, AIProvider, AIProviderError
from app.core.config import Settings, settings
from app.db.base import utc_now
import app.db.session as db_session
from app.usage.repository import (
    UsagePersistenceError,
    record_ai_token_usage,
    reserve_daily_ai_request,
)

logger = logging.getLogger(__name__)

# Distinguishes an omitted DB argument (use SessionLocal if configured) from explicit None.
UNSET_DB = object()

BudgetExecutionStatus = Literal[
    "ok",
    "budget_exhausted",
    "db_unavailable",
    "provider_error",
]


@dataclass(frozen=True)
class BudgetedAIExecutionResult:
    """Outcome of a single budget-guarded AI provider call."""

    status: BudgetExecutionStatus
    result: AIGenerationResult | None = None
    error: AIProviderError | None = None
    usage_date: date | None = None


@dataclass
class TailoringExecutionState:
    """Tracks whether any AI call failed, was rejected, or hit budget limits."""

    budget_exhausted: bool = False
    db_unavailable: bool = False
    provider_error: bool = False
    invalid_ai_output: bool = False
    input_too_large: bool = False

    @property
    def is_cacheable(self) -> bool:
        """Return True only when no AI failure, degradation, or rejection occurred."""
        return not (
            self.budget_exhausted
            or self.db_unavailable
            or self.provider_error
            or self.invalid_ai_output
            or self.input_too_large
        )


def _rollback_quietly(db: Session) -> None:
    try:
        db.rollback()
    except SQLAlchemyError:
        pass


def _reserve_slot(
    db: Session | object | None,
    *,
    daily_limit: int,
    usage_date: date,
) -> tuple[bool, bool]:
    """Reserve one global AI slot. Returns (reserved, db_available)."""
    if db is None:
        return False, False

    if db is UNSET_DB:
        factory = db_session.SessionLocal
        if factory is None:
            return False, False
        with factory() as session:
            reservation = reserve_daily_ai_request(
                session,
                daily_limit=daily_limit,
                usage_date=usage_date,
                requests_to_reserve=1,
            )
            return reservation.reserved, True

    assert isinstance(db, Session)
    reservation = reserve_daily_ai_request(
        db,
        daily_limit=daily_limit,
        usage_date=usage_date,
        requests_to_reserve=1,
    )
    return reservation.reserved, True


def _record_tokens_safely(
    db: Session | object | None,
    *,
    usage_date: date,
    input_tokens: int | None,
    output_tokens: int | None,
) -> None:
    """Record valid token counts in a short transaction without discarding AI output on failure."""
    try:
        if db is None:
            return
        if db is UNSET_DB:
            factory = db_session.SessionLocal
            if factory is None:
                return
            with factory() as session:
                record_ai_token_usage(
                    session,
                    usage_date=usage_date,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                )
            return

        assert isinstance(db, Session)
        record_ai_token_usage(
            db,
            usage_date=usage_date,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
    except UsagePersistenceError:
        logger.warning("Failed to record AI token usage; preserving generated output.")
        if isinstance(db, Session):
            _rollback_quietly(db)
    except SQLAlchemyError:
        logger.warning("Database error while recording AI token usage; preserving generated output.")
        if isinstance(db, Session):
            _rollback_quietly(db)


def execute_budgeted_ai_generation(
    *,
    provider: AIProvider,
    request: AIGenerationRequest,
    db: Session | object | None = UNSET_DB,
    app_settings: Settings | None = None,
) -> BudgetedAIExecutionResult:
    """Reserve one daily request atomically before calling Gemini, then record usage safely."""
    active_settings = app_settings or settings
    usage_date = utc_now().date()

    try:
        reserved, db_available = _reserve_slot(
            db,
            daily_limit=active_settings.AI_DAILY_MAX_REQUESTS,
            usage_date=usage_date,
        )
    except UsagePersistenceError:
        logger.warning("AI daily budget check failed due to database error; skipping Gemini call.")
        if isinstance(db, Session):
            _rollback_quietly(db)
        return BudgetedAIExecutionResult(status="db_unavailable")
    except SQLAlchemyError:
        logger.warning("Unexpected database error during AI budget reservation; skipping Gemini call.")
        if isinstance(db, Session):
            _rollback_quietly(db)
        return BudgetedAIExecutionResult(status="db_unavailable")

    if not db_available:
        logger.warning("AI daily budget database is unavailable; skipping Gemini call.")
        return BudgetedAIExecutionResult(status="db_unavailable")

    if not reserved:
        logger.warning("Global daily AI request budget exhausted; falling back cleanly.")
        return BudgetedAIExecutionResult(
            status="budget_exhausted",
            usage_date=usage_date,
        )

    try:
        result = provider.generate_text(request)
    except AIProviderError as exc:
        return BudgetedAIExecutionResult(
            status="provider_error",
            error=exc,
            usage_date=usage_date,
        )

    _record_tokens_safely(
        db,
        usage_date=usage_date,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
    )
    return BudgetedAIExecutionResult(
        status="ok",
        result=result,
        usage_date=usage_date,
    )
