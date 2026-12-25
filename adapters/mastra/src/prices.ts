/**
 * List prices for the real arm's cost column, USD per million tokens.
 * Port of adapters/common/prices.py, which is the spec (source and the
 * "assumed" cache rates are explained there).
 */

const PRICES: Record<string, { input: number; output: number; cache_read: number; cache_write: number }> = {
  "claude-haiku-5-5": { input: 0.1, output: 0.5, cache_read: 0.01, cache_write: 0.125 },
  "claude-sonnet-5-5": { input: 2.0, output: 10.0, cache_read: 0.1, cache_write: 2.5 },
  "claude-opus-5-5": { input: 4.0, output: 20.0, cache_read: 0.2, cache_write: 5.0 },
};

/** 'anthropic:claude-haiku-5-5' / 'anthropic/claude-haiku-5-5' -> 'claude-haiku-5-5'. */
export function modelKey(model: string): string {
  let m = model.trim();
  for (const sep of [":", "/"]) {
    const i = m.indexOf(sep);
    if (i >= 0) m = m.slice(i + 1);
  }
  return m;
}

export interface Usage {
  requests: number;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
  cache_write_tokens: number;
}

/** Dollars for one run's usage, or null when the model has no price here. */
export function costUsd(model: string, u: Usage): number | null {
  const p = PRICES[modelKey(model)];
  if (!p) return null;
  const total =
    u.input_tokens * p.input +
    u.output_tokens * p.output +
    u.cache_read_tokens * p.cache_read +
    u.cache_write_tokens * p.cache_write;
  return Math.round((total / 1_000_000) * 1e6) / 1e6;
}
