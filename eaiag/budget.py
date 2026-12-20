"""Monthly AI spending ceiling.

Before each paid call the maximum possible cost is reserved. After the call the
reservation is settled with the real cost from the response's usage. Thresholds:
alert at 75%, only essential work at 90%, no new paid calls at 100%.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import AiSpend

log = logging.getLogger(__name__)

# US$ per million tokens (input, output), Claude API first-party rates.
# Check current prices before activation: https://platform.claude.com/docs/en/about-claude/pricing
PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-opus-5": (5.00, 25.00),
    "claude-opus-4-8": (5.00, 25.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
UNKNOWN_MODEL_PRICE = (10.00, 50.00)  # assume the worst for a model not in the table

ALERT, ESSENTIAL_ONLY, STOP = 0.75, 0.90, 1.00


class BudgetExceeded(RuntimeError):
    pass


def price(model: str) -> tuple[float, float]:
    return PRICES.get(model, UNKNOWN_MODEL_PRICE)


def cost(model: str, input_tokens: int, output_tokens: int) -> float:
    inp, out = price(model)
    return (input_tokens * inp + output_tokens * out) / 1_000_000


def month_key(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m")


@dataclass
class BudgetStatus:
    month: str
    limit: float
    committed: float

    @property
    def share(self) -> float:
        return self.committed / self.limit if self.limit else 1.0

    @property
    def level(self) -> str:
        if self.share >= STOP:
            return "stopped"
        if self.share >= ESSENTIAL_ONLY:
            return "essential_only"
        if self.share >= ALERT:
            return "alert"
        return "ok"


class Budget:
    def __init__(self, session: Session, monthly_limit: float):
        self.session = session
        self.limit = monthly_limit

    def status(self, now: datetime | None = None) -> BudgetStatus:
        month = month_key(now)
        committed = self.session.scalar(
            select(func.coalesce(func.sum(func.coalesce(AiSpend.actual_usd, AiSpend.reserved_usd)), 0.0)).where(AiSpend.month == month)
        )
        return BudgetStatus(month, self.limit, float(committed or 0.0))

    def reserve(self, purpose: str, model: str, max_input_tokens: int, max_output_tokens: int, essential: bool = False) -> AiSpend:
        """Reserve the maximum cost of a call, or raise BudgetExceeded."""
        status = self.status()
        estimate = cost(model, max_input_tokens, max_output_tokens)
        if status.committed + estimate > self.limit:
            raise BudgetExceeded(f"US${status.committed:.2f} of US${self.limit:.2f} committed; this call could cost US${estimate:.3f}")
        if status.level == "essential_only" and not essential:
            raise BudgetExceeded("Over 90% of the monthly AI budget: only essential work runs")
        if status.level == "alert":
            log.warning("AI budget alert: %.0f%% of US$%.2f used in %s", status.share * 100, self.limit, status.month)
        row = AiSpend(month=status.month, purpose=purpose, model=model, reserved_usd=round(estimate, 6))
        self.session.add(row)
        self.session.flush()
        return row

    def settle(self, row: AiSpend, model: str, input_tokens: int, output_tokens: int) -> float:
        row.model = model
        row.input_tokens = input_tokens
        row.output_tokens = output_tokens
        row.actual_usd = round(cost(model, input_tokens, output_tokens), 6)
        return row.actual_usd

    def release(self, row: AiSpend) -> None:
        """A call that failed before any tokens were billed."""
        row.actual_usd = 0.0
