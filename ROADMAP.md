# Roadmap

What is open for MS3, due Thu 11/12 at 10:00 PM ET, as of 2026-11-09. Each item has one owner.
Notes under an item come from a review of the repo on 11/1, from checks of HWG and the shipped
model on 11/3, from the training runs of 11/4 (in `experiments/`), and from a check of the repo and
`ac215-group8` on 11/7, and from Wilson's Cloud Run and Vertex work of 11/9.

- **Wilson:** MS3's training, pipeline and serverless boxes (`milestone-guidelines/milestone3.md`),
  all three done on 11/9 (PR #28, merged; README's "Training on Vertex AI" and "Deployment").
  - **Training on Vertex AI, done 11/9:** one Vertex AI Pipelines run, `2026-11-10-3ab73f9`, of
    `hwg`, `printed` and `printtrain` → `train` as a Vertex custom job (`e2-standard-4`, CPU),
    logged to W&B online with the team's key from Secret Manager (`wandb-api-key`), after a smoke
    run with `--steps 0`. The stages ran unchanged behind `src/pipeline/vertex/step.py`; its
    outputs are under `gs://ac215-group8-pipeline-data/training/2026-11-10-3ab73f9/`, its numbers
    beside the Mac run's in `experiments/2026-11-04-fine-tune.md`. Commands in
    `src/pipeline/README.md`, "The training stages on Vertex AI".
  - **Cloud Run serving the API, done 11/9,** at
    `https://climate-data-rescue-407207039939.us-central1.run.app` with the same API key, now in
    Secret Manager (`climate-data-rescue-api-keys`). Wilson chose to replace GKE rather than keep
    it beside Cloud Run: CI deploys `cloudrun/service.yaml` on every push to `main`, and the GKE
    cluster and its IP were deleted on 11/9 once Cloud Run passed its curl check (`k8s/` stays as
    MS2's history).
  - **Evidence and README, done 11/9 but for two screenshots:** `docs/evidence/cloud-run-curl.txt`
    is the curl transcript; Wilson adds `docs/evidence/cloud-run-curl.png` (the Terminal window
    is open) and `docs/evidence/wandb-train-run.png` (the run's W&B page, linked from the
    experiment log), both already linked from README. README has the Vertex, pipeline and Cloud
    Run sections; `MONITORING.md` has Cloud Run's logs; `API.md` the Cloud Run URL; `openapi.yaml`
    the API's document.
    - Note: PR #26's README conflict is in "Changes since MS2", Secrets and Deployment; take
      `main`'s bullets (they include #26's "Experiment tracking" one and `src.backend.app:app`)
      and #26's "Run the app locally" section.
- **Vivian:**
  - PR #26, the benchmark tab: its review
    (https://github.com/niles-liu/AC215_CrossedOutNotLost/pull/26#pullrequestreview-5814004003)
    asks for three changes. Swap the three package rows for the `P-app:0.14.2@18d29e2` rows at
    `df1323e`; drop its TBD line, since `main`'s "Changes since MS2" now has Cloud Run and Vertex
    (see Wilson's note above for the README conflicts); and take `main`'s "Working API" line. Then
    merge it, by Sun 11/8.
  - A clean-checkout check on her laptop of README's MS3 sections: the tests, the app with no
    cloud credentials and the pipeline. Fix the docs, or file what breaks, by Mon 11/9.
    - Note: PR #26 adds README's "Run the app locally"; check it as written.
  - The MS3 deck (`docs/slides/ms3/`). README's "Changes since MS2" is current as of 11/9 (Wilson's
    items landed). Owners send her their figures and numbers by Sun 11/8; Wilson's are the Vertex
    run's section of the experiment log and `docs/evidence/`.
    - Note: `docs/slides/ms3/` is empty; `ms2/main.tex` is the template. "Changes since MS2"
      compares against `milestone2` (34d5313): `git diff --stat origin/milestone2 main`.
    - Note: the fine-tune's results are in `experiments/2026-11-04-fine-tune.md`, as the MS2 deck
      cited Z0's log: all three recipes side by side, each run's tables, the search, recipe 3's
      simulation, the W&B runs, and how to rerun each. It is Niles's whole delivery for the deck:
      its numbers, and any chart made from its tables.
- **All:** on Mon 11/9 each owner walks the other two through their part; run-through Tue 11/10;
  `milestone3` at `main`'s final commit on Wed 11/11, and its hash on Canvas by Thu 11/12.

Moved to MS4, the frontend milestone: the upload worker and the text as reviewed in the export
(each file's result saved with package 0.14.0's `page_words`, rebuilt with `render_text`) (Niles);
the whole review API (batch list, items, page images, decisions, undo, export) and its frontend, to
the contract in `model/review.py` (Vivian); the upload flow pointed at the real `/api/detect`;
`pytest-cov` toward MS4's 50%.

Cut: Z0's hand-label audit. `src/labeling/` stays as tooling, though its README still reads as if
the audit were owed. Also cut from MS3: a separate `score` stage (`train` scores both models, and
MS5's deploy gate is where one belongs) and `train --smoke`'s self-drawn crops (`--limit` covers
quick runs). Also cut: a package release with fine-tuned weights, since MS3's fine-tune did not beat
the shipped model.
