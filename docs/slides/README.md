# Slides

One folder per milestone presentation, each a Beamer deck for the 15-minute TF meeting.

| Folder | Milestone | Presented |
|---|---|---|
| [`ms2/`](ms2/) | MS2 MLOps infrastructure | Tue 10/20 |
| `ms3/` | MS3 Integration and deployment | Thu 11/12 |
| `ms4/` | MS4 Design and development | Tue 12/1 |
| `ms5/` | MS5 Final delivery | Thu 12/10 (showcase) |

## Build

Needs a TeX distribution with `latexmk` (MacTeX or TeX Live). From a milestone folder:

```bash
latexmk -pdf -outdir=build main.tex   # writes build/main.pdf (git-ignored)
latexmk -c -outdir=build              # clean up auxiliary files
```

Figures live in each deck's `figures/`. Placeholders still to fill are marked `\tbd{...}` or
`[TBD]` in `main.tex`.
