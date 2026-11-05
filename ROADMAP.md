# Roadmap

What is open for MS3, due Thu 11/12 at 10:00 PM ET, as of 2026-11-04. Each item has one owner.
Notes under an item come from a review of the repo on 11/1, from checks of HWG and the shipped
model on 11/3, and from the training decisions of 11/4.

- **Niles:**
  - Training code that runs on a laptop, shaped like the class's model-training demo, with
    StrikeNet as the pretrained base, in three new pipeline stages, each a container run as
    `python -m pipeline.<stage> --in <dir> --out <dir>` on local folders. It stays in this repo
    until the fine-tune proves better (see the package work below). `hwg` is done (PR #24),
    `train` by Thu 11/5, `printed` by Sat 11/7; a real run on Vertex, through Wilson's pipeline
    and logged to W&B online, by Sun 11/8. All of it runs on a laptop's CPU in minutes: Vertex is
    only for the evidence run.
    - `hwg`: HWG (Zenodo 21560739, checked by md5) as the package's `crops.jsonl` and `crops/`,
      labelled `struck` or `clean`; the pipeline's run writes it to
      `gs://ac215-group8-pipeline-data/training/hwg/`, so no copy by hand. Split by writer
      (`src/pipeline/hwg/split_rule.toml`): GoBo's 40 writers 28/6/6, drawn within six strata of
      real strikes; written's 17 writers 9/4/4; all of ASAP to test, which gets no crops. The seed
      (8) and the drawn `split.json` are committed and never change (it is G3's split). Train is
      52,992 crops from 37 writers, val 11,554 from 10.
      - Note: only the synthetic, written and collected parts have images; IAM's rows in
        collected and all of SOW's are labels only. Synthetic is drawn from GoBo, and every clean
        GoBo crop in collected is byte-identical to a synthetic one, so GoBo's writers split
        jointly across both. Drop the `circled` crops outside test (a circle is not a strike
        through the word) and any image under both labels (3 pairs). HWG's crops are tight (ink
        fills ~95% of the height) where the package's are about half ink, so `hwg` sets paper of
        245 and up to white, which also removes a label cue (synthetic's struck crops have
        pure-white paper, their clean twins mostly don't), then pads 0.45 × the height above and
        below. `--dump-crops` can't measure this: it keeps only strike candidates, already
        resized.
    - `train`: `cnn._build_torch_net` from the pinned 0.14.0 with the shipped model's weights,
      fine-tuned on `hwg`'s training writers and logged to W&B (offline without a key), with flags
      for the recipe, seed and `--limit`. Reads `hwg`, `printed` and (recipe 2) `printtrain`. Writes
      `strike_verdict_cnn.onnx` and its meta, a `metrics.json` scoring the shipped model and the
      new one on `hwg`'s validation writers (never G3's test writers) and on `printed`, and a
      `manifest.json` with the W&B run link, the inputs' hashes (`crops.jsonl` carries each
      crop's pixel hash), the seed and the commit. `--epochs 0` scores the shipped model alone:
      the smoke test and the baseline.
      - Note: the whole net trains, at a low learning rate (Adam, about 1e-4), with plain BCE: no
        class weights, since train is about half struck (each synthetic strike has its clean
        twin), though written alone is 90% struck. No augmentation, no early stopping and no
        recalibration, so nothing is chosen on the crops the comparison uses.
      - Note (recipe 1): both models keep the shipped thresholds (`p_hi` 0.85, `p_lo` 0.15); the
        new meta copies the shipped one but for `version`. Recalibrating is package work. AUC
        sits beside the thresholds, since fine-tuning on balanced data also moves the model's
        confidence.
      - Note: the shipped ONNX folds BatchNorm into its first three convs. Their weights go into
        `net.0`, `net.4` and `net.8` with each BatchNorm set to identity, which matches ONNX
        Runtime to 2e-5; a test checks that against the shipped file. Keep BatchNorm frozen while
        fine-tuning: in training mode it moves the logits by up to 19 at the first step. In eval
        mode the identity folds back on export, so the ONNX has the shipped file's shape; a test
        loads it with the package's own loader (`PDF_STRIKETHROUGH_MODEL_DIR`, which also points
        the app or the benchmark at a new model with no release) and checks it scores as torch
        did.
      - Note: its own `pyproject.toml` and container, as `hwg`'s, with torch from the CPU-only
        index (the default Linux wheel brings about 2 GB of CUDA), `onnx` for the export, and
        `tracking.py` copied into the image. CI also runs mypy.
      - What counts as beating the shipped model, fixed on 11/4 before any run. On the same crops,
        both models at p ≥ 0.85 (the share between the thresholds reported too), by source and
        class, never pooled across them (val is 96% synthetic), with a per-writer breakdown and
        AUC by source:
        - handwriting, on HWG's real validation crops: recall on real strikes (written's 384,
          GoBo's 33) is higher than the shipped model's, and the share of real clean words
          (written's 48, and synthetic's 5,544 clean crops, which are GoBo's own handwriting)
          called struck rises by at most 0.5 points;
        - print, on `printed`: recall on struck words and the share of live words called struck
          each within 1 point of the shipped model's, pooled, with each strike type reported.
      - Recipe 1, the defaults above (3 epochs, lr 1e-4, batch 64, seed 0), ran once on 11/4 and
        does not beat the shipped model by this rule: it separates handwriting better (AUC up in
        both sources) but scores most real strikes below 0.85, and print got worse.
    - Recipe 2, decided 11/4 after recipe 1's validation and printed numbers were seen: the knobs
      and the rule below were written with those numbers in view, but nothing in them is chosen on
      val, printed or the calibration writers.
      - Held out: 8 of hwg's 37 training writers set the new model's thresholds and are never
        trained or tuned on: one GoBo writer from each of six strata of real strikes, and two
        written ones, drawn once with Niles's seed 20261105 (`src/pipeline/train/heldout_rule.toml`)
        into the committed `heldout.json`. The other 29 are dealt round-robin into three folds,
        GoBo's in stratum order.
      - Print to train on: `printtrain`, G0's generator with Niles's seed 20261106 at G0-test's
        quotas, cut as `printed` cuts, less any crop whose pixels are also in the printed check.
        Its folds are pages, (page // 3) mod 3, since page i is set in font i mod 3; a crop
        repeated across pages stays in its first page's fold.
      - Fixed: Adam at 1e-4 decayed to 0 along a cosine, batch 64, seed 0 (Niles's), BatchNorm
        frozen, plain BCE, G0's labels for print. A batch draws its print crops at their natural
        class balance, struck ones evenly over the twelve strike groups (S1-S7, which are E1's,
        and E2-E6), live ones half plain words and half decoys (N2, N2b, N3).
      - Chosen by cross-validation (`python -m src.pipeline.train.tune`): each config trains three
        times on two folds and is scored on the third. On each fold its threshold t is set as
        the verdict run sets `p_hi` (below), on that fold's real strikes; the objective is the
        mean of two shares of clean words called struck at t, written's and GoBo's, pooled over
        the folds. A config is eligible when, at t, against the shipped model at 0.85 on the
        same crops (both calling on p rounded to 3 decimals): real-strike recall in each source
        falls by at most max(2, ceil(3% of n)) strikes; no more clean words are called struck in
        either source, and fewer in one (clause 1 below); print recall falls by at most 0.5
        points; live print called struck rises by at most 0.5 points, and live decoys (N2, N3) by
        at most 1. Since t matches the shipped model's recall in each source, the recall guard
        holds by construction: a check, not evidence that recall carries to new writers. The
        configs, each changing the incumbent:
        0. the base: 16 print crops a batch, hwg's other 48 drawn uniformly, 1,300 steps;
        1. synthetic strikes re-inked as dark as their word: HWG drew them near black over grey
           handwriting (a pixel at 0.99 or darker in 67% of synthetic struck crops, 0.2% of
           written ones), a cue no real strike carries;
        2. 5, 12 or 24 of the 48 from real crops (written's clean words a quarter of those), with
           augmentation (ink level, a slight blur, noise, a vertical shift of up to 2 px), and 12
           without it;
        3. 8 print crops a batch if the incumbent is eligible, else 24;
        4. 2,600 steps;
        5. if the incumbent draws real crops: written's clean words at their natural share of
           those draws, or half of them if its clean written words score higher than its clean
           GoBo words;
        6. if the incumbent is still not eligible, 32 print crops a batch.
        A variant replaces an eligible incumbent only if its objective is at least 2 points lower
        and lower in at least 2 of the 3 folds. An ineligible incumbent gives way to the eligible
        variant with the lowest objective or, with none eligible, to the variant that falls
        shortest of eligibility, if shorter than the incumbent: each failing guard's excess over
        its bound in points of its crops, summed (for the clean-words guard, the least change that
        would make one source one word fewer and the other no more). Exact ties go to the earlier
        config, and objectives and shortfalls are compared exactly, from counts.
        - Amended 11/4, after the first search (at `d49d1fb`: every config ineligible, the base
          chosen, so no verdict run), before any recipe-2 model was scored on val or printed and
          before any calibration writer's crop was scored by any model (recipe 1's run, at
          `891480c`, had scored val and printed with both models); Niles approved both. The
          clean-words guard, since without it an eligible config could still fail clause 1. Moving
          toward eligibility, since an ineligible incumbent could not move at all, so stages 3 to 6
          only varied the base, never the config closest to eligible (24 real crops a batch).
        - Result, 11/4, at `cfcf8ac`: `4-steps2600`, eligible, now `train`'s defaults (24 print
          crops a batch, 24 real crops with a quarter of them written's clean words, augmented,
          re-inked, 2,600 steps). Configs 0 to 2 failed the live-print and decoy guards, all but
          24 real crops a batch the clean-words guard too, so stages 1 and 2 moved to the variant
          shortest of eligibility: re-inking, then 24 real crops (1.1 points short). 24 print crops
          made it eligible (objective 21.37); 2,600 steps replaced it (15.02, lower in every fold);
          written's clean words at their natural share (15.33) did not. At thresholds of 0.35 to
          0.60, set by written's strikes on every fold, it called 1 of written's 84 clean words
          struck and 5,876 of GoBo's 20,363 (the shipped model at 0.85: 34 and 8,549), 24 of
          13,229 live print words (6) and 6 of 1,790 decoys (4), and caught 3,201 of 3,403 struck
          print words (3,053).
      - The verdict run is one run of the chosen recipe on this Mac (Niles, 11/4), on all 29 fit
        writers and all of `printtrain`. If the chosen recipe is not eligible there is no verdict
        run, and val and printed stay unscored. No run follows once the calibration writers, val
        or printed are scored, except the same run again after a crash before `metrics.json` is
        written. Wilson's Vertex run reproduces it for MS3; its numbers are reported but decide
        nothing.
        - Ran once on 11/4, from `a087b6b`, in 3 minutes: it does not beat the shipped model. Clause
          2 fails for written: 345 of its 384 strikes caught at `p_hi` 0.654, where the rule asks
          350 (the shipped model's 362 less 12). Written's strikes on the calibration writers set
          `p_hi` (GoBo's would have set 0.676), and its two writers would each have set 0.329 and
          0.87 alone. Every other clause holds: clean words called struck fell from 26 to 4 of
          written's 48 and from 2,417 to 1,261 of synthetic's 5,544; GoBo's strikes caught rose from
          23 to 27 of 33; print recall rose from 1,841 to 1,882 of 2,040; live print called struck
          went from 0 to 1 of 8,291, decoys 0 to 0 of 1,024. AUC rose from 0.854 to 0.969 on written
          and from 0.718 to 0.897 on synthetic. (On p rounded to 3 decimals the shipped model calls
          26 written clean words and 1,841 print strikes where recipe 1's run counted 25 and 1,840
          on p.) Nothing follows it, and by the note below a verdict that it does not beat is weak
          evidence.
      - The new model's thresholds match the shipped model's recall in each source, set on the
        calibration writers' real strikes only (synthetic ones would set them otherwise), scored
        through the exported ONNX by the package's loader, on p rounded to 3 decimals as the
        package calls (`detect.apply_cnn_verdict` compares `round(p, 3)`). For each source, K is
        the strikes the shipped model calls at its 0.85, and t that source's K-th largest new
        score: the highest threshold catching as many. `p_hi` is the lowest t, so neither source
        catches fewer; a source with K = 0 sets no bound, and with none set there are no
        thresholds (refused). `p_lo` is matched the same way at the clean end: the K-th smallest
        new score over the clean words, K the shipped model's calls at its 0.15, at most `p_hi`
        (0 with K = 0); it changes no call in 0.14.0. Both go into the meta. Reported, not used:
        each source's t, which set `p_hi`, the threshold matched over both sources pooled, each
        writer's own, and the package's conformal thresholds (alpha 0.05) for both models.
        Recall is reported per source and writer, on the calibration writers and on val.
        - Amended 11/4, before any recipe-2 model was scored on val or printed and before any
          calibration writer's crop was scored by any model (recipe 1's run had scored val and
          printed): the package's conformal floor put `p_hi` at 0.01 to 0.34 on unseen writers'
          strikes, so every config failed print in the first search. Niles left the rule to subagent
          review: one reviewer argued for matching in each source, one for pooling, and a third
          broke the tie for each source, since rule v2 judges recall per source and the calibration
          set's mix of sources (192 written to 40 GoBo strikes) is chance. Out-of-fold scores of the
          first search's 24-real-crops config were in view while the rule was chosen, and on them it
          makes that config ineligible (the pooled rule would have made it eligible). Rounding to 3
          decimals reaches every call, both models', in `train` and `tune`. The search reruns from
          scratch on this rule and its result stands, even if nothing is eligible.
        - With two written calibration writers, `p_hi` depends heavily on the draw: in simulated
          draws from the fit writers, a model that beats the shipped one at a single threshold
          over all 29 passed only 27 to 37% of the time under either matching rule. A verdict that
          it does not beat is weak evidence.
      - What counts as beating the shipped model for recipe 2, fixed before the held-out draw (the
        rounding to 3 decimals and the reported list below were added by the 11/4 amendment): the
        new model at its meta's `p_hi` against the shipped model at 0.85, as it ships (calling on
        p rounded to 3 decimals), on the same crops, in the verdict run:
        1. handwriting, by source: no more real clean words called struck in either source
           (written's 48, GoBo's 5,544), and fewer in at least one;
        2. handwriting, by source: real strikes caught at least the shipped model's count less
           max(2, ceil(3% of n)) (written's 384: 12; GoBo's 33: 2; Niles, 11/4);
        3. print: recall on struck words falls by at most 1 point, pooled;
        4. print: the share of live words called struck rises by at most 1 point, pooled, and of
           live decoys (N2 and N3, most of what the line finder hands StrikeNet) by at most 2.
        Reported beside it, not judged: the same clauses with the new model at the pooled match,
        and with both models at the package's conformal thresholds; recipe 1's rule (both at
        0.85); AUC by source, per writer and per stratum. In 0.14.0 a word is struck at
        `round(p, 3) >= p_hi` and `p_lo` changes no call, so `p_hi` decides.
    - Recipe 3, planned 11/4 after recipe 2's verdict was seen, stopped that day: recipe 2 with k
      written calibration writers, drawn afresh with GoBo's and the folds, and the search rerun. It
      reverses recipe 2's "no run follows" (Niles, 11/4). Recipe 2 failed clause 2 alone, for
      written, at a `p_hi` its two written calibration writers set (alone they would have set 0.329
      and 0.87). Its one change, more written calibration writers, was picked after val's verdict,
      as recipe 2's note had foreseen on fit writers alone; k and all that follows are chosen on
      recipe 2's fit writers only, some of whom the new draw then holds out (no threshold is set
      on them). The threshold rule stays as it is, K the shipped model's own catches: a margin
      aiming `p_hi` lower, because val needed it lower, would be choosing on val, and any new
      estimator can already be scored against 0.329, 0.87 and 0.676.
      - Niles's seed for the draw: 9. It is written here, and pushed, before the simulation runs,
        and no one runs `draw.assign` with it before the draw.
      - A simulation sets k: `src/pipeline/train/simulate.py`, committed with tests on fakes before
        it reads a real crop, then run once (again only after a crash) from a clean checkout, on
        recipe 2's 29 fit writers and `printtrain`, refusing any other `heldout.json`. Written's 9
        training writers have 96 strikes and 12 clean words each, so k = 4 leaves 5 to fit, dealt
        2/2/1; more would leave two folds one written writer each.
        - Scores: the chosen recipe's (`4-steps2600`) out-of-fold scores on recipe 2's folds, as
          `tune` computes them, for k = 2, 3 and 4, each in replicates r = 0, 1 and 2 (training
          seed r). k = 3 and 4 leave out of each fold's fit the first 1 or 2 of its written
          writers in a shuffle drawn from r (k = 4's include k = 3's), so each k's models lose
          what its final model would. k = 2, r = 0 is the search's own run and must reproduce
          `4-steps2600`'s counts in recipe 2's search exactly, or nothing is judged.
        - Draws, for each k: every choice of k of the 7 written writers as pseudo-calibration and
          3 of the rest as pseudo-val (val has 4; k = 4 leaves 3), each with the same 100 GoBo
          draws for every k and r, from their own seed-0 stream: one pseudo-calibration writer
          from each of the six strata `draw.py` forms over the 22 (3/4/4/3/4/4), and six
          pseudo-val writers at random from the rest. That is 21,000, 14,000 and 3,500 draws a
          replicate. `p_hi` is set on the pseudo-calibration by `train`'s own `thresholds()`, and
          rule v2 judged on the pseudo-val's crops and all of `printtrain` by its own
          `metrics.rule`. P(k) is the share of draws whose `beats` is True (None is a fail),
          averaged over r. Each clause's pass rate and the spread of `p_hi` are reported, in
          aggregate only.
        - Its leanings: fold fits start from 4 or 5 written writers, not 7, and P(2) comes from
          the config these folds chose, so the comparison leans against going on. P assumes the
          rerun search chooses `4-steps2600` again.
        - Decided before it runs: k is whichever of 3 and 4 has the higher P (3 on a tie), and
          recipe 3 goes on only if that P is at least 50% and at least 10 points above P(2),
          compared exactly. Otherwise it stops, this entry records the P's, and neither val nor
          `printed` is judged again. No other k or estimator is tried once the P's are seen.
        - Ran once on 11/4, from `cf3715f`, in 1 hour 47 minutes: it says stop. k = 2, r = 0
          reproduced `4-steps2600`'s counts in recipe 2's search exactly. P(2) is 73.67%
          (221/300), P(3) 73.34% (15,401/21,000) and P(4) 71.05% (373/525); by replicate (r = 0,
          1 and 2) 73.2, 76.1 and 71.6% for k = 2, 69.7, 74.0 and 76.3% for k = 3, and 71.7, 70.4
          and 71.0% for k = 4. So k = 3, whose P is above 50% but 0.33 points below P(2), not 10
          above it. For k = 2, 3 and 4: clause 1 held in 95.6, 96.4 and 95.8% of draws, clause 2
          in 78.1, 76.9 and 75.2%, and clauses 3 and 4 in all of them. `p_hi`, over the 6,300,
          10,500 and 10,500 pseudo-calibration sets: median 0.554, 0.522 and 0.465; 5th to 95th
          percentile 0.331 to 0.634, 0.307 to 0.675 and 0.331 to 0.623; range 0.311 to 0.733,
          0.289 to 0.693 and 0.271 to 0.665. Every set had one, and written's strikes set it in
          98.1, 99.98 and 99.99% of them. So recipe 3 stops here: no draw, search or verdict run,
          val and `printed` are not judged a third time, and recipe 2's verdict is the last on
          them. Its commits reach `pipeline/train` at the stop (Niles, 11/4), since nothing `train`
          runs has changed.
      - Then as recipe 2's: the seed and k go into `heldout_rule.toml` in the commit that removes
        `heldout.json` (recipe 2's stays at `588fd65`); `draw` runs once over all 37 training
        writers (one GoBo writer per stratum and k written ones) into a new `heldout.json`; the
        search reruns from scratch on the new folds, since some new calibration writers were in
        the folds that chose `4-steps2600`, and its result stands even with nothing eligible (then
        no verdict run); `train`'s defaults become its choice, and `train` labels its model
        `+hwg-r3`; and one verdict run on this Mac, fitting 31 − k writers.
      - Its commits go to `pipeline/train-r3`, each pushed before the step it fixes, and reach
        `pipeline/train` (PR 25) only after the verdict run, so no pipeline run scores val or
        `printed` with recipe 3's code first.
      - Unchanged: rule v2 and its slack, the threshold rule, the search (configs, stages,
        objective, guards, adoption), training seed 0, `printed`, `printtrain`, one GoBo
        calibration writer per stratum, three folds, and the pinned package 0.14.0, whatever the
        package fixes meanwhile.
      - Val's writers and `printed` are then judged a third time. Recipe 3 is the last attempt on
        them, whatever it finds, and a pass is reported as coming on the third look, beside
        recipes 1 and 2's verdicts.
    - `printed`: a printed check, for evaluation only. Pages from G0's generator (`bench/g0.py`
      on `frontier-benchmark-b1`, pinned at `70bc407`) with Niles's seed 20261104, a build the
      size of G0-dev, rendered at 200 dpi; each word cut with the package's `word_crop_px` from
      the generator's word box and labelled `struck` if it has a struck span (masked words left
      out), into `crops.jsonl` and `crops/` as `hwg` writes them, with the word's strike type
      and style. It doesn't block `train`.
      - Note: PREREG's "Held out from training" bars any model that later runs as an arm (the
        retrained package will) from training or tuning on G0's dev, test or held-back seeds,
        BRESSAY's test split (G5), G4's pages or bills published after G2's cutoff, and choosing
        the model counts as tuning. The generator with another seed is allowed: 20261104 is
        neither G0's dev seed (20261008) nor its test seed (20261009), its sha256 is not the
        held-back seed's, and nothing else in PREREG uses it. Train on printed crops only if the
        check shows print getting worse, and then from a seed other than the check's. Bills from
        before G2's cutoff and BRESSAY's training split are allowed too, but are more work: later.
  - Package work after the training, not graded (`pdf-strikethrough-detect` 0.15.0 or later):
    - once the fine-tune passes `train`'s rule above (handwriting better, print no worse),
      `train`'s builder and loader move into the package as public API, with the new weights
      and thresholds recalibrated on crops the comparison didn't use (MS4);
    - pages a malformed PDF loses with no warning, and a file MuPDF repairs while reading it
      raising `IndexError` mid-detection (the app answers it with a 422 meanwhile);
    - long thin pages that take minutes, in RapidOCR and in line finding (the app's narrow-page
      refusal stays meanwhile);
    - TIFF frames decoded only when read, warnings as `{code, page, message}`, and the CLI's
      doubled warnings and its tracebacks on some damaged images.
- **Wilson:**
  - MS2's leftover `uv run dvc push`, until `uv run dvc status -c` reports `data/ingest` in sync.
  - W&B: the key in Secret Manager.
    - Note: the project is set up: team `wilpappi-harvard-university`, project
      `climate-data-rescue`, runs started with `src/pipeline/tracking.py`'s `init_run`, which
      reads `WANDB_API_KEY` (and `WANDB_ENTITY` / `WANDB_PROJECT` to override). Secret Manager's
      API is not yet enabled on `ac215-group8`.
      Vertex can't inject a secret as an env var, so the submit script fetches the key and passes
      it, with `GIT_COMMIT`. The evidence run must log online.
  - A Vertex AI custom training job (the image in Artifact Registry, a submit script, one run
    logged to W&B) by Wed 11/4, on any small trainer image (the course's `model-training` demo
    will do): it proves Vertex, W&B and Secret Manager, and Niles's `train` image replaces it from
    Thu 11/5. CPU is enough for the 79k-parameter CNN, so no GPU quota.
    - Note: the course requires a README section on reproducing a training run (W&B setup, the
      job's configuration); nobody else owns it.
  - A Vertex AI Pipelines workflow, `hwg`, `printed` and `printtrain` → `train`, reusing Niles's
    containers, end to end by Sun 11/8. Its run is MS3's evidence run, logged to W&B online; the
    verdict on recipe 2 comes from Niles's run on his Mac (see `train`).
    - Note: build the images with `--platform linux/amd64` and pass `GIT_COMMIT` to each step
      (PR #24 has `hwg`'s details). A machine can grey a few of HWG's crops a level differently
      (arm64 Linux 1 in 60; amd64, emulated on a Mac, none), and `printtrain` rasterizes 6 crops
      differently on amd64; each crop's pixel hash records which a run used.
    - Note: the course also requires a README section on running the ML pipeline. A stage replaces
      `--out` by renaming a folder, which Vertex's `/gcs/` mount may refuse: run each stage on
      local folders and copy to and from GCS.
    - Note: run the `train` step as a Vertex custom job, as the course's `ml-workflow` demo does,
      and the one run is the evidence for both the job and the pipeline.
  - Cloud Run serving the API, reachable by the TF, by Wed 11/4, with redeploy steps in README and
    Cloud Logging in `MONITORING.md`. Give it 2 GiB, 2 vCPU, a concurrency of 2 and an 11-minute
    request timeout (a queued `/api/detect` can wait 300 s for the one ahead, then run 300 s). Its
    service account creates and deletes objects in the upload bucket (`roles/storage.objectUser`).
    Cloud Run takes at most 32 MiB per HTTP/1 request, below `/api/upload`'s 100 MB cap.
    - Note: the image listens on 8000 and Cloud Run expects 8080, so deploy with `--port 8000`.
    - Note: set `GCS_BUCKET` and `APP_ENV=production`. Without the bucket, uploads go into the
      container and vanish; the startup log says which storage it chose.
    - Note: README's deployment section says `app:app` (it is `src.backend.app:app`) and
      describes GKE. `MONITORING.md`'s filters and `monitoring/dashboard.json` are GKE's
      (`k8s_container`): move them to `cloud_run_revision`, or mark the dashboard MS5.
  - CI's GKE deploy authenticates with `get-gke-credentials` now (the latest `gcloud` crashed in
    `gke-gcloud-auth-plugin`). Left for MS5, which grades continuous deployment: the job only
    sets the image and never applies `k8s/`.
  - Evidence in `docs/evidence/`, linked from README: the W&B run, and a `curl` against Cloud Run.
- **Vivian:**
  - `API.md` for every endpoint, its `curl` examples run against GKE, by Sun 11/8.
    - Note: `/api/upload` only stores the files and returns a placeholder batch until MS4's
      worker (`pages` counts a PDF as 3), so say so.
  - A clean-checkout check on her laptop of README's MS3 sections: the tests, the app with no
    cloud credentials and the pipeline. Fix the docs, or file what breaks, by Mon 11/9.
    - Note: README's `uv sync` leaves out FastAPI (the `deploy` group), so `uv run pytest` fails;
      CI runs `uv sync --group deploy`. README never says how to start the app (`uv run uvicorn
      src.backend.app:app`, then `pnpm dev` in `src/frontend`), that uploads go to `_uploads/`
      without `GCS_BUCKET`, or that the first `/api/detect` takes minutes while models load.
  - The benchmark tab and `/api/metrics`: real numbers in place of the made-up
    `src/backend/sample_metrics.json`, by Sun 11/8. They are in the frontier benchmark's tables on
    the `frontier-benchmark-b1` branch (`git show origin/frontier-benchmark-b1:<path>`; its
    RESULTS.md defines each column): the four flagships at their best prompt from
    `benchmarks/frontier/results/test/results.csv`, and the package the app runs, 0.14.0, from
    the `P-app:0.14.0@0667f3f/P-native` and `/P-scan` rows of
    `benchmarks/frontier/results/p-app/results.csv`, on G2 (Senate bills) and G5 (handwriting),
    each labelled by its set. Niles adds package rows as he releases it, so keep the numbers in
    one data file that can be swapped without code changes, and reshape `ModelMetrics` and the
    charts to those columns. Rename the page's "Climate Data Rescue" header to the project's name.
    - Note: the flagships' table is results 2, which supersedes the public results 1; use it. The
      flagships' best settings are the rows of RESULTS.md's "Every system at its best
      setting" table: `opus-5-5:R2:C2`, `gemini-4-argon:R5:C2-tiled`, `gpt-6-astra:R2:C2-tiled`,
      `grok-4-7:R2:C2`. Their seconds per page are `nan` in `results.csv`; take them from that
      table. `P-native` has no G5 row (handwriting has no PDF). One `dataset` field in
      `BenchmarkResponse` can't describe two sets, and rows keyed by model name collide across
      sets. Both CSVs start with a BOM: read them as `utf-8-sig`. The old name is also in
      `index.html`'s title and `app.py`'s.
  - The MS3 deck (`docs/slides/ms3/`) and README's "changes since MS2" section. Owners send her
    their figures and numbers by Sun 11/8.
    - Note: `docs/slides/ms3/` is empty; `ms2/main.tex` is the template. "Changes since MS2"
      compares against `milestone2` (34d5313): `git diff --stat origin/milestone2 main`.
- **All:** on Mon 11/9 each owner walks the other two through their part; run-through Tue 11/10;
  `milestone3` at `main`'s final commit on Wed 11/11, and its hash on Canvas by Thu 11/12.

Moved to MS4, the frontend milestone: the upload worker, the text as reviewed in the export (each
file's result saved with package 0.14.0's `page_words`, rebuilt with `render_text`) and the package
release with the fine-tuned weights, once they prove better (Niles); the whole review API (batch
list, items, page images, decisions, undo, export) and its frontend, to the contract in
`model/review.py` (Vivian); the upload flow pointed at the real `/api/detect`; `pytest-cov` toward
MS4's 50%.

Cut: Z0's hand-label audit. `src/labeling/` stays as tooling, though its README still reads as if
the audit were owed. Also cut from MS3: a separate `score` stage (`train` scores both models, and
MS5's deploy gate is where one belongs) and `train --smoke`'s self-drawn crops (`--limit` covers
quick runs).
