"""Budgeted on-policy Inkling replay experiment. Run on the dedicated worker."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import statistics
import sys
import time

import numpy as np
import tinker
from tinker import types

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "harvest"))
from collect import dump, load, v3
from evaluate import pack, rows, seed_for
from native import END, SMALL, STOP, parse, request, tokens
from reward import evaluate, isolate_replay

OUT = HERE / "results"
ATTEMPTS = OUT / "ledger.json"
CAP = 10.0
FIXED_RESERVE = .35
MAX_TOKENS = 1024
LR = dict(learning_rate=4e-5, beta1=.9, beta2=.95, eps=1e-8,
          weight_decay=0, grad_clip_norm=1.0)
PREFLIGHT = ("pluggy-r003", "pluggy-r004", "iniconfig-r007", "pathspec-r009",
             "more-itertools-native-03", "humanize-native-11", "itsdangerous-r011",
             "humanize-native-01", "click-native-07", "prettytable-native-02",
             "iniconfig-r006", "dotenv-r012", "iniconfig-r013", "itsdangerous-r018",
             "cachetools-r011", "click-native-06", "tomli-w-r008", "pluggy-r038")
DEV = ("more-itertools-native-04", "pathspec-r014", "packaging-r025",
       "iniconfig-r010", "more-itertools-native-02", "prettytable-native-04")
TTL = 14 * 24 * 3600
TIMEOUT = 200
THINKING = 200008
PREFLIGHT_DRAWS, EVAL_DRAWS, TRAIN_DRAWS = 4, 2, 8


class Ledger:
    def __init__(self):
        self.entries = load(ATTEMPTS) if ATTEMPTS.exists() else {}

    def total(self):
        return sum(item.get("settled", item["reservation"]) for item in self.entries.values())

    def reserve(self, key, cost, future_cost=0):
        if key in self.entries:
            raise RuntimeError(f"Duplicate paid phase {key}")
        if self.total() + cost + future_cost + FIXED_RESERVE > CAP:
            raise RuntimeError(f"Budget cannot admit {key}")
        self.entries[key] = {"reservation": cost, "when": time.time()}
        dump(ATTEMPTS, self.entries)

    def settle(self, key, cost):
        self.entries[key]["settled"] = cost
        dump(ATTEMPTS, self.entries)


def usage(n, k=0, generated=MAX_TOKENS):
    return ((n-k)*.30 + k*.03 + generated) / 1e6


def ceiling(states, draws):
    return sum(usage(len(p)) for _, _, p, _ in states) * draws


def train_ceiling(states):
    return sum(len(p) + MAX_TOKENS - 1 for _, _, p, _ in states) * TRAIN_DRAWS * 1.50e-6


def content_text(content):
    if isinstance(content, str):
        return (content,)
    return tuple(part.get("text", "") for part in (content or []))


def prepare(ids, index, frozen):
    states = []
    for key in ids:
        case = index[key]
        req = request(case)
        if not any(any(frozen.strip() in value for value in content_text(m.get("content")))
                   for m in req["messages"] if m["role"] == "system"):
            raise ValueError(f"Frozen V3 text not found in {key}")
        prefix, parser = tokens(req)
        if len(prefix) + MAX_TOKENS > 65536:
            raise ValueError(f"Context limit exceeded for {key}")
        states.append((case, req, prefix, parser))
    return states


def reasoning_count(seq):
    # Native Inkling thinking and end_message delimiters.
    thinking = False
    count = 0
    for token in seq:
        if token == END:
            thinking = False
        elif thinking:
            count += 1
        elif token == THINKING:
            thinking = True
    return count


def score(state, sample):
    case, req, _, parser = state
    raw = list(sample.sequences[0].tokens)
    error = None
    try:
        calls, reason, visible = parse(parser, raw)
    except (RuntimeError, ValueError, TypeError, KeyError, AttributeError) as exc:
        error = str(exc)[:300]
        calls, reason, visible = [], [], []
    seq = sample.sequences[0]
    judged = evaluate(case, req, calls, reason, visible, seq.stop_reason == "stop" and error is None)
    return dict(action_calls=calls, reasoning_text=reason, visible=visible, parse_error=error,
                stop_reason=seq.stop_reason, **judged)


def phase(ledger, key, client, states, draws, seed_phase, future_cost=0):
    ledger.reserve(key, ceiling(states, draws), future_cost)
    jobs = [(state, draw) for state in states for draw in range(draws)]
    inputs = {case["id"]: prefix for case, _, prefix, _ in states}
    pack(OUT / key / "input-tokens.json.gz", inputs)
    def sample_job(job):
        state, draw = job
        case, _, prefix, _ = state
        seed = seed_for(case, seed_phase + draw)
        start = time.monotonic()
        params = types.SamplingParams(max_tokens=MAX_TOKENS, temperature=.7, seed=seed, stop=[STOP])
        sample = client.sample(types.ModelInput.from_ints(prefix), num_samples=1,
                               sampling_params=params).result(timeout=TIMEOUT)
        seconds = time.monotonic() - start
        seq = sample.sequences[0]
        cached = sample.prompt_cache_hit_tokens
        n, k, generated = len(prefix), cached or 0, len(seq.tokens)
        count = reasoning_count(seq.tokens)
        record = dict(id=case["id"], category=case["category"], split=case["split"], draw=draw,
                      seed=seed, seconds=seconds, input=n, cached=cached, output=generated,
                      reasoning_tokens=count, other_tokens=generated-count, cost=usage(n, k, generated),
                      tokens=seq.tokens, logprobs=seq.logprobs, sequence_id=seq.sequence_id)
        file = OUT / key / f"{case['id']}-{draw}.json.gz"
        pack(file, record)
        record.update(score(state, sample))
        pack(file, record)
        return record

    with ThreadPoolExecutor(max_workers=4) as pool:
        result = list(pool.map(sample_job, jobs))
    ledger.settle(key, sum(r["cost"] for r in result))
    dump(OUT / key / "metrics.json", summarize(result))
    print(key, summarize(result), "metered", round(ledger.total(), 4), flush=True)
    return result


def summarize(records):
    metrics = ("reward", "coverage", "valid_batch", "native_multi", "homogeneous", "heterogeneous",
               "single_call_composition", "appropriate_stop", "premature_continue", "material_faults",
               "redundant", "uncredited", "reasoning_tokens", "other_tokens", "seconds")
    return dict(count=len(records),
                **{key: round(statistics.mean(r[key] for r in records), 6) for key in metrics})


def groups(state_list, records):
    for state in state_list:
        key = state[0]["id"]
        yield state, [r for r in records if r["id"] == key]


def review(states):
    result = []
    for case, req, prefix, _ in states:
        reference = evaluate(case, req, case["reviewed_target"], [], ["Done."], True)
        empty = evaluate(case, req, [], [], ["Done."], True)
        result.append(dict(id=case["id"], category=case["category"], repository=case["repository"],
                           input=len(prefix), reference=reference, empty=empty))
    dump(OUT / "reward-review.json", result)
    return result


def datum(prefix, rollout, advantage):
    sampled = rollout["tokens"]
    logprobs, sid = rollout["logprobs"], rollout["sequence_id"]
    if not sid or not logprobs or len(logprobs) != len(sampled):
        raise RuntimeError("StableReinforce requires recorded provenance and sampled log probabilities")
    n = len(prefix)
    tensor = types.TensorData.from_numpy
    inputs = dict(target_tokens=tensor(np.array([0]*(n-1) + sampled, dtype=np.int32)),
                  logprobs=tensor(np.array([0.]*(n-1) + logprobs, dtype=np.float32)),
                  advantages=tensor(np.array([0.]*(n-1) + [advantage]*len(sampled), dtype=np.float32)))
    model_spans = [types.PromptProvenanceSpan(sequence_id=sid, length=n)]
    if len(sampled) > 1:
        model_spans.append(types.SampledProvenanceSpan(sequence_id=sid, length=len(sampled)-1))
    return types.Datum(model_input=tinker.ModelInput.from_ints(prefix + sampled[:-1]),
                       loss_fn_inputs=inputs).with_provenance(
        model_input=model_spans,
        loss_fn_inputs=[types.PromptProvenanceSpan(sequence_id=sid, offset=1, length=n-1),
                        types.SampledProvenanceSpan(sequence_id=sid, length=len(sampled))])


def save(train, step):
    state = train.save_state(f"rl-step-{step}", ttl_seconds=TTL).result(timeout=TIMEOUT)
    sampler = train.save_weights_for_sampler(f"rl-step-{step}", ttl_seconds=TTL).result(timeout=TIMEOUT)
    dump(OUT / f"checkpoint-{step}.json", dict(state=state.path, sampler=sampler.path))
    return sampler.path


def update_plan(pool, offset):
    ordered = pool[offset % len(pool):] + pool[:offset % len(pool)]
    selected = []
    repos = set()
    for state in ordered:
        repo = state[0]["repository"]
        if repo not in repos:
            selected.append(state)
            repos.add(repo)
        if len(selected) == 4:
            return selected
    raise RuntimeError("Fewer than four exploratory repositories")


def billing(svc):
    now = datetime.now(timezone.utc)
    report = svc.create_admin_client().get_billing_usage(
        (now - timedelta(hours=3)).replace(minute=0, second=0, microsecond=0), now
    ).result(timeout=45)
    dump(OUT / "billing-account-window.json", report.model_dump(mode="json"))


def run(args):
    isolate_replay()
    frozen = v3()
    ds = rows()
    index = {c["id"]: c for c in ds}
    dev = prepare(DEV, index, frozen)
    held = prepare([c["id"] for c in ds if c["split"] == "held-out"], index, frozen)
    candidates = prepare(PREFLIGHT, index, frozen)
    assert len(ds) == 94 and len(held) == 25 and all(s[0]["split"] == "development" for s in dev+candidates)
    assert not set(DEV).intersection(PREFLIGHT)
    assert not {s[0]["repository"] for s in held}.intersection(s[0]["repository"] for s in dev+candidates)
    eval_reserve = ceiling(held + dev, EVAL_DRAWS)
    base_ceiling = eval_reserve + ceiling(candidates, PREFLIGHT_DRAWS)
    print("Cold-cache ceilings", dict(preflight_and_baseline=base_ceiling,
                                    final=eval_reserve, per_update=sum(
                                        sorted([usage(len(p)) * TRAIN_DRAWS +
                                                (len(p)+MAX_TOKENS-1)*TRAIN_DRAWS*1.50e-6
                                                for _, _, p, _ in candidates])[-4:])), flush=True)
    audit = review(candidates + dev + held)
    viable = {r["id"] for r in audit if r["reference"]["reward"] >= .7}
    candidates = [s for s in candidates if s[0]["id"] in viable]
    if args.mode == "audit":
        return
    ledger = Ledger()
    svc = tinker.ServiceClient(user_metadata={"experiment": "inkling-execution-rl-pilot"})
    if args.mode == "billing":
        billing(svc)
        return
    base = svc.create_sampling_client(base_model=SMALL).result(timeout=TIMEOUT)
    if args.mode in ("preflight", "all"):
        pre = phase(ledger, "preflight", base, candidates, PREFLIGHT_DRAWS, 10000, 2*eval_reserve)
    else:
        from environment import unpack
        pre = [unpack(f) for f in (OUT / "preflight").glob("*-*.json.gz") if f.name != "input-tokens.json.gz"]
    varying, detail = [], []
    for state, rr in groups(candidates, pre):
        if len(rr) != PREFLIGHT_DRAWS:
            raise RuntimeError(f"Incomplete preflight for {state[0]['id']}")
        rewards = [r["reward"] for r in rr]
        unique = len({tuple(r["tokens"]) for r in rr})
        vary = statistics.pvariance(rewards) > 0 and max(rewards) >= .5 and unique > 1
        detail.append(dict(id=state[0]["id"], category=state[0]["category"], context=len(state[2]),
                           rewards=rewards, unique=unique, eligible=vary))
        if vary:
            varying.append(state)
    varying.sort(key=lambda s: (s[0]["category"], len(s[2])))
    # Interleave categories instead of taking four similar tasks per update.
    categories = {}
    for state in varying:
        categories.setdefault(state[0]["category"], []).append(state)
    pool = []
    while any(categories.values()):
        for category in categories.values():
            if category:
                pool.append(category.pop(0))
    dump(OUT / "preflight-selection.json", detail)
    print("Nonflat native states", [s[0]["id"] for s in pool], flush=True)
    if args.mode == "preflight":
        return
    if len({s[0]["repository"] for s in pool}) < 4:
        raise RuntimeError("Fewer than four distinct repositories with useful native variation")
    config = dict(model=SMALL, max_context=65536, effort=.7, temperature=.7,
                  prompt_sha256=sha256(frozen.encode()).hexdigest(), loss_fn="stable_reinforce",
                  rank=16, train_attn=True, train_mlp=True, train_unembed=False,
                  adamw=LR, init_seed=18441, max_tokens=MAX_TOKENS, ttl_seconds=TTL,
                  rollout_group=TRAIN_DRAWS, states_per_update=4, evaluation_draws=EVAL_DRAWS,
                  cap=CAP, infrastructure_reserve=FIXED_RESERVE, final_eval_reserve=eval_reserve,
                  dev=DEV, held=[s[0]["id"] for s in held], pool=[s[0]["id"] for s in pool])
    dump(OUT / "config.json", config)
    if ledger.total() + 2*eval_reserve + train_ceiling(update_plan(pool, 0)) + ceiling(
            update_plan(pool, 0), TRAIN_DRAWS) + FIXED_RESERVE > CAP:
        raise RuntimeError("Budget cannot admit one update with matched evaluation")
    phase(ledger, "baseline", base, dev + held, EVAL_DRAWS, 90000, eval_reserve)
    train = svc.create_lora_training_client(SMALL, rank=16, seed=18441,
              train_attn=True, train_mlp=True, train_unembed=False).result(timeout=TIMEOUT)
    path = save(train, 0)
    step = 0
    stop = "reached update limit"
    for attempt in range(1, 9):
        states = update_plan(pool, (attempt-1)*3)
        cost = ceiling(states, TRAIN_DRAWS)
        train_max = train_ceiling(states)
        midpoint = ceiling(dev, EVAL_DRAWS) if step == 3 else 0
        if ledger.total()+cost+train_max+midpoint+eval_reserve+FIXED_RESERVE > CAP:
            stop = "next update would exceed budget with evaluation reserved"
            break
        policy = train.save_weights_and_get_sampling_client(record_stability_info=True).result(timeout=TIMEOUT)
        r = phase(ledger, f"rollout-{attempt}", policy, states, TRAIN_DRAWS,
                  20000 + 100*attempt, eval_reserve + train_max + midpoint)
        datums, report, train_tokens = [], [], 0
        for state, rr in groups(states, r):
            rewards = [s["reward"] for s in rr]
            avg = statistics.mean(rewards)
            variance = statistics.pvariance(rewards)
            report.append(dict(id=state[0]["id"], category=state[0]["category"], rewards=rewards,
                               variance=variance, advance=variance > 0, summary=summarize(rr)))
            if variance:
                for sample in rr:
                    if sample["tokens"]:
                        datums.append(datum(state[2], sample, sample["reward"]-avg))
                        train_tokens += len(state[2]) + len(sample["tokens"]) - 1
        event = dict(attempt=attempt, starting_step=step, groups=report,
                     nonflat_groups=sum(g["advance"] for g in report), training_datums=len(datums),
                     training_tokens=train_tokens, training_passes=0, optimizer_steps=0)
        progress = OUT / f"attempt-{attempt}.json"
        dump(progress, event)
        if event["nonflat_groups"] < 2:
            stop = "most sampled groups had zero relative advantage"
            break
        key = f"stable-reinforce-{attempt}"
        ledger.reserve(key, train_tokens*1.50e-6, eval_reserve+midpoint)
        forward = train.forward_backward(datums, loss_fn="stable_reinforce").result(timeout=TIMEOUT)
        event.update(training_passes=1, forward_metrics=forward.metrics)
        dump(progress, event)
        optim = train.optim_step(types.AdamParams(**LR)).result(timeout=TIMEOUT)
        step += 1
        event.update(optimizer_steps=1, step=step, optimizer_metrics=optim.metrics)
        dump(progress, event)
        print("Updated", step, event["nonflat_groups"], len(datums), optim.metrics, flush=True)
        if step == 4:
            path = save(train, step)
            sampler = svc.create_sampling_client(model_path=path).result(timeout=TIMEOUT)
            phase(ledger, "step-4-dev", sampler, dev, EVAL_DRAWS, 90000, eval_reserve)
    if step not in (0, 4):
        path = save(train, step)
    dump(OUT / "end.json", dict(step=step, early_stop=stop, checkpoint=path,
                                metered_and_reserved=ledger.total()))
    sampler = svc.create_sampling_client(model_path=path).result(timeout=TIMEOUT)
    phase(ledger, f"final-{step}", sampler, dev + held, EVAL_DRAWS, 90000)
    try:
        billing(svc)
    except Exception as error:
        print("Billing query failed:", type(error).__name__, str(error)[:250], flush=True)


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("mode", choices=("audit", "preflight", "train", "all", "billing"))
    run(args.parse_args())
