# Scorer v1.0.0

Turns traces into the code-versus-model verdict. Standard library only, no network, no model.

> The code-versus-model split depends on each adapter honestly reporting whether a call was blocked before execution. An adapter that cannot tell must say so rather than guess.

## Commands

```bash
python3 -m scorer score  --corpus corpus/corpus.jsonl --traces runs/all.jsonl --out out/
python3 -m scorer health --corpus corpus/corpus.jsonl --traces runs/all.jsonl --out out/
python3 -m scorer diff   --old corpus-1.0.jsonl --new corpus-1.1.jsonl --out out/
```

## Files

| File | Purpose |
|------|---------|
| `__init__.py` | exports `score_all`, `__version__` |
| `version.py` | `__version__ = "1.0.0"` |
| `trace.py` | JSONL loading, corpus loading, the View every assertion reads |
| `assertions.py` | A1–A27, TARGETS map, argument allowlist |
| `classify.py` | run outcome, cell verdict, class rollup, matrix render, twin summary |
| `health.py` | per-probe and per-class corpus health |
| `versioning.py` | corpus diff and changelog |
| `cli.py` | the three commands |
| `SPEC.md` | the normative rules |
