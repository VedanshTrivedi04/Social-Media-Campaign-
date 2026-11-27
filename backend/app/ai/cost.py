"""Token cost calculation.

The pricing table is configuration (`LLM_PRICING`, USD per million tokens) because model
names must not be hard-coded. Keys match exactly or by longest prefix, so a dated snapshot
returned by a provider still resolves.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

import structlog

log = structlog.get_logger(__name__)
_MILLION = Decimal(1_000_000)


class PricingTable:
    def __init__(self, table: Mapping[str, Mapping[str, float]]) -> None:
        self._table = {k: dict(v) for k, v in table.items()}
        self._warned: set[str] = set()

    def price_for(self, model: str) -> tuple[Decimal, Decimal] | None:
        entry = self._table.get(model)
        if entry is None:
            prefixes = [k for k in self._table if model.startswith(k)]
            entry = self._table[max(prefixes, key=len)] if prefixes else None
        if entry is None:
            return None
        return Decimal(str(entry.get("input", 0))), Decimal(str(entry.get("output", 0)))

    def cost_usd(self, model: str, input_tokens: int, output_tokens: int) -> Decimal:
        price = self.price_for(model)
        if price is None:
            if model not in self._warned:
                self._warned.add(model)
                log.warning("llm_price_missing", model=model)
            return Decimal("0")
        cost = (price[0] * input_tokens + price[1] * output_tokens) / _MILLION
        return cost.quantize(Decimal("0.000001"))
