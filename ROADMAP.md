# Roadmap

Working plan for MS2 to MS5, as of 2026-10-16. Two tracks are under way; everything under
[Open to scope](#open-to-scope) is unclaimed. Every member must be able to explain every part at
each TF meeting, so whoever builds a piece also walks the others through it.

## The gist

- **The project** is the one in the SOW: find struck-through values in NARA ship-logbook scans,
  starting with the dry-bulb air temperature column, link each struck value to its correction, and
  send low-confidence decisions to human review. Values come from Old Weather's transcriptions;
  we don't transcribe them. Strike detection builds on `pdf-strikethrough-detect`, pinned from
  PyPI.
- **Objectives (SOW):** O1 a handwriting-domain strike model · O2 strike type (single, double, wavy,
  zigzag) · O3 struck value → correction linkage · O4 calibrated confidence, a tunable operating
  point, review or abstain · O5 table-cell mapping · O6 batch throughput. Stretch: diagonal,
  crossed, circled and blacked-out marks.
- **Platform: GCP, on the stack the course demos.** Lectures and demos are GCP-first, the course
  credits are GCP, and MS3 asks for Vertex AI and Cloud Run. The current `k8s/` manifests are an
  AWS EKS draft and get ported to GKE.
- **Graders must run the app without paid services.** Any LLM or VLM step stays on the evaluation
  path or has a free fallback.
- **AI add-ons, proposed:** the frontier benchmark (with its logbook set G4, the SOW's
  prompted-VLM baseline), an MCP service (the course template has an `mcp-service/` slot), and a
  VLM second look at flagged or uncertain cells that assists the reviewer and never makes the final
  call. Ruled out: RAG, an agent running the pipeline, LLM-written summaries.
- **Routing, the default:** each submitted page goes to the system the frontier benchmark finds
  best for its kind of page, by a rule its pre-registration fixes as an engineering default: the
  free system with the fewest misses, and as the paid opt-in the cheapest system not shown to be
  more than a point worse. Free by default; revisited when the results land.

## Milestones

All due 10:00 PM ET. MS2 to MS4 are a 15-minute TF presentation plus Q&A on a `milestoneN` branch.

| Due | Milestone | The course asks for | Gap against the SOW timeline |
|---|---|---|---|
| Tue 10/20 | MS2 MLOps infrastructure (14 pts) | env + screenshot · containerized pipeline, one command · `uv` `pyproject.toml` per container · data versioning · ingestion + preprocessing · a trained or adapted baseline, documented · experiment logs · app skeleton with real back-end interaction | the app skeleton (the SOW had no app until November) · a trained baseline · experiment logs |
| Thu 11/12 | MS3 Integration and deployment (18) | W&B · one Vertex AI training run · one Vertex AI Pipelines workflow · Cloud Run or Functions deploy · Cloud Logging · documented, tested API | API, Cloud Run, Vertex and monitoring were not in the SOW timeline |
| Tue 12/1 | MS4 Design and development (18) | design doc (wireframes, architecture, data flow, sequence diagram, API contract) · front end wired to the API · CI build/lint/test · ≥50% coverage · one-command local run | the design doc · coverage · the review app wired by 12/1 |
| Fri 12/11 | MS5 Final delivery (24), showcase Thu 12/10 | GKE deploy + scaling demo · CD on merge · ≥70% coverage · automated retraining behind a gate · README, 6-min video, Medium post, public URL + QR · peer review | mostly aligned; O6's batch workers are the scaling demo |

## In progress

### Backend + benchmark

MS2:
- FastAPI service with one real call: upload a page, get back its flagged cells or struck words
  from `pdf-strikethrough-detect`. It provides the `app:app` entrypoint and `/health` route that
  the Dockerfile and the k8s probes already expect.
- Add `pdf-strikethrough-detect` to `pyproject.toml`.
- Zero-shot baseline Z0: the released package on logbook cells; the first experiment log.
- Frontier benchmark: stage B1 is done (10/16: smoke tests about $7, the first pre-registration
  published); stage B2 is done (10/17: dev runs $61, `prereg-2` frozen); stage B3, the test
  run, is sent, scored, audited and published (10/18–10/19, $493; the routes per page kind in
  [its README](benchmarks/frontier/README.md#where-it-stands-as-of-2026-10-19), the full results in
  [RESULTS.md](benchmarks/frontier/RESULTS.md)); stage B4, a model given the package's reading
  (the VLM second look, on printed pages), ran 10/19 ($25), with a scorer fix (deviation 7).
  Already in hand for MS2, offline and free:
  [the package zero-shot on 34 printed dev pages](benchmarks/frontier/results/dev-free-arms/),
  scored by the benchmark's harness. These are printed pages, not the SOW's logbook baselines.

MS3:
- A documented, tested API: detection, review decisions, export.
- Package-side changes the app needs, each shipped to PyPI first: a stable output contract,
  structured run telemetry (the natural Cloud Logging feed), and loading a model from a GCS URL with
  a sha256 check, so a retrained model can deploy without a package release.

### DevOps

MS2:
- GCP project on the course credits; IAM for all three of us; Artifact Registry; GCS buckets.
- `docker compose` running the pipeline with one command, and a `uv` `pyproject.toml` per container.
- DVC with a GCS remote, recording the dataset snapshot each container uses.
- Port `k8s/` from AWS EKS (ALB ingress) to GKE.
- Secrets: API keys in `.env`; service-account JSON in `../secrets/`, mounted at `/secrets`.
- The screenshot of the running instance.

Later:
- MS3: Cloud Run deploy, Cloud Logging, a Vertex AI Pipelines workflow (preprocess → train →
  evaluate).
- MS4: GitHub Actions for build, lint and test, with coverage ≥50% on the API.
- MS5: Pulumi, GKE with a manual scaling demo, CD on merge, automated retraining behind a
  promotion gate, coverage ≥70%.

## Open to scope

Unclaimed work, as raw material. Each item gives its first milestone and what it depends on.

**Data**
- **Never train or tune on** the benchmark's held-out data: G0's dev, test or held-back seeds (the
  generator with other seeds is fine), BRESSAY's test split (all 199 pages, the benchmark's G5), or
  G4's logbook pages. The bill label factory writes to its own directory and takes only bill
  versions published before G2's cutoff (2026-06-30). G3's HWG split is fixed, and its crops set
  aside by document, before the first HWG training run.
- **Logbook ingest:** pages for one collection plus the matching Old Weather transcriptions, into
  GCS under DVC. MS2. See [Data access](#data-access) for which collection.
- **Bill label factory:** GovInfo bill XML marks deleted text, and aligned to the rendered PDF that
  gives exactly labeled printed strikes. MS2. The benchmark already downloads and aligns them
  (`python -m bench fetch bills` and `g2 build` in `benchmarks/frontier/`); only Senate reported
  versions print their struck text.
- **HWG ingest:** the handwritten strike-out dataset (Zenodo 21560739, CC-BY 4.0), shimmed to the
  package's crop convention. Its IAM and `SOW` parts ship labels only. MS2.
- **Cell mapping (O5):** dry-bulb (and wet-bulb) cells per page, with printed ruling lines told
  apart from strikes. MS2 needs a first version, maybe a hand-marked column template per ledger
  format. It blocks labeling, evaluation and the review app.
- **Labeling:** Label Studio over a few hundred hand-verified pages. Label flagged pages plus a
  random sample, so recall stays unbiased. Look-alike marks get their own categories
  (show-through, overwritten digits, archivist marks). Double-label a slice for agreement. Starts
  at MS2 and runs throughout. About 60 pages, held out of all training, become the frontier
  benchmark's logbook set G4 (about 10 dev and 50 test pages, about 100 struck cells), due by MS3:
  chosen by a person rather than by the package's flags, with a quota of pages holding struck
  cells, and labelled with no arm's output in view, the package's included. Its cell scorer can be
  the project's own evaluation module, which the MS3 evaluate step reuses.

**Modeling**
- **Baselines:** Z0 is in the backend track. Still open: handwriting recognition with no deletion
  handling, and the prompted VLM, which comes from the benchmark's G4. By MS3.
- **Check CNN saturation on handwriting:** on the benchmark's 504 printed dev pages the shipped CNN
  is not saturated (of the words it scores, 64% get 0.15 or less and 22% exactly 1.0), so the
  "1.0 on clean and struck crops alike" seen earlier needs measuring on handwritten and logbook
  crops before abstention is built on it. The first modeling experiment.
- **O1 handwriting model:** staged transfer, print → HWG → logbooks; split by document, not by
  crop; tracked in W&B, with one Vertex AI training run by MS3.
- **O2 strike type:** HWG carries a strike-type label.
- **O3 linkage:** struck value → correction, including the wet-bulb neighbour. Struck and not
  rewritten means the observation was withdrawn.
- **O4 calibration and abstention:** the operating point and the review/abstain rule, with
  selective-risk and coverage curves.
- **Evaluation:** K → K′ → K″ and the cost against redundant transcription, by strike type, on
  held-out logbook pages. See the K′ problem under [Risks](#risks).

**App**
- **MS2 skeleton:** a minimal UI (React, as the course demos) with one real call to the API.
- **Review app (MS4):** the SOW's three screens: collection ingest, the review queue (the core
  screen), and cell audit with export. Reviewer decisions (take the correction, withdrawn, not
  struck) become labels, which closes the active-learning loop.
- **Design doc (MS4):** wireframes, architecture, data flow, sequence diagram, API contract.

**Presentations**
- Slides for each TF meeting, and a walkthrough so everyone can answer on every part.
- MS5: blog post, video, showcase, peer review. Keep a running note of who did what; the peer
  review asks.

## Data access

Checked 2026-10-09.
- **No public Old Weather transcription has cell positions, and none flags struck values.** The
  volunteer rule is "type what you see"; two values in one cell are joined with `|`, and consensus
  blanks the values volunteers disagreed on.
- **OW-WW2** (Zenodo 7781108, CC-BY 4.0): 19 Navy ships, 1941–45, with `tdry` per page and hour.
  The cleanest link, but the weather data are typed, so it suits a pilot or a negative set.
- **oldWeather3 Arctic** (github.com/oldweather/oldWeather3, `imma/`): handwritten, but linking a
  record to its page image needs a join through naval-history.net's day-to-image links.
- **Weather Rescue at Sea** (`ed-hawkins/weather-rescue-data`): handwritten, with per-field
  agreement scores, but Royal Navy rather than NARA, and no licence file.
- **NARA images** download without a key from `catalog.archives.gov/medialive/`; there is no bulk
  image dump (the public S3 bucket holds metadata only). The Catalog API needs a key: request one
  from `Catalog_API@nara.gov` early. Store NARA IDs, not URLs, which have moved twice.
- **UoS_Data_Rescue** (Zenodo 15730546, CC-BY 4.0): 1,113 logbook images, US naval logs included,
  with 594k cell boundaries. The best training data for O5.
- **Redundancy** in these collections was 3 classifications per page, not the SOW's 3–8.

## Decisions still open

1. Repo layout: adopt `dlops-io/project-setup-template`'s services or keep our own.
2. Where the model code lives: training here and inference changes upstream in the package, or
   everything in the package.
3. The MS2 cut: the smallest honest demo for 10/20, and whether the baseline is zero-shot only or
   also trained on HWG.
4. Which logbook collection (see Data access).
5. The O5 approach for MS2: hand templates, Label Studio boxes, or table detection trained on UoS.
6. How K′ is measured, before MS3.
7. Working agreements: milestone branches with PRs to `main`, GitHub Issues for tasks, a meeting
   cadence.

## Risks

- **Linking values to cells:** no transcription gives positions, so O5 needs real table detection.
- **The K′ metric:** with no strike flag and blanked disagreements, the SOW's headline metric may
  need redefining. Whether consensus blanks are the struck cells is itself worth testing.
- **The SOW's "3–8×" redundancy** needs a source, or rewording, before the cost comparison uses it.
- **Labeling hours:** the benchmark's labelling is Niles's alone (penciled in 10/16), so it no
  longer draws on the people doing the project's hand verification.
- **Handwriting transfer may stall.** The SOW's fallback: spend more labels on flagged pages.
- **Synthetic data gives positives and stroke shapes, not hard negatives;** don't present it as
  hard negatives. Crop accuracy on HWG is not pipeline accuracy.
- **Releases:** the app pins the package from PyPI, so anything the app needs ships upstream first.
- **Cost:** the course credits, and any VLM calls on the app path.
