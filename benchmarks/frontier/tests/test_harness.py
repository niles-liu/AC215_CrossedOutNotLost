"""The harness against the fake provider (PREREG.md, stage B1 step 9): caching, the model-ID
check, resubmission, batches, shared answers, the dry run and the free arms' cost."""

import math

import pytest

from bench import harness, plans, report
from bench.providers import Part, PartialBatch, Reply, fake

PAGE = "G0.dev-000.p0"


@pytest.fixture
def run(tmp_path, monkeypatch):
    """A one-page stage on one fake model; returns a function setting the model's options."""
    fake.reset()
    model = {"provider": "fake", "id": "fake-1", "expect": "fake-1", "role": "flagship",
             "batch": False}  # fmt: skip
    prices = {"fake": {"input": 2.0, "output": 10.0, "batch": 0.5, "flex": 0.5}}
    cfg = {"models": {"fake": model}, "prices": prices, "budget": {"cap_usd": 1.0}}
    rungs = {"cells": [plans.Cell("fake", "R0", "C2")]}
    monkeypatch.setattr(harness, "RUNS", tmp_path)
    monkeypatch.setattr(harness, "config", cfg.__getitem__)
    monkeypatch.setattr(harness, "_run_meta", lambda: {"commit": "test"})
    monkeypatch.setattr(harness.render, "manifest", lambda: {})
    monkeypatch.setattr(harness.render, "require_current", lambda pages: None)
    monkeypatch.setattr(harness.arms, "cached", lambda path=None: {})
    words = [{"text": "page", "struck": [], "masked": False, "furniture": False}]
    page = {"page_id": PAGE, "set": "G0", "split": "dev", "cluster": PAGE, "words": words}
    monkeypatch.setattr(harness, "load_pages", lambda *sets, split=None: [page])
    monkeypatch.setattr(harness.plans, "items",
                        lambda stage: [plans.Item(c, PAGE) for c in rungs["cells"]])  # fmt: skip
    monkeypatch.setattr(harness, "_prompt",
                        lambda m, item: (None, (Part("text", text=f"{item.cell.rung} page"),)))  # fmt: skip

    def configure(cells=None, **options):
        model.update(options)
        if cells:
            rungs["cells"] = cells
        return model

    return configure


def responses(stage="pilot"):
    return harness.attempts(stage)


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch):
    monkeypatch.setattr(harness, "BACKOFF_S", 0.0)


def test_a_rerun_never_calls_the_api(run):
    run()
    assert harness.submit("pilot") == 1
    assert harness.submit("pilot") == 0
    assert len(fake.CALLS) == 1
    (atts,) = responses().values()
    assert atts[0]["status"] == "ok" and atts[0]["reported_model"] == "fake-1"


def test_request_errors_are_resubmitted_three_times(run):
    run(fail_times=2)
    harness.submit("pilot")
    (atts,) = responses().values()
    assert [a["status"] for a in atts] == ["request_error", "request_error", "ok"]


def test_a_fourth_request_error_is_final(run):
    run(fail_times=4)
    harness.submit("pilot")
    (atts,) = responses().values()
    assert len(atts) == harness.MAX_ATTEMPTS and harness.is_final(atts)
    assert harness.submit("pilot") == 0 and len(fake.CALLS) == harness.MAX_ATTEMPTS
    (row,) = harness.score("pilot", partial=True)  # partial: the fixture runs no free arms
    assert row["failed"] and row["status"] == "request_error"


def test_a_rate_limit_is_not_an_attempt_and_waits_for_the_next_run(run):
    run(fail_times=99, fail_error="RateLimitError: 429 too many requests")
    harness.submit("pilot")
    (atts,) = responses().values()
    assert len(atts) == harness.MAX_TRANSIENT + 1 and {a["status"] for a in atts} == {"transient"}
    assert not harness.is_final(atts)  # still pending once the limit lifts
    run(fail_times=0)
    fake.reset()
    assert harness.submit("pilot") == 1 and responses()[atts[0]["custom_id"]][-1]["status"] == "ok"


def test_errors_in_a_row_stop_only_the_failing_model(run, monkeypatch):
    cells = [plans.Cell("fake", f"R{i}", "C2") for i in range(4)]
    run(cells=cells, fail_times=99, fail_error="RateLimitError: 429")
    monkeypatch.setattr(harness, "TRIP", 3)
    with pytest.raises(harness.ProviderDown):
        harness.submit("pilot", workers=1)
    assert sum(len(a) for a in responses().values()) == 3
    assert all(not harness.is_final(a) for a in responses().values())


def test_a_failing_model_leaves_the_others_sending(run, monkeypatch):
    cells = [plans.Cell(m, f"R{i}", "C2") for m in ("fake", "good") for i in range(3)]
    run(cells=cells, fail_times=99, fail_error="APIConnectionError: down")
    harness.config("models")["good"] = {"provider": "fake", "id": "good-1", "expect": "good-1",
                                        "role": "ladder", "batch": False}  # fmt: skip
    monkeypatch.setattr(harness, "TRIP", 2)
    with pytest.raises(harness.ProviderDown, match="fake"):
        harness.submit("pilot", workers=1)
    done = [a[-1]["status"] for a in responses().values() if a[-1]["model"] == "good"]
    assert done == ["ok"] * 3


@pytest.mark.parametrize("error", [
    "BadRequestError: Error code: 400 - {'error': {'type': 'invalid_request_error', 'message': "
    "'You have reached your specified API usage limits. You will regain access on 2026-11-01'}}",
    "RateLimitError: Error code: 429 - {'error': {'code': 'insufficient_quota'}}",
    "ClientError: 429 RESOURCE_EXHAUSTED. {'error': {'status': 'RESOURCE_EXHAUSTED'}}",
    "PermissionDeniedError: Error code: 403 - your team has no credits left",
    "AuthenticationError: Error code: 401 - invalid api key",
])  # fmt: skip
def test_provider_limits_and_keys_leave_a_request_pending(error):
    assert harness.TRANSIENT.search(error)


@pytest.mark.parametrize(
    "error",
    [
        "APIConnectionError: Connection error.",
        "BadRequestError: Error code: 400 - the image is too large",
    ],
)
def test_other_errors_count_as_attempts(error):
    assert not harness.TRANSIENT.search(error)


def test_a_blocked_prompt_reporting_no_usage_costs_nothing(run):
    model, meta = run(), {"custom_id": "c", "model": "fake", "rung": "R0"}
    assert harness.record("pilot", model, Reply("c", "refusal"), meta, 1)["cost_usd"] == 0.0
    assert harness.record("pilot", model, Reply("c", "request_error"), meta, 1)["cost_usd"] is None


def test_a_batch_failing_part_way_is_collected_not_sent_again(run):
    run(cells=[plans.Cell("fake", f"R{i}", "C2") for i in range(3)], batch=True,
        fail_batch_after=1)  # fmt: skip
    with pytest.raises(PartialBatch):
        harness.submit("pilot")
    (batch,) = harness.open_batches("pilot")
    assert len(batch["custom_ids"]) == 1
    run(fail_batch_after=99)
    assert harness.submit("pilot") == 2  # the two the first batch never took
    assert harness.collect("pilot") == 2 and len(fake.CALLS) == 3


def test_the_status_reported_is_what_the_scorer_reads_now(run):
    run(fake_text="** --- **")  # markup alone: recorded as an answer, read as nothing
    harness.submit("pilot")
    (atts,) = responses().values()
    assert atts[-1]["status"] == "ok"
    (row,) = harness.score("pilot", partial=True)
    assert row["status"] == "parse_error" and row["failed"]


def test_a_model_id_mismatch_stops_the_stage_until_resolved(run):
    run(reported_model="fake-2")
    with pytest.raises(harness.ModelMismatch):
        harness.submit("pilot")
    (atts,) = responses().values()
    assert atts[-1]["status"] == "model_mismatch"
    for again in (lambda: harness.submit("pilot"), lambda: harness.score("pilot")):
        with pytest.raises(harness.ModelMismatch):
            again()
    assert len(fake.CALLS) == 1
    run(expect="fake-2")  # re-pinned to what was served: the billed answer counts, unsent again
    assert harness.submit("pilot") == 0 and len(fake.CALLS) == 1
    assert responses()[atts[0]["custom_id"]][-1]["status"] == "ok"
    (row,) = harness.score("pilot", partial=True)
    assert row["status"] == "ok" and not row["failed"]


def test_a_refusal_naming_no_model_is_not_a_mismatch(run):
    run(status="refusal", reported_model=None)
    harness.submit("pilot")
    (atts,) = responses().values()
    assert atts[-1]["status"] == "refusal"


def test_an_unpinned_model_is_refused_outside_the_smoke_test(run):
    run(expect="TBD (B1)")
    with pytest.raises(ValueError, match="no pinned model ID"):
        harness.submit("pilot")
    assert harness.submit("smoke") == 1


def test_a_json_answer_that_fails_to_parse_is_final(run):
    run(cells=[plans.Cell("fake", "R4", "C2")], fake_text="not json")
    harness.submit("pilot")
    (atts,) = responses().values()
    assert atts[-1]["status"] == "parse_error" and len(fake.CALLS) == 1
    (row,) = harness.score("pilot", partial=True)
    assert row["failed"] and row["live_absent"] == 1  # worst case


@pytest.mark.parametrize("status", ["length", "refusal"])
def test_an_output_limit_stop_or_a_refusal_scores_worst_case(run, status):
    run(status=status)
    harness.submit("pilot")
    (row,) = harness.score("pilot", partial=True)
    assert row["failed"] and row["status"] == status and row["live_absent"] == 1


def test_an_empty_answer_is_a_final_failure(run):
    run(fake_text="  ")
    harness.submit("pilot")
    (atts,) = responses().values()
    assert atts[-1]["status"] == "parse_error"
    (row,) = harness.score("pilot", partial=True)
    assert row["failed"]


def test_batches_are_submitted_then_collected_once(run):
    run(batch=True)
    harness.submit("pilot")
    assert not responses() and len(harness.open_batches("pilot")) == 1
    assert harness.submit("pilot") == 0  # in flight, not pending
    assert harness.collect("pilot") == 1
    assert not harness.open_batches("pilot")
    (atts,) = responses().values()
    assert atts[0]["batch_id"].startswith("fake-batch-") and atts[0]["mode"] == "batch"
    assert harness.submit("pilot") == 0 and len(fake.CALLS) == 1


def test_a_collect_rerun_after_a_crash_records_nothing_twice(run, tmp_path):
    run(batch=True)
    harness.submit("pilot")
    (batch,) = harness.open_batches("pilot")
    harness.collect("pilot")
    # the crash: replies recorded, the batch never marked collected
    lines = (tmp_path / "pilot" / "batches.jsonl").read_text(encoding="utf-8").splitlines()
    (tmp_path / "pilot" / "batches.jsonl").write_text(lines[0] + "\n", encoding="utf-8")
    assert harness.collect("pilot") == 1
    (atts,) = responses().values()
    assert len(atts) == 1


def test_batches_split_by_size(run, monkeypatch):
    cells = [plans.Cell("fake", f"R{i}", "C2") for i in range(4)]
    run(cells=cells, batch=True)
    monkeypatch.setattr(harness, "BATCH_REQUESTS", 3)
    harness.submit("pilot")
    assert sorted(len(b["custom_ids"]) for b in harness.open_batches("pilot")) == [1, 3]


def test_a_held_lock_refuses_a_second_run(run, tmp_path):
    run()
    (tmp_path / "pilot").mkdir()
    (tmp_path / "pilot" / ".lock").write_text("123")
    (tmp_path / ".shared.lock").write_text("123")  # the repeats and the ablation share one lock
    for stage in ("pilot", "repeats", "ablation"):
        with pytest.raises(RuntimeError, match="another run"):
            harness.submit(stage)
    assert not fake.CALLS


def test_batch_cost_takes_the_batch_price(run):
    run(batch=True)
    harness.submit("pilot")
    harness.collect("pilot")
    (atts,) = responses().values()
    inp, out = harness.tokens(atts[0]["usage"])
    assert atts[0]["cost_usd"] == pytest.approx((inp * 2.0 + out * 10.0) / 1e6 * 0.5)


def test_flex_is_billed_at_the_tier_served_and_timed_only_in_the_latency_sample(run):
    run(service_tier="flex")
    harness.submit("pilot")
    harness.submit("latency")  # one call at a time, at the standard tier
    (flex,) = responses("pilot").values()
    (timed,) = responses("latency").values()
    assert flex[0]["mode"] == "flex" and flex[0]["settings"]["service_tier"] == "flex"
    assert timed[0]["mode"] == "sequential" and "service_tier" not in timed[0]["settings"]
    inp, out = harness.tokens(flex[0]["usage"])
    assert flex[0]["cost_usd"] == pytest.approx((inp * 2.0 + out * 10.0) / 1e6 * 0.5)
    assert timed[0]["cost_usd"] == pytest.approx(2 * flex[0]["cost_usd"])
    run(cells=[plans.Cell("fake", "R0", "C2"), plans.Cell("fake", "R1", "C2")])
    assert harness.dry_run(["pilot"]) == pytest.approx(flex[0]["cost_usd"])  # R1, at Flex
    (row,) = harness.score("pilot", partial=True)
    assert row["latency_s"] is None  # Flex's queueing is not latency
    (row,) = harness.score("latency", partial=True)
    assert row["latency_s"] == 0.0


def test_dry_run_prices_pending_requests_from_usage_seen(run):
    run(cells=[plans.Cell("fake", "R0", "C2")])
    harness.submit("smoke")  # the usage the dry run prices from
    run(cells=[plans.Cell("fake", "R0", "C2"), plans.Cell("fake", "R1", "C2")])
    (atts,) = responses("smoke").values()
    inp, out = harness.tokens(atts[0]["usage"])
    one = (inp * 2.0 + out * 10.0) / 1e6
    assert harness.dry_run(["pilot"]) == pytest.approx(2 * one)  # R1 priced from R0's output
    assert harness.dry_run(["pilot"], smoke=True) == pytest.approx(
        2 * (inp * 2.0 + 2 * out * 10.0) / 1e6
    )


def test_dry_run_refuses_an_unpriced_model(run, monkeypatch):
    run()
    harness.submit("smoke")
    monkeypatch.setattr(harness, "price", lambda model: None)
    with pytest.raises(ValueError, match="can't price"):
        harness.dry_run(["pilot"])


def test_dry_run_charges_searches_to_pdf_requests_alone(run, monkeypatch):
    run(cells=[plans.Cell("fake", "R0", "C1"), plans.Cell("fake", "R0", "C2")])
    harness.config("prices")["fake"]["per_search"] = 0.005
    monkeypatch.setattr(harness, "searches", lambda usage: 4)  # as xAI's PDF route reports

    def prompt(model, item):
        part = Part("pdf", path="p.pdf", sha256="x") if item.cell.input == "C1" else Part("text")
        return None, (part,)

    monkeypatch.setattr(harness, "_prompt", prompt)
    harness.submit("smoke")
    seen = [harness.tokens(a[0]["usage"]) for a in responses("smoke").values()]
    tokens_usd = sum((i * 2.0 + o * 10.0) / 1e6 for i, o in seen)
    assert harness.dry_run(["pilot"]) == pytest.approx(tokens_usd + 4 * 0.005)  # C1's searches


def test_dry_run_counts_what_is_spent_against_the_cap(run):
    run()
    harness.submit("smoke")
    harness.config("budget")["cap_usd"] = harness.spent()  # nothing more fits
    with pytest.raises(ValueError, match="passes the"):
        harness.dry_run(["pilot"])


def test_a_free_arm_bills_the_cost_pass_and_reports_the_latency_pass(run, monkeypatch):
    run()
    cost = {"words": [["page", []]], "cpu_s": 1.8, "wall_s": 40.0, "pass": "cost"}
    timed = {"cpu_s": 9.0, "wall_s": 0.5, "pass": "latency"}
    monkeypatch.setattr(harness.arms, "cached", lambda path=None: {
        ("P-native", PAGE): timed if path == harness.arms.LATENCY else cost})  # fmt: skip
    (row,) = harness.score("pilot", partial=True)  # no vCPU price yet: unknown, never $0
    assert not row["priced"] and math.isnan(report.metrics([row])["usd_per_1000"])
    harness.config("prices")["cpu"] = {"usd_per_vcpu_hour": 0.04}
    (row,) = harness.score("pilot", partial=True)
    m = report.metrics([row])
    assert m["usd_per_1000"] == pytest.approx(1000 * 1.8 * 0.04 / 3600) and m["s_per_page"] == 0.5
    del cost["pass"]  # timed before the cost pass pinned onnxruntime: never billed
    (row,) = harness.score("pilot", partial=True)
    assert not row["priced"]


def test_tokens_from_every_provider_shape():
    assert harness.tokens({"input_tokens": 10, "output_tokens": 5}) == (10, 5)
    assert harness.tokens({"input_tokens": 10, "output_tokens": 5, "total_tokens": 18}) == (10, 8)
    assert harness.tokens({"promptTokenCount": 10, "totalTokenCount": 25}) == (10, 15)
    assert harness.tokens(
        {"promptTokenCount": 10, "candidatesTokenCount": 3, "thoughtsTokenCount": 4}
    ) == (10, 7)
    assert harness.tokens({"prompt_tokens": 10, "total_tokens": 30, "completion_tokens": 12}) == (
        10,
        20,
    )
    assert harness.tokens(
        {"input_tokens": 3, "cache_read_input_tokens": 4, "output_tokens": 1}
    ) == (7, 1)


def test_stale_inputs_are_refused_before_anything_is_sent(run, monkeypatch):
    run()

    def stale(pages):
        raise ValueError(f"{len(pages)} pages' inputs are missing or stale")

    monkeypatch.setattr(harness.render, "require_current", stale)
    with pytest.raises(ValueError, match="stale"):
        harness.submit("pilot")
    assert not fake.CALLS


def test_the_ablation_reads_the_repeats_answers_to_identical_requests(run):
    run()
    assert harness.submit("repeats") == 1
    assert harness.submit("ablation") == 0 and len(fake.CALLS) == 1  # the repeats' answer stands
    assert harness.status("ablation") == {"fake": {"ok, from repeats": 1}}
    (row,) = harness.score("ablation", partial=True)
    assert row["reused_from"] == "repeats" and row["cost_usd"] == harness.spent() > 0
    for stage in ("pilot", "ladder", "canary-1", "latency", "smoke"):  # each sends its own
        assert harness.submit(stage) == 1
    assert len(fake.CALLS) == 6


def test_a_request_in_the_other_stages_batch_waits_for_it(run):
    run(batch=True)
    harness.submit("repeats")
    assert harness.submit("ablation") == 0
    assert harness.status("ablation") == {"fake": {"in batch (repeats)": 1}}
    harness.collect("repeats")
    assert harness.submit("ablation") == 0 and len(fake.CALLS) == 1


def test_dry_run_prices_a_shared_request_once(run):
    run()
    harness.submit("smoke")
    (atts,) = responses("smoke").values()
    inp, out = harness.tokens(atts[0]["usage"])
    one = (inp * 2.0 + out * 10.0) / 1e6
    assert harness.dry_run(["repeats", "ablation"]) == pytest.approx(one)
    assert harness.dry_run(["pilot", "ladder"]) == pytest.approx(2 * one)


def test_a_shared_answer_comes_only_from_the_model_now_pinned(run):
    run()
    harness.submit("repeats")  # answered by fake-1
    run(expect="fake-2")  # the provider moved on, and the pin with it
    assert harness.submit("ablation") == 1  # fake-1's answer is not borrowed
    (row,) = harness.score("ablation", partial=True)
    assert "reused_from" not in row


def test_either_sharing_stage_sends_both_stages_requests_together(run, monkeypatch):
    run()
    high = plans.Cell("fake", "R0", "C2", repeat=1)
    cells = {"repeats": [high], "ablation": [high, plans.Cell("fake", "R0", "C2", effort="low")]}
    monkeypatch.setattr(harness.plans, "items",
                        lambda stage: [plans.Item(c, PAGE) for c in cells.get(stage, [high])])  # fmt: skip
    harness.submit("smoke")  # usage for the dry run to price from
    assert harness.dry_run(["repeats"]) == harness.dry_run(["repeats", "ablation"]) > 0
    assert harness.submit("repeats") == 2 and harness.submit("ablation") == 0
    assert harness.status("ablation") == {"fake": {"ok, from repeats": 2}}


def test_after_a_re_pin_the_sharing_stages_answer_again_from_the_model_now_pinned(run):
    run(cells=[plans.Cell("fake", "R0", "C2", repeat=1),
               plans.Cell("fake", "R0", "C2", effort="low")])  # fmt: skip
    assert harness.submit("ablation") == 2 and harness.submit("pilot") == 2  # fake-1 answers
    run(expect="fake-2")  # the provider moved on, and the pin with it
    assert harness.submit("ablation") == 2  # its own answers from fake-1 no longer count either
    assert all(a[-1]["reported_model"] == "fake-2" for a in responses("ablation").values())
    assert harness.submit("pilot") == 0  # a stage sharing nothing keeps them


def test_errors_naming_a_model_still_count_toward_the_limit_in_the_sharing_stages(run):
    run(fail_times=99, fail_model="some-version")  # Vertex names a model on a failed answer
    for _ in range(3):
        harness.submit("repeats")
    assert len(fake.CALLS) == harness.MAX_ATTEMPTS and harness.submit("repeats") == 0


def test_a_refusal_naming_no_model_is_sent_again_after_a_re_pin(run):
    run(status="refusal", reported_model=None)  # Azure's content filter names none
    assert harness.submit("repeats") == 1
    assert harness.submit("repeats") == 0  # final while its pin holds
    run(expect="fake-2")
    assert harness.submit("ablation") == 1  # sent under fake-1: sent again


def test_either_sharing_stage_collects_the_others_batches(run):
    run(batch=True)
    harness.submit("repeats")
    assert harness.collect("ablation") == 1  # the batch the repeats sent
    assert harness.status("ablation") == {"fake": {"ok, from repeats": 1}}
    assert harness.collect("repeats") == 0  # read once


def test_a_promotional_price_stops_sending_once_past(run, monkeypatch):
    run()
    harness.config("prices")["fake"]["until"] = "2000-01-01"
    for call in (lambda: harness.submit("pilot"), lambda: harness.dry_run(["pilot"])):
        with pytest.raises(ValueError, match="expired for fake"):
            call()
    assert not fake.CALLS


def test_a_requests_attempts_in_both_sharing_stages_count_toward_its_limit(run, monkeypatch):
    run(fail_times=99, fail_error="APIConnectionError: down")
    monkeypatch.setattr(harness, "TRIP", 3)  # the repeats stop after three errors in a row
    with pytest.raises(harness.ProviderDown):
        harness.submit("repeats")
    assert harness.submit("ablation") == 1 and len(fake.CALLS) == 4  # one attempt was left
    (atts,) = responses("ablation").values()
    assert atts[0]["attempt"] == 4
    assert harness.submit("repeats") == 0  # four attempts in all: a final failure
    (row,) = harness.score("repeats", partial=True)
    assert row["failed"] and row["status"] == "request_error" and row["reused_from"] == "ablation"


def test_a_mismatch_in_one_sharing_stage_stops_the_other(run):
    run(reported_model="fake-2")
    with pytest.raises(harness.ModelMismatch):
        harness.submit("repeats")
    calls = (lambda: harness.submit("ablation"), lambda: harness.score("ablation", partial=True))
    for again in calls:
        with pytest.raises(harness.ModelMismatch, match=r"\(in repeats\)"):
            again()
    assert len(fake.CALLS) == 1


def test_the_words_p_scan_leaves_uncertain_reach_every_arms_score(run, monkeypatch):
    run(fake_text="page")
    pscan = {"words": [["page", []]], "cnn_prob": [0.5], "cpu_s": 1.0, "pass": "cost",
             "package": {"model_meta": {"p_lo": 0.15, "p_hi": 0.85}}}  # fmt: skip
    monkeypatch.setattr(harness.arms, "cached", lambda path=None: {
        ("P-scan", PAGE): pscan} if path is None else {})  # fmt: skip
    harness.submit("pilot")
    model, free = harness.score("pilot", partial=True)
    assert free["band"] == [0.15, 0.85] and free["probs"] == [[0, 0, 0.5]]
    for row in (model, free):
        assert row["subsets"] == {"uncertain": {"live": 1, "live_live": 1}}
    pscan["cnn_prob"] = [0.85]  # decided: P-scan marks a word at p_hi
    model, _ = harness.score("pilot", partial=True)
    assert model["subsets"] == {"uncertain": {}}
