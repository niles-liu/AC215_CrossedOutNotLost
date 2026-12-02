# Roadmap

What is left for MS5, due Tue 12/15 at 10:00 PM ET with no late submissions, as of 2026-12-01, by
owner. Rubric: the [course page](https://harvard-iacs.github.io/2026-AC215/milestone5/).
`milestone-guidelines/milestone5.md` is an older copy: the dates are now 12/14 and 12/15, and the
blog post no longer has to be on Medium.

MS5 is graded in four places: the **repo** from `main` (10 points), the **video** (7), the
**showcase** on Mon 12/14 (5) and the **blog post** (4). Repo work lands on `main` by Wed 12/9, so
the video shows the final app.

## Niles: repo and submission

- **Batch lease** (by Fri 12/4, before the scaling demo): a pod takes over a `processing` batch
  only when its owner has gone quiet, in place of requeueing every one at startup. Today a new
  replica redoes batches another pod is still working on, and a batch on a removed pod waits for
  the next restart (the known limit in `docs/design.md`).
- **Coverage bar at 70%** in CI, with `docs/testing.md`'s threshold, numbers and list of what is
  not tested brought up to date. `src/backend` and `model` are at 91%.
- **Retraining gate** (by Mon 12/7): a pipeline step after `train` that lets a model through only
  when its `metrics.json` says it beats the shipped model (recipe 2's four clauses), and a README
  section on those metrics and thresholds. How a passing model reaches the app is open. Reruns
  score on HWG's val writers and `printed`, which earlier runs were already judged on, so they test
  the workflow, not a new model.
- **README** (by Wed 12/9): a Known issues and limitations section, and the intro's line on
  shipping a fine-tune brought in line with the gate.
- **Submit** on the course portal by Tue 12/15: the repo link (`main`), the video file and the blog
  link.

## Wilson: repo

- **Kubernetes** (by Sun 12/6; Niles takes it over if the app is not serving from the cluster by
  then): the app deployed to a GKE cluster, and CI deploying to it on every merge to `main`.
  Whether Cloud Run stays as well is your call; the showcase needs one public URL for its QR code.
- **Scaling demo** (by Tue 12/8, after the batch lease): replicas scaled up and back down by hand,
  with the commands and screenshots or logs in the repo, linked from README.
- **Automated retraining** (by Wed 12/9): a pipeline run starts on its own when the training data
  or the pipeline code changes, and its model goes through the gate.
- **README Deployment section** rewritten for the cluster: setup, deploy and scaling.

## Vivian: video and blog

- **Video** (by Sat 12/12): 6 minutes, MP4, at least 720p. The problem and our solution, the
  architecture and key components, a live demo of the deployed app, and the challenges with how we
  solved them. Record it once the cluster serves the app; the MS4 deck's diagrams can be reused.
- **Blog post** (by Sun 12/13): 600 to 800 words for a general audience on the problem, the
  solution, the approach and its impact, with visuals, at any public link. StrikeNet appears only
  as the package's pretrained model, as in README.

## Everyone: showcase and forms

- **Showcase** on Mon 12/14, in our one-hour booth slot (not yet assigned): the app live at its
  public URL, a printed QR code to it, sample pages with crossed-out words (printed and
  handwritten) for visitors to photograph, and a laptop. Monitors are provided for most teams.
- **Self and peer review forms**, each of us, by Tue 12/15.
