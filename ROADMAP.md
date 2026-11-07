# Roadmap

What is open for MS3, due Thu 11/12 at 10:00 PM ET, as of 2026-11-07. Each item has one owner.
Notes under an item come from a review of the repo on 11/1, from checks of HWG and the shipped
model on 11/3, from the training runs of 11/4 (in `experiments/`), and from a check of the repo and
`ac215-group8` on 11/7.

- **Niles:**
  - Package work after the training, not graded (`pdf-strikethrough-detect` 0.15.0 or later):
    - long thin pages that take minutes, in RapidOCR and in line finding (0.14.2 skips, with
      RapidOCR, a page more than 32 times as tall as it is wide; the app's narrow-page refusal
      stays meanwhile);
    - warnings as `{code, page, message}`;
    - fine-tuned weights, with `train`'s builder and loader as public API and thresholds
      recalibrated on crops the comparison didn't use, only once a fine-tune passes a rule on
      writers no model has been judged on (MS4 at the earliest).
      - Note: PREREG also allows training on bills from before G2's cutoff and on BRESSAY's
        training split, which are more work.
- **Wilson:** MS3's training, pipeline and serverless boxes (`milestone-guidelines/milestone3.md`).
  As of 11/7 none is started on `ac215-group8` (the Vertex AI, Secret Manager and Cloud Run APIs are
  off). MS2's `dvc push` is done.
  - **Training on Vertex AI, by Sun 11/8:** one Vertex AI Pipelines run of `hwg`, `printed` and
    `printtrain` → `train`, with `train` as a Vertex custom job, logged to W&B online (the team's
    key in Secret Manager). That one run is the evidence for both the custom job and the pipeline.
    The stages are done and checked in their images; `src/pipeline/README.md`'s "The training
    stages on Vertex AI" has what each step needs.
    - Note: the run repeats recipe 2's verdict run and decides nothing, so it runs once, and again
      only after a crash before `metrics.json` is written. A smoke run may pass `train` `--steps 0`
      and no other flag. Don't change a stage's code or `train`'s defaults; HWG's split and the
      seeds are fixed (CLAUDE.md, "Held-out data"). Ask Niles if a stage exits 2 for a reason its
      message doesn't fix, or fails some other way.
  - **Cloud Run serving the API, by Sun 11/8,** reachable by the TF with the same API key as GKE.
    GKE keeps serving beside it.
  - **Evidence and README, by Mon 11/9,** for the walkthrough: screenshots in `docs/evidence/`,
    linked from README, of the W&B run and of a `curl` against Cloud Run (the key never on
    screen); README sections on reproducing a training run, running the ML pipeline, and deploying
    and redeploying to Cloud Run; Cloud Run's logs in `MONITORING.md`.
    - Note: PR #26 rewrites README's Deployment paragraph (`app:app` becomes
      `src.backend.app:app`), so build on it once #26 merges.
- **Vivian:**
  - PR #26, the benchmark tab: its review
    (https://github.com/niles-liu/AC215_CrossedOutNotLost/pull/26#pullrequestreview-5814004003)
    asks for three changes. Swap the three package rows for the `P-app:0.14.2@18d29e2` rows at
    `df1323e`; keep Cloud Run in README's TBD line; and in its one README conflict, take `main`'s
    "Working API" line. Then merge it, by Sun 11/8.
  - A clean-checkout check on her laptop of README's MS3 sections: the tests, the app with no
    cloud credentials and the pipeline. Fix the docs, or file what breaks, by Mon 11/9.
    - Note: PR #26 adds README's "Run the app locally"; check it as written.
  - The MS3 deck (`docs/slides/ms3/`), and README's "Changes since MS2", whose TBD line she updates
    as Wilson's items land. Owners send her their figures and numbers by Sun 11/8.
    - Note: `docs/slides/ms3/` is empty; `ms2/main.tex` is the template. "Changes since MS2"
      compares against `milestone2` (34d5313): `git diff --stat origin/milestone2 main`.
    - Note: the fine-tune's results are in `experiments/2026-11-04-fine-tune.md`, as the MS2 deck
      cited Z0's log: all three recipes side by side, each run's tables, the search, recipe 3's
      simulation, the W&B runs, and how to rerun each. It is Niles's whole delivery for the deck:
      its numbers, and any chart made from its tables.
- **All:** on Mon 11/9 each owner walks the other two through their part; run-through Tue 11/10;
  `milestone3` at `main`'s final commit on Wed 11/11, and its hash on Canvas by Thu 11/12.

Moved to MS4, the frontend milestone: the upload worker, the text as reviewed in the export (each
file's result saved with package 0.14.0's `page_words`, rebuilt with `render_text`) and a package
release with fine-tuned weights, once a fine-tune proves better on writers no model has been judged
on (Niles; MS3's did not); the whole review API (batch list, items, page images, decisions, undo,
export) and its frontend, to the contract in `model/review.py` (Vivian); the upload flow pointed at
the real `/api/detect`; `pytest-cov` toward MS4's 50%.

Cut: Z0's hand-label audit. `src/labeling/` stays as tooling, though its README still reads as if
the audit were owed. Also cut from MS3: a separate `score` stage (`train` scores both models, and
MS5's deploy gate is where one belongs) and `train --smoke`'s self-drawn crops (`--limit` covers
quick runs).
