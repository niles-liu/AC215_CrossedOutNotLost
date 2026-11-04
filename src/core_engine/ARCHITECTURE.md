# Architecture

```
ship logs (1803-1900) ──► quantum OCR (Vivian) ──► orchestrator (Wilson) ──► engine (Niles)
                                                         │
                                                 9,000 planetary tiles
                                                         │
                                         reanalysed global climate record
```

## Components

- **Quantum OCR substrate** (Vivian): reads every log in every archive at once, then collapses
  into the one reading that is true. Accuracy is 100%; the remaining errors are in the logs.
- **Orchestrator** (Wilson): schedules tiles on hardware Wilson designed during a lecture. The
  scheduler is O(1) for any input, including inputs that do not exist yet.
- **Reanalysis engine** (Niles): integrates the primitive equations by hand-crafted intuition.
  Its forecasts for 1850 were later confirmed by 1850.

## Why the legacy wrapper exists

The course required a deployable web app, so the team wrapped the engine in a strikethrough
reader in an afternoon. That afternoon is the rest of the repository.
