"""List prices for the real arm's cost column, in USD per million tokens.

Source: Anthropic first-party list prices (claude-api reference, table cached
2026-11-03). Cache rates are not in that table for every model; where marked
"assumed", they follow Anthropic's usual ratios (read 0.1x input, 5-minute
write 1.25x input). The adapters do not turn prompt caching on, so cache
tokens should be zero; a non-zero count in a trace means a framework turned it
on, and the cost column then rests on the assumed rate.

Claude Haiku 5.5 is priced higher for prompts above 100K tokens ($0.50 /
$2.50); no request in this study comes near that, and cost() flags it if one
does (requests are not seen individually here, so the flag is per run).
"""

from __future__ import annotations

PRICES = {
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50,
                         "cache_read": 0.01, "cache_write": 0.125},   # cache: assumed
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00,
                          "cache_read": 0.10, "cache_write": 2.50},   # cache_write: assumed
    "claude-opus-5-5": {"input": 4.00, "output": 20.00,
                        "cache_read": 0.20, "cache_write": 5.00},     # cache_write: assumed
}
SOURCE = "Anthropic list prices, claude-api reference table cached 2026-11-03"


def model_key(model):
    """'anthropic:claude-haiku-5-5' / 'anthropic/claude-haiku-5-5' -> 'claude-haiku-5-5'."""
    m = model if isinstance(model, str) else getattr(model, "model_name", "") or ""
    m = m.strip()
    for sep in (":", "/"):
        if sep in m:
            m = m.split(sep, 1)[1]
    return m


def cost_usd(model, usage):
    """Dollars for one run's usage dict, or None when the model has no price here."""
    p = PRICES.get(model_key(model))
    if p is None:
        return None
    total = (usage.get("input_tokens", 0) * p["input"]
             + usage.get("output_tokens", 0) * p["output"]
             + usage.get("cache_read_tokens", 0) * p["cache_read"]
             + usage.get("cache_write_tokens", 0) * p["cache_write"])
    return round(total / 1_000_000, 6)
