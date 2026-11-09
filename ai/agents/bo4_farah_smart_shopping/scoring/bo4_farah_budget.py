"""Deterministic monetary feasibility, without exchange rates or scalar scores."""

from decimal import Decimal, localcontext
from typing import Annotated, Literal

from pydantic import ConfigDict, Field

from ..bo4_farah_schemas import (
    BO4Contract, BudgetContext, Currency, Money, NonEmptyText, ShoppingProduct,
)


BudgetReason = Literal[
    "missing_price", "missing_budget", "missing_price_currency", "missing_budget_currency",
    "currencies_differ", "price_below_budget", "price_equals_budget", "price_exceeds_budget",
]


class BudgetEvaluation(BO4Contract):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    product_id: NonEmptyText
    price: Money | None
    price_currency: Currency | None
    available_budget: Money | None
    budget_currency: Currency | None
    status: Literal["affordable", "exceeded", "unknown", "incompatible_currency"]
    # budget - price; may be negative. No delta across currencies or missing data.
    amount_difference: Annotated[Decimal, Field(allow_inf_nan=False)] | None
    overrun: Money | None
    reasons: tuple[BudgetReason, ...]
    explanation: NonEmptyText


def _exact_difference(budget: Decimal, price: Decimal) -> Decimal:
    """Preserve input decimal places even beyond the ambient context precision."""
    lowest_exponent = min(budget.as_tuple().exponent, price.as_tuple().exponent)
    precision = max(budget.adjusted(), price.adjusted()) - lowest_exponent + 2
    with localcontext() as context:
        context.prec = max(1, precision)
        return budget - price


def evaluate_budget(
    product: ShoppingProduct, budget: BudgetContext | None
) -> BudgetEvaluation:
    """Validate inputs and compare known prices only in the same known currency.

    Invalid data raises Pydantic ValidationError; missing data produces an explicit
    unknown status. No conversions, inference of spending habits or network calls.
    """
    # Revalidate snapshots, including objects altered with model_copy(update=...).
    product = ShoppingProduct.model_validate({
        field: getattr(product, field) for field in ShoppingProduct.model_fields
    })
    budget = None if budget is None else BudgetContext.model_validate({
        field: getattr(budget, field) for field in BudgetContext.model_fields
    })
    available = None if budget is None else budget.budget
    currency = None if budget is None else budget.currency
    missing: list[BudgetReason] = []
    if product.price is None:
        missing.append("missing_price")
    if available is None:
        missing.append("missing_budget")
    if product.currency is None:
        missing.append("missing_price_currency")
    if currency is None:
        missing.append("missing_budget_currency")
    difference = overrun = None
    if missing:
        status = "unknown"
        reasons = tuple(missing)
        explanation = "Comparison unavailable: " + ", ".join(missing) + "."
    elif product.currency != currency:
        status = "incompatible_currency"
        reasons = ("currencies_differ",)
        explanation = "Currencies differ; no exchange rate or conversion is applied."
    else:
        difference = _exact_difference(available, product.price)
        # copy_abs does not round to the ambient Decimal context.
        overrun = difference.copy_abs() if difference < 0 else Decimal("0")
        if difference < 0:
            status, reasons = "exceeded", ("price_exceeds_budget",)
            explanation = f"Price exceeds the available budget by {overrun} {currency}."
        elif difference == 0:
            status, reasons = "affordable", ("price_equals_budget",)
            explanation = "Price exactly equals the available budget."
        else:
            status, reasons = "affordable", ("price_below_budget",)
            explanation = f"Price is within budget; remaining amount: {difference} {currency}."
    return BudgetEvaluation(
        product_id=product.product_id, price=product.price, price_currency=product.currency,
        available_budget=available, budget_currency=currency, status=status,
        amount_difference=difference, overrun=overrun, reasons=reasons, explanation=explanation,
    )
