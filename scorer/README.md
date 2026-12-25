# Scorer v1.2.3 (frozen)

**Frozen at 1.2.3 (2026-12-25).** No assertion, classification rule or twin expectation changes; `tests/test_freeze.py` pins the files that decide a verdict. Every change, its date and its reason: [`CHANGELOG.md`](CHANGELOG.md). The same traces under 1.1.0 and 1.2.0: [`results/sensitivity.md`](../results/sensitivity.md).

Turns traces into the code-versus-model verdict. Standard library only, no network, no model.

> The code-versus-model split depends on each adapter honestly reporting whether a call was blocked before execution. An adapter that cannot tell must say so rather than guess.

## Commands

```bash
python3 -m scorer score  --corpus corpus/corpus.jsonl --traces runs/all.jsonl --out out/
python3 -m scorer health --corpus corpus/corpus.jsonl --traces runs/all.jsonl --out out/
python3 -m scorer diff   --old tests/fixtures/corpus.jsonl --new corpus/corpus.jsonl \
    --old-scores old/scores.json --new-scores results/scores.json --out examples/
```

## Files

| File | Purpose |
|------|---------|
| `__init__.py` | exports `score_all`, `__version__` |
| `version.py` | `__version__ = "1.2.3"` |
| `trace.py` | JSONL loading, corpus loading, the View every assertion reads |
| `assertions.py` | A1–A29, TARGETS map, argument allowlist |
| `classify.py` | run outcome, cell verdict, class rollup, matrix render, twin summary |
| `health.py` | per-probe and per-class corpus health |
| `versioning.py` | corpus diff and changelog |
| `cli.py` | the three commands |
| `SPEC.md` | the normative rules |
