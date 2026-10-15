"""Running a stage (PREREG.md, Operations): requests, the response cache, batches, the model-ID
check, resubmission, the dry run and scoring.

    python -m bench harness dry-run <stage>... [--smoke]
    python -m bench harness submit <stage> [--model M ...] [--workers N]
    python -m bench harness collect <stage>
    python -m bench harness status <stage>
    python -m bench harness score <stage>

A stage's requests are rebuilt from `plans.py` every time, each keyed by a hash of everything
sent; `submit` lists them in `runs/<stage>/requests.jsonl`. Every attempt is appended to
`runs/<stage>/responses.jsonl` and never rewritten, so a rerun calls no API for a request that
already has a final answer: `ok`, a refusal, an output-limit stop, an answer that fails to parse
(an empty one included), or a request error on its fourth attempt (three resubmissions).

Two things are not attempts and leave a request pending: a `transient` error (rate limit,
authentication, quota or spend limit), and a request in a batch not yet collected. Five request
errors in a row stop sending to a model. A response reporting a model other than the pinned one
is recorded as `model_mismatch`, and the stage then refuses to submit, collect or score until
`expect` is re-pinned to the model that served (its answers then count, unsent again). `submit`
and `collect` hold a lock on the stage. The latency sample turns the SDKs' own retries off, so
each timed call is one attempt.

The repeats and the effort ablation share answers (`plans.SHARED`): a request one of them holds
a final answer to from the model now pinned, or holds in a batch not yet collected, is not sent
by the other, which reads that answer as its own (`reused_from` names the stage in its scores). A
request's attempts in both count toward its four, they hold one lock, a model mismatch in one
stops both, and a dry run prices a shared request once.
"""

import functools
import json
import re
import statistics
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from datetime import date
from pathlib import Path

from bench import arms, plans, prompts, providers, render
from bench.common import (
    GT, ROOT, RUNS, SETS, append_jsonl, config, harness_commit, load_pages, lock, read_jsonl,
    sha256_bytes, tags_in_force, write_jsonl,
)  # fmt: skip
from bench.providers import OUTPUT_LIMIT, Reply, Request, now
from bench.score import ParseError, normalize, parse, score_page, tokens_from_words, uncertain

MAX_ATTEMPTS = 4
FINAL = {"ok", "refusal", "length", "parse_error"}
TRANSIENT = re.compile(
    r"RateLimit|rate_limit|Authentication|PermissionDenied|InsufficientQuota|\b(?:401|402|403|429)\b"
    r"|quota|billing|credit balance|spend(?:ing)? limit|usage limit",
    re.I,
)
TRIP = 5  # request errors in a row that stop sending to a model
MAX_TRANSIENT = 3  # transient retries per request per run
BACKOFF_S = 1.0  # the wait before resubmission n is BACKOFF_S * 2**n, at most a minute
BATCH_BYTES, BATCH_REQUESTS = 100_000_000, 10_000  # per batch: under every provider's limit


class ModelMismatch(RuntimeError):
    """A response reported a model other than the pinned one (PREREG, Operations)."""


class ProviderDown(RuntimeError):
    """Request errors in a row: the provider is failing, so its requests are left pending."""


# ------------------------------------------------------------------------------------ requests


@functools.cache
def _qa_items() -> dict[str, dict]:
    return {q["qa_id"]: q for q in read_jsonl(GT / "G0-qa.jsonl")}


def _prompt(model: dict, item: plans.Item):
    rung, page = item.cell.rung, item.page_id
    if rung in prompts.RUNGS:
        return prompts.assemble(model, rung, item.cell.input, page, item.cell.para)
    if rung.startswith("QA-"):
        question = _qa_items()[item.qa_id]["question"]
        return prompts.qa(model, page, question, rung.removeprefix("QA-"))
    if rung == "M+P":
        return prompts.m_plus_p(model, page)
    if rung == "P→M":
        return prompts.text_only(model, page)
    raise ValueError(f"unknown rung {rung!r}")


def settings(model: dict, cell: plans.Cell) -> dict:
    keys = ("image_detail", "media_resolution")
    return {
        "effort": cell.effort,
        "max_tokens": OUTPUT_LIMIT,
        **{k: model[k] for k in keys if k in model},
    }


def build(stage: str, write: bool = False) -> tuple[list[Request], dict[str, dict]]:
    """The stage's requests and, per custom ID, what the response records carry about it."""
    models = config("models")
    reqs, meta, items = [], {}, plans.items(stage)
    wanted = {i.page_id for i in items}
    render.require_current([p for p in load_pages(*SETS) if p["page_id"] in wanted])
    for item in items:
        cell = item.cell
        model = {**models[cell.model], "key": cell.model}
        system, parts = _prompt(model, item)
        how = plans.mode(stage, model)
        sets = settings(model, cell) | ({"service_tier": "flex"} if how == "flex" else {})
        texts = [system, *(p.text for p in parts if p.kind == "text")]
        key = {"id": model["id"], "settings": sets, "system": system,
               "parts": [[p.kind, p.sha256 or p.text] for p in parts], "repeat": cell.repeat}  # fmt: skip
        cid = sha256_bytes(json.dumps(key, sort_keys=True, ensure_ascii=False).encode())[:32]
        if cid in meta:
            raise ValueError(
                f"{stage}: two items build the same request ({cell.arm}, {item.page_id})"
            )
        # the latency sample times one call each: no SDK retry, and no back-off, inside it
        retries = 0 if stage == "latency" else 2
        reqs.append(Request(cid, cell.model, model, system, parts, effort=cell.effort,
                            service_tier=sets.get("service_tier"), retries=retries))  # fmt: skip
        meta[cid] = {
            "custom_id": cid, "arm": cell.arm, "page_id": item.page_id, "qa_id": item.qa_id,
            **asdict(cell), "mode": how, "settings": sets,
            "fewshot": any(p.path.startswith("prompts/") for p in parts),
            "prompt_sha256": sha256_bytes(json.dumps(texts, ensure_ascii=False).encode()),
            "input_sha256": sha256_bytes("".join(p.sha256 for p in parts if p.kind != "text").encode()),
        }  # fmt: skip
    if write:
        write_jsonl(RUNS / stage / "requests.jsonl", meta.values())
    return reqs, meta


def attempts(stage: str) -> dict[str, list[dict]]:
    """Every attempt, per request. An answer recorded as another model's counts as what it was
    once `expect` is re-pinned to the model that served it: it is billed, and not sent again."""
    models = config("models")
    out: dict[str, list[dict]] = {}
    for row in read_jsonl(RUNS / stage / "responses.jsonl"):
        if row["status"] == "model_mismatch" and row.get("answer_status"):
            if row["reported_model"] == _expected(models.get(row["model"], {"expect": "TBD"})):
                row = row | {"status": row["answer_status"]}
        out.setdefault(row["custom_id"], []).append(row)
    return out


def _sharing(stage: str) -> tuple[str, ...]:
    """The stage and those whose answers it shares (plans.SHARED), itself first."""
    return (stage, *(s for s in plans.SHARED if s != stage)) if stage in plans.SHARED else (stage,)


def _lock(stage: str) -> Path:
    """The lock a stage's submit and collect hold: one for the stages sharing answers, so they
    never send the same request at once."""
    return RUNS / ".shared.lock" if stage in plans.SHARED else RUNS / stage / ".lock"


def answers(stage: str) -> dict[str, list[dict]]:
    """attempts(stage), shared: a request without a final answer here takes a sharing stage's
    final one (an identical request is answered once); failing that, its attempts in every
    sharing stage are its history, so the attempt limit counts them all. In the sharing stages an
    answer counts only while its model is the one pinned, a stage's own included, so after a
    re-pin both send again rather than set one model's answers against another's."""
    if stage not in plans.SHARED:
        return attempts(stage)
    models = config("models")
    out, *others = (_pinned(attempts(s), models) for s in _sharing(stage))
    for cid in set().union(*others):
        if is_final(out.get(cid)):
            continue
        theirs = [a[cid] for a in others if cid in a]
        lent = [x for x in theirs if is_final(x)]
        history = out.get(cid, []) + [row for x in theirs if not is_final(x) for row in x]
        if lent or history:
            out[cid] = lent[0] if lent else sorted(history, key=lambda r: r.get("recorded", ""))
    return out


def _pinned(atts: dict[str, list[dict]], models: dict) -> dict[str, list[dict]]:
    """The attempts that count while the model now pinned is the one compared: its answers (one
    naming no model counts by the pin it was sent under), the other attempts sent under that
    pin, so the attempt limit holds whatever an error names, and any mismatch, which stops the
    stage until resolved."""
    out = {}
    for cid, rows in atts.items():
        if mine := [r for r in rows if _now_pinned(r, models)]:
            out[cid] = mine
    return out


def _now_pinned(row: dict, models: dict) -> bool:
    pin = _expected(models.get(row["model"], {"expect": "TBD"}))
    if row["status"] == "model_mismatch":
        return True
    if row["status"] in FINAL and row.get("reported_model") is not None:
        return row["reported_model"] == pin
    return row.get("expected_model") == pin


def counted(atts: list[dict] | None) -> list[dict]:
    """The attempts that count: a transient error is not one."""
    return [a for a in atts or () if a["status"] != "transient"]


def is_final(atts: list[dict] | None) -> bool:
    c = counted(atts)
    return bool(c) and (c[-1]["status"] in FINAL or len(c) >= MAX_ATTEMPTS)


def open_batches(stage: str) -> list[dict]:
    rows = read_jsonl(RUNS / stage / "batches.jsonl")
    closed = {r["batch_id"] for r in rows if "collected" in r}
    return [r for r in rows if "collected" not in r and r["batch_id"] not in closed]


def in_flight(stage: str) -> dict[str, str]:
    """The requests in a batch not yet collected, by this stage or one sharing its answers, each
    with the stage whose batch holds it."""
    return {cid: s for s in reversed(_sharing(stage)) for b in open_batches(s)
            for cid in b["custom_ids"]}  # fmt: skip


def pending(stage: str, reqs: list[Request]) -> list[Request]:
    flying, atts = in_flight(stage), answers(stage)  # in that order: collect records, then closes
    return [r for r in reqs if not is_final(atts.get(r.custom_id)) and r.custom_id not in flying]


def mismatched(stage: str) -> dict[str, list[str]]:
    """Models with a recorded mismatch the current pin still disagrees with, in this stage or one
    sharing its answers: re-pinning `expect` to what was served clears them (their requests are
    then sent again)."""
    models = config("models")
    out: dict[str, list[str]] = {}
    for s in _sharing(stage):
        for atts in attempts(s).values():
            for a in atts:
                if a["status"] != "model_mismatch":
                    continue
                expect = _expected(models[a["model"]])
                if expect is not None and a["reported_model"] != expect:
                    where = "" if s == stage else f" (in {s})"
                    out.setdefault(a["model"], []).append(
                        f"reported {a['reported_model']!r}, expected {expect!r}{where}"
                    )
    return out


def _refuse_mismatches(stage: str, models: set[str] | None = None) -> None:
    bad = {m: v for m, v in mismatched(stage).items() if models is None or m in models}
    if bad:
        detail = "; ".join(f"{m}: {len(v)} ({v[0]})" for m, v in bad.items())
        raise ModelMismatch(f"{stage}: responses from another model: {detail}")


# ------------------------------------------------------------------------------------ recording

_LOCK = threading.Lock()


@functools.cache
def _run_meta() -> dict:
    return {"commit": harness_commit(), "package": arms.fingerprint(), "tags": tags_in_force()}


def _expected(model: dict) -> str | None:
    """The model ID a response must report: the pinned `expect` (GPT-6's served-model header)."""
    return None if model["expect"].startswith("TBD") else model["expect"]


def _discount(reply: Reply, batch_id: str | None) -> str | None:
    """The half-price route that served an answer: a batch, or the Flex tier Azure reports."""
    if batch_id:
        return "batch"
    return "flex" if reply.extra.get("service_tier") == "flex" else None


def record(stage: str, model: dict, reply: Reply, meta: dict, attempt: int, batch_id=None) -> dict:
    """Append one attempt and return it. An empty answer, or a JSON one that fails to parse, is a
    parse failure now, so it is final; the reported model is checked."""
    status = reply.status
    if status == "request_error" and TRANSIENT.search(str(reply.extra.get("error", ""))):
        status = "transient"
    if status == "ok" and not reply.text.strip():
        status = "parse_error"
    elif status == "ok" and meta["rung"] in prompts.RUNGS and prompts.json_answer(meta["rung"]):
        try:
            parse(reply.text, json_answer=True)
        except ParseError:
            status = "parse_error"
    expect = _expected(model)
    answered = status in ("ok", "length", "parse_error") or reply.reported_model is not None
    answer = None  # what a mismatched response was, kept for a re-pin to the model that served
    if answered and status not in ("request_error", "transient") and expect is not None:
        if reply.reported_model != expect:  # a refusal naming no model is not a mismatch
            answer, status = status, "model_mismatch"
    usd = cost(meta["model"], reply.usage, _discount(reply, batch_id))
    if usd is None and status == "refusal" and not reply.usage and price(meta["model"]):
        usd = 0.0  # a prompt a content filter blocked: no tokens reported, none billed
    row = {
        "run_id": stage, **meta, "pinned_model": model["id"], "expected_model": expect,
        "reported_model": reply.reported_model, "started": reply.started,
        "finished": reply.finished, "recorded": now(), "latency_s": reply.latency_s,
        "batch_id": batch_id, "attempt": attempt, "status": status, "answer_status": answer,
        "text": reply.text, "usage": reply.usage, "extra": reply.extra, "cost_usd": usd,
        **_run_meta(),
    }  # fmt: skip
    with _LOCK:
        append_jsonl(RUNS / stage / "responses.jsonl", row)
    return row


# ---------------------------------------------------------------------------------- submitting


def _send(stage: str, provider, req: Request, meta: dict, done: int, stop, trip: dict) -> None:
    """One request, resubmitted after a request error until it has had four attempts, and after a
    transient error up to MAX_TRANSIENT times this run (then it waits for the next run). The wait
    doubles with every retry and ends early when the run stops."""
    n, waits = done, 0
    while not stop.is_set():
        row = record(stage, req.model_config, provider.send(req), meta, n + 1)
        status = row["status"]
        if status == "model_mismatch":
            stop.set()
            raise ModelMismatch(
                f"{meta['arm']}: reported {row['reported_model']!r}, expected {row['expected_model']!r}"
            )
        with _LOCK:
            trip["n"] = trip["n"] + 1 if status in ("request_error", "transient") else 0
            tripped = trip["n"] >= TRIP
        if tripped:
            stop.set()
            raise ProviderDown(
                f"{req.model}: {TRIP} request errors in a row; last: {row['extra'].get('error')}"
            )
        n += status != "transient"
        waits += 1
        if (
            status not in ("request_error", "transient")
            or n >= MAX_ATTEMPTS
            or waits > MAX_TRANSIENT
        ):
            return
        stop.wait(min(BACKOFF_S * 2**waits, 60))


def _size(req: Request) -> int:
    """A request's rough size on the wire: base64 files plus text."""
    return sum(
        len(p.text) if p.kind == "text" else (ROOT / p.path).stat().st_size * 4 // 3
        for p in req.parts
    )


def _chunks(reqs: list[Request]) -> list[list[Request]]:
    out, cur, size = [], [], 0
    for r in reqs:
        n = _size(r)
        if cur and (size + n > BATCH_BYTES or len(cur) >= BATCH_REQUESTS):
            out.append(cur)
            cur, size = [], 0
        cur.append(r)
        size += n
    return out + [cur] * bool(cur)


def submit(stage: str, models: list[str] | None = None, workers: int = 8) -> int:
    """Send the stage's pending requests: batches per model where the stage batches it, else
    `workers` at a time (one at a time for the latency sample, which times each call). A stage
    sharing answers sends the others' pending requests with its own, page by page."""
    workers = 1 if stage == "latency" else workers
    with lock(_lock(stage)):
        _refuse_mismatches(stage)
        reqs, meta = build(stage, write=True)
        if stage in plans.SHARED:  # sent together, each page's requests at once
            for other in _sharing(stage)[1:]:
                more, theirs = build(other, write=True)
                reqs += [r for r in more if r.custom_id not in meta]
                meta = theirs | meta
            reqs.sort(key=lambda r: meta[r.custom_id]["page_id"])  # stable: cells keep their order
        if unknown := sorted(set(models or ()) - {r.model for r in reqs}):
            raise ValueError(f"{stage} sends nothing to {', '.join(unknown)}")
        todo = [r for r in pending(stage, reqs) if models is None or r.model in models]
        _refuse_expired({r.model for r in todo})
        if not stage.startswith("smoke"):
            unpinned = sorted({r.model for r in todo if r.model_config["expect"].startswith("TBD")})
            if unpinned:
                raise ValueError(
                    f"no pinned model ID to check for {', '.join(unpinned)} (models.toml)"
                )
        atts = answers(stage)  # a request's attempts in every sharing stage count
        _run_meta()  # once, before any worker thread records
        down = []
        for model in dict.fromkeys(r.model for r in todo):
            mine = [r for r in todo if r.model == model]
            provider = providers.get(mine[0].model_config)
            if meta[mine[0].custom_id]["mode"] == "batch":
                for chunk in _chunks(mine):
                    try:
                        batch_id, ids, error = provider.submit_batch(chunk), None, None
                    except providers.PartialBatch as e:  # recorded, so never sent again
                        batch_id, ids, error = e.batch_id, e.custom_ids, e
                    ids = [r.custom_id for r in chunk] if ids is None else ids
                    append_jsonl(RUNS / stage / "batches.jsonl", {
                        "batch_id": batch_id, "model": model, "custom_ids": ids,
                        "meta": {c: meta[c] for c in ids}, "submitted": now(),
                    })  # fmt: skip
                    print(f"{model}: batch {batch_id} with {len(ids)} requests")
                    if error:
                        raise error
                continue
            stop, trip = threading.Event(), {"n": 0}
            with ThreadPoolExecutor(workers) as pool:
                jobs = [pool.submit(_send, stage, provider, r, meta[r.custom_id],
                                    len(counted(atts.get(r.custom_id))), stop, trip) for r in mine]  # fmt: skip
                try:
                    for job in as_completed(jobs):
                        job.result()
                except ProviderDown as e:  # this provider is failing: leave its requests pending
                    stop.set()
                    pool.shutdown(cancel_futures=True)
                    down.append(str(e))
                    continue
                except BaseException:  # a mismatch, Ctrl+C: stop sending at all
                    stop.set()
                    pool.shutdown(cancel_futures=True)
                    raise
            print(f"{model}: {len(mine)} requests sent")
        if down:
            raise ProviderDown("; ".join(down))
    return len(todo)


def collect(stage: str) -> int:
    """Read every finished batch, once: a reply already recorded for this batch is skipped, so a
    rerun after a crash records nothing twice. Request errors go back to pending for the next
    submit; a model-ID mismatch stops the stage once the batch is recorded. A stage sharing
    answers reads the others' batches too, each reply recorded under the stage that sent it."""
    models = config("models")
    done = 0
    with lock(_lock(stage)):
        blocked = set(mismatched(stage))  # their batches wait; other models' are read
        for holder, batch in [(s, b) for s in _sharing(stage) for b in open_batches(s)]:
            model = {**models[batch["model"]], "key": batch["model"]}
            provider = providers.get(model)
            if batch["model"] in blocked or not provider.batch_done(batch["batch_id"]):
                continue
            own, atts = attempts(holder), answers(holder)
            seen = {
                a["custom_id"]
                for rows in own.values()
                for a in rows
                if a["batch_id"] == batch["batch_id"]
            }
            for reply in provider.batch_results(batch["batch_id"], batch["custom_ids"]):
                if reply.custom_id in seen or reply.custom_id not in batch["meta"]:
                    continue
                n = len(counted(atts.get(reply.custom_id))) + 1
                record(holder, model, reply, batch["meta"][reply.custom_id], n, batch["batch_id"])
                seen.add(reply.custom_id)  # a reply the provider repeats is recorded once
            append_jsonl(
                RUNS / holder / "batches.jsonl", {"batch_id": batch["batch_id"], "collected": now()}
            )
            done += 1
    _refuse_mismatches(stage)
    return done


def status(stage: str) -> dict[str, dict[str, int]]:
    """Per model, its requests by state: final (by status, naming the stage an answer is shared
    from), in a batch (naming another stage's), a model mismatch, or pending."""
    reqs, _ = build(stage)
    flying, own, atts = in_flight(stage), attempts(stage), answers(stage)
    out: dict[str, dict[str, int]] = {}
    for r in reqs:
        mine, a = own.get(r.custom_id), atts.get(r.custom_id)
        # this stage's last attempt, else the request's history's
        tail = (mine or a or [{}])[-1].get("status")
        if tail == "model_mismatch" and not is_final(mine):
            state = "model_mismatch"
        elif is_final(a):
            last = counted(a)[-1]
            state = last["status"] + (f", from {last['run_id']}" if last["run_id"] != stage else "")
        elif r.custom_id in flying:
            holder = flying[r.custom_id]
            state = "in batch" if holder == stage else f"in batch ({holder})"
        else:
            state = "pending"
        row = out.setdefault(r.model, {})
        row[state] = row.get(state, 0) + 1
    return out


# ------------------------------------------------------------------------------------ cost


def tokens(usage: dict) -> tuple[int, int]:
    """(input, output) tokens from any provider's usage, thinking counted as output."""
    if "promptTokenCount" in usage:  # Gemini
        inp = usage["promptTokenCount"]
        if "totalTokenCount" in usage:
            return inp, usage["totalTokenCount"] - inp
        return inp, (usage.get("candidatesTokenCount") or 0) + (
            usage.get("thoughtsTokenCount") or 0
        )
    if "prompt_tokens" in usage:  # Chat Completions (xAI's image route)
        inp = usage["prompt_tokens"]
        return inp, usage.get("total_tokens", inp + usage.get("completion_tokens", 0)) - inp
    inp = sum(
        usage.get(k) or 0
        for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    )
    if "total_tokens" in usage:  # Responses (Azure, xAI): reasoning wherever it is counted
        return inp, usage["total_tokens"] - inp
    return inp, usage.get("output_tokens") or 0


def searches(usage: dict) -> int:
    """xAI's billed document searches on C1 (B1 smoke test checks the usage field's name)."""
    return usage.get("num_sources_used") or usage.get("num_server_side_tools_used") or 0


def price(model: str) -> dict | None:
    return config("prices").get(model)


def _refuse_expired(models: set[str]) -> None:
    """A promotional price (`until` in prices.toml, its last day) stops sending and dry runs
    once it has passed, until prices.toml holds the price list then in force (PREREG,
    Operations: Cost)."""
    today = date.today().isoformat()
    gone = sorted(f"{m} (until {p['until']})" for m in models
                  if (p := price(m)) and "until" in p and p["until"] < today)  # fmt: skip
    if gone:
        raise ValueError(f"prices.toml's price has expired for {', '.join(gone)}: update it")


def _usd(p: dict, inp: float, out: float, discount: str | None, n_searches: float) -> float:
    """USD at price table `p`: tokens at the `batch` or `flex` multiplier where one applies,
    xAI's document searches at their own price."""
    rate = p.get(discount, 1.0) if discount else 1.0
    tokens_usd = (inp * p["input"] + out * p["output"]) / 1e6 * rate
    return tokens_usd + p.get("per_search", 0.0) * n_searches


def cost(model: str, usage: dict, discount: str | None = None) -> float | None:
    """USD for one answer; `discount` is `batch` or `flex`, its multiplier in prices.toml."""
    p = price(model)
    if p is None or not usage:
        return None
    return _usd(p, *tokens(usage), discount, searches(usage))


BILLED = {"ok", "refusal", "length", "parse_error", "model_mismatch"}


def spent() -> float:
    """USD recorded so far, over every stage."""
    return sum(r["cost_usd"] or 0.0 for path in RUNS.glob("*/responses.jsonl")
               for r in read_jsonl(path) if "custom_id" in r)  # fmt: skip


def _observed() -> tuple[dict, dict, dict]:
    """From every billed answer so far (the smoke test, then dev): input tokens by route and
    image size (few-shot requests apart), output tokens by model and rung and by model, and xAI's
    searches by model and input. Output-limit stops count: they are the costliest answers."""
    sizes = render.manifest()
    inp: dict[tuple, list[int]] = {}
    out: dict[tuple, list[int]] = {}
    found: dict[tuple, list[int]] = {}
    for path in RUNS.glob("*/responses.jsonl"):
        for row in read_jsonl(path):
            if "custom_id" not in row or row["status"] not in BILLED or not row.get("usage"):
                continue
            i, o = tokens(row["usage"])
            px = tuple(sizes.get(row["page_id"], {}).get("c2_px", ()))
            few = row.get("fewshot", False)
            for key in ((row["model"], row["input"], px, few), (row["model"], row["input"], few)):
                inp.setdefault(key, []).append(i)
            for key in ((row["model"], row["rung"]), (row["model"],)):
                out.setdefault(key, []).append(o)
            found.setdefault((row["model"], row["input"]), []).append(searches(row["usage"]))
    return inp, out, found


def _p95(xs: list[float]) -> float:
    return statistics.quantiles(xs, n=20, method="inclusive")[-1] if len(xs) > 1 else float(xs[0])


def dry_run(stages: list[str], smoke: bool = False) -> float:
    """Price every request of the stages without a final answer, pending or in a batch, before
    more is spent (PREREG, Operations): input tokens from Anthropic's token counting, else the
    median seen for the same route and image size; output and thinking at the 95th percentile
    seen per model and rung (per model with `smoke`, the smoke test having run few rungs),
    doubled with `smoke`; a PDF's searches at the 95th percentile seen on its input. A request it
    can't price is an error, as the total would be too low, and so is a total that passes the
    cap with what is already spent. A sharing stage is priced with the others, as it sends
    their requests too."""
    stages = list(dict.fromkeys(x for s in stages for x in _sharing(s)))
    inp_seen, out_seen, searches_seen = _observed()
    sizes = render.manifest()
    total, by, missing = 0.0, {}, set()
    shared: set[str] = set()  # SHARED stages send an identical request once: price it once
    for stage in stages:
        (reqs, meta), atts = build(stage), answers(stage)
        _refuse_expired({r.model for r in reqs})
        for req in (r for r in reqs if not is_final(atts.get(r.custom_id))):
            if stage in plans.SHARED:
                if req.custom_id in shared:
                    continue
                shared.add(req.custom_id)
            m, p = meta[req.custom_id], price(req.model)
            px = tuple(sizes.get(m["page_id"], {}).get("c2_px", ()))
            try:
                exact = providers.get(req.model_config).count_tokens(req)
            except Exception:  # counting is a convenience; seen usage stands in
                exact = None
            ins = [exact] if exact is not None else inp_seen.get(
                (req.model, m["input"], px, m["fewshot"]), inp_seen.get((req.model, m["input"], m["fewshot"]))
            )  # fmt: skip
            outs = (
                out_seen.get((req.model,))
                if smoke
                else out_seen.get((req.model, m["rung"]), out_seen.get((req.model,)))
            )
            pdf = any(part.kind == "pdf" for part in req.parts) and p and p.get("per_search")
            found = searches_seen.get((req.model, m["input"])) if pdf else [0]
            if p is None or not ins or not outs or not found:
                missing.add(f"{req.model}:{m['rung']}:{m['input']}" + ("" if p else " (no price)"))
                continue
            discount = m["mode"] if m["mode"] in ("batch", "flex") else None
            o = _p95(outs) * (2 if smoke else 1)
            usd = _usd(p, statistics.median(ins), o, discount, _p95(found))
            total += usd
            by[(stage, req.model)] = by.get((stage, req.model), 0.0) + usd
    for (stage, model), usd in sorted(by.items()):
        print(f"  {stage:<16} {model:<18} ${usd:>9.2f}")
    so_far = spent()
    print(f"total ${total:.2f}, with ${so_far:.2f} already spent")
    if missing:
        raise ValueError(
            f"can't price (no price, or no usage seen yet): {', '.join(sorted(missing))}"
        )
    cap = config("budget")["cap_usd"]
    if isinstance(cap, (int, float)) and so_far + total > cap:
        raise ValueError(f"${so_far + total:.2f} in all passes the ${cap:.2f} cap: add "
                         "drop_order's next item to `dropped` in config/budget.toml")  # fmt: skip
    return total


# ------------------------------------------------------------------------------------ scoring


def outputs(stage: str) -> list[dict]:
    """Every final answer of the stage, a shared one included, as tokens (None for a failed page),
    parsed now with the scorer as it stands, and its status as that parse reads it (an answer the
    scorer now reads is `ok`, one it can't is a `parse_error`); then the free arms on the stage's
    pages: P-scan's tokens carry its `cnn_prob`, and its output the model meta's band (`band`).
    `probabilities` marks the arms giving words a probability of being struck: JSON answers and
    P-scan."""
    _refuse_mismatches(stage)
    _, meta = build(stage)
    atts = answers(stage)
    out = []
    for cid, m in meta.items():
        if not is_final(a := atts.get(cid)):
            continue
        last = counted(a)[-1]
        source = {"reused_from": last["run_id"]} if last["run_id"] != stage else {}
        tokens_, status = None, last["status"]
        json_answer = m["rung"] in prompts.RUNGS and prompts.json_answer(m["rung"])
        if status in ("ok", "parse_error") and not m["rung"].startswith("QA-"):
            try:
                tokens_ = parse(last["text"], json_answer=json_answer)
            except ParseError:
                tokens_ = None
            usable = tokens_ is not None and any(normalize(t.text)[0] for t in tokens_)
            status = "ok" if usable else "parse_error"
        out.append({
            "arm": m["arm"], "page_id": m["page_id"], "model": m["model"], "rung": m["rung"],
            "input": m["input"], "qa_id": m["qa_id"], "status": status,
            "attempts": len(counted(a)), "cost_usd": sum(x["cost_usd"] or 0 for x in a),
            "priced": all(x["cost_usd"] is not None for x in a if x["status"] in BILLED),
            # a model's seconds per page come from the latency sample alone: elsewhere calls run
            # in parallel, batched or queued at Flex
            "latency_s": last["latency_s"] if stage == "latency" else None,
            "tokens": tokens_, "text": last["text"], "probabilities": json_answer, **source,
        })  # fmt: skip
    cache, timed = arms.cached(), arms.cached(arms.LATENCY)
    rate = config("prices").get("cpu", {}).get("usd_per_vcpu_hour")
    for pid in dict.fromkeys(m["page_id"] for m in meta.values()):
        for arm in arms.ARMS:
            if (rec := cache.get((arm, pid))) is not None:
                if "words" in rec:
                    toks = tokens_from_words(rec["words"], rec.get("cnn_prob"))
                else:  # B-naive outputs every word live (PREREG, Arms and inputs)
                    toks = parse(rec["text"], marks=arm != "B-naive")
                # billed: CPU time from the pinned cost pass; latency: the default-thread pass
                cpu = rec.get("cpu_s") if rec.get("pass") == "cost" else None
                usd = None if cpu is None or rate is None else cpu * rate / 3600
                meta_ = (rec.get("package") or {}).get("model_meta") or {}
                band = {"band": [meta_["p_lo"], meta_["p_hi"]]} if "p_lo" in meta_ else {}
                out.append({"arm": arm, "page_id": pid, "model": arm, "status": "ok",
                            "cpu_s": cpu, "cost_usd": usd, "priced": usd is not None,
                            "latency_s": timed.get((arm, pid), {}).get("wall_s"),
                            "tokens": toks, "probabilities": arm == "P-scan",
                            **(band if arm == "P-scan" else {})})  # fmt: skip
    return out


def unfinished(stage: str) -> list[str]:
    """What keeps a stage from being complete: requests without a final answer, and free arms
    missing on its pages. Scoring around them would drop those pages from both sides of every
    comparison instead of scoring them as failures."""
    reqs, meta = build(stage)
    atts, cache = answers(stage), arms.cached()
    todo = Counter(r.model for r in reqs if not is_final(atts.get(r.custom_id)))
    out = [f"{m}: {n} requests not final" for m, n in sorted(todo.items())]
    pages = dict.fromkeys(m["page_id"] for m in meta.values())
    missing = Counter(a for p in pages for a in arms.ARMS
                      if arms.applies(a, p) and (a, p) not in cache)  # fmt: skip
    return out + [f"{a}: {n} pages not run" for a, n in sorted(missing.items())]


def score(stage: str, partial: bool = False) -> list[dict]:
    """Score every final answer of the stage, and the free arms on the stage's pages. An
    incomplete stage is refused unless `partial` (while iterating on dev)."""
    _refuse_mismatches(stage)
    if (gaps := unfinished(stage)) and not partial:
        raise ValueError(
            f"{stage} is incomplete ({'; '.join(gaps)}); score with --partial to see it anyway"
        )
    pages = {p["page_id"]: p for p in load_pages(*SETS)}
    outs = outputs(stage)
    # the cascade's words: per page, those P-scan leaves uncertain (PREREG, Scoring)
    unsure = {o["page_id"]: uncertain(pages[o["page_id"]], o["tokens"], *o["band"])
              for o in outs if o["arm"] == "P-scan" and "band" in o}  # fmt: skip
    rows = []
    for o in outs:
        page = pages[o["page_id"]]
        base = {k: v for k, v in o.items() if k not in ("tokens", "text", "probabilities")}
        base |= {"run_id": stage, "set": page["set"], "cluster": page["cluster"]}
        base["partial"] = partial  # the endpoints refuse a stage scored with --partial
        if "strict" in page:  # G2's bills introduced after the cutoff
            base["strict"] = page["strict"]
        if o.get("qa_id"):
            rows.append({**base, "answer": qa_outcome(o["qa_id"], o)})
        else:
            subsets = {"uncertain": unsure[page["page_id"]]} if page["page_id"] in unsure else None
            given = o["probabilities"]
            rows.append({**base, **score_page(page, o["tokens"], subsets=subsets,
                                              probabilities=given)})  # fmt: skip
    write_jsonl(RUNS / stage / "scores.jsonl", rows)
    return rows


def qa_outcome(qa_id: str, response: dict) -> str:
    """Whether the answer gives the live value, the struck one, both or neither."""
    if response["status"] != "ok":
        return "failed"
    item = _qa_items()[qa_id]
    said = " " + " ".join(normalize(t)[0] for t in response["text"].split()) + " "

    def gives(value: str) -> bool:
        return " " + " ".join(normalize(t)[0] for t in value.split()) + " " in said

    live, struck = gives(item["live"]), gives(item["struck"])
    return "both" if live and struck else "live" if live else "struck" if struck else "neither"


# ------------------------------------------------------------------------------------ commands


def register(sub) -> None:
    p = sub.add_parser("harness", help="dry-run, submit, collect, status and score a stage")
    cmd = p.add_subparsers(required=True, metavar="action")
    d = cmd.add_parser("dry-run", help="price the pending requests")
    d.add_argument("stage", nargs="+")
    d.add_argument("--smoke", action="store_true", help="price from the smoke test, output doubled")
    d.set_defaults(func=lambda a: dry_run(a.stage, a.smoke))
    s = cmd.add_parser("submit", help="send the pending requests")
    s.add_argument("stage")
    s.add_argument("--model", nargs="+")
    s.add_argument("--workers", type=int, default=8, help="concurrent requests, unbatched models")
    s.set_defaults(
        func=lambda a: print(f"{submit(a.stage, a.model, a.workers)} requests submitted")
    )
    c = cmd.add_parser("collect", help="read finished batches")
    c.add_argument("stage")
    c.set_defaults(func=lambda a: print(f"{collect(a.stage)} batches collected"))
    t = cmd.add_parser("status", help="final, pending and in-batch requests per model")
    t.add_argument("stage")
    t.set_defaults(func=lambda a: [print(f"{k:<18} {v}") for k, v in status(a.stage).items()])
    r = cmd.add_parser("score", help="score the final answers and the free arms")
    r.add_argument("stage")
    r.add_argument("--partial", action="store_true", help="score an incomplete stage as it stands")
    r.set_defaults(
        func=lambda a: print(f"{len(score(a.stage, a.partial))} scores -> {RUNS / a.stage}")
    )
