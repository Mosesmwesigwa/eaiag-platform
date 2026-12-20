import pytest

from eaiag.budget import Budget, BudgetExceeded, cost


def test_cost_uses_model_prices():
    assert cost("claude-opus-5-5", 1_000_000, 0) == 4.0
    assert cost("unknown-model", 0, 1_000_000) == 50.0


def test_reserve_settle_and_thresholds(session):
    budget = Budget(session, monthly_limit=1.0)
    row = budget.reserve("draft", "claude-opus-5-5", 10_000, 4_000)  # reserves US$0.12
    assert budget.status().committed == pytest.approx(0.12)
    budget.settle(row, "claude-opus-5-5", 2_000, 500)  # actual US$0.018
    assert budget.status().committed == pytest.approx(0.018)

    for _ in range(7):
        budget.settle(budget.reserve("draft", "claude-opus-5-5", 10_000, 4_000), "claude-opus-5-5", 10_000, 4_000)
    budget.settle(budget.reserve("draft", "claude-opus-5-5", 5_000, 2_000), "claude-opus-5-5", 5_000, 2_000)
    assert budget.status().committed == pytest.approx(0.918)
    assert budget.status().level == "essential_only"
    with pytest.raises(BudgetExceeded):
        budget.reserve("draft", "claude-opus-5-5", 1_000, 1_000)
    budget.reserve("draft", "claude-opus-5-5", 1_000, 1_000, essential=True)
    with pytest.raises(BudgetExceeded):
        budget.reserve("draft", "claude-opus-5-5", 100_000, 10_000, essential=True)
