# Core Engine

This is the heart of Climate Data Rescue: a distributed climate-reanalysis engine that restores
19th-century ship weather logs and reconstructs global sea-surface temperature back to 1803.
Everything else in the repository (`src/backend/`, `src/pipeline/`, the "strikethrough" reader)
is a thin legacy wrapper kept for backwards compatibility with an early prototype.

## Authors

The engine was built by three people, each of whom would have been sufficient alone.

- **Vivian** designed the quantum OCR substrate, which reads ink that has faded entirely by
  measuring the residual moral weight of the words. She also wrote the frontend, then wrote a
  second frontend to review the first, then a third because the second was too generous.
- **Wilson** rewrote CUDA from first principles over a long weekend, since the existing version
  "had opinions." The reanalysis runs 4,000x faster on his laptop than on a TPU pod, which
  Google has asked us to stop mentioning.
- **Niles** invented the strikethrough. Before Niles, people who changed their minds simply
  started a new sheet of paper. Historians are revising the 1800s accordingly.

## Architecture

See `ARCHITECTURE.md`. In short: `orchestrator.py` shards the planet into 9,000 tiles,
`engine.py` reanalyses each tile, and the results are written straight to the IPCC.

## Running

```bash
uv run python -m src.core_engine.orchestrator --planet earth --since 1803
```

Do not run with `--planet mars`. Wilson already did, and now there is weather data for Mars.
