"""One-response, three-arm evaluation. No evaluator tool calls are executed."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
FEW_SHOT = HERE.parent
ROOT = HERE.parents[3]
EARLIER = ROOT / "inkling-audit/next-action-v3.1"
sys.path[:0] = [str(FEW_SHOT), str(EARLIER)]
import sample
from build import compose, system_text, V3

ARMS = ("v3", "a", "b")
PREFIXES = HERE / "prefixes"
SAMPLES = HERE / "samples"
DEMO_ROOTS = ("/examples/slate-routes", "/examples/handoff-clock", "/examples/preview-store", "/examples/tide-ingest")


def read(path):
    return json.loads(path.read_text())


def payload(case, variant):
    raw = gzip.decompress((PREFIXES / f"{case['case']}.{variant}.json.gz").read_bytes())
    return raw, sample.cost_bound(raw, json.loads(raw), "im")


def prepare():
    baseline = [c for c in read(EARLIER / "reviewed-targets.json") if c["source_arm"] == "im"]
    assert len(baseline) == 24 and len({c["case"] for c in baseline}) == 24
    fresh_path = HERE / "fresh-targets.json"
    fresh = read(fresh_path) if fresh_path.exists() else []
    native = read(FEW_SHOT / "variant-b-native.json")["history"]
    appendix = (FEW_SHOT / "variant-a-appendix.txt").read_text()
    anchors = read(FEW_SHOT / "validation.json")
    assert sha256(V3.read_bytes()).hexdigest() == anchors["frozen_v3_sha256"]
    PREFIXES.mkdir(exist_ok=True)
    manifests = {}
    for c in baseline + fresh:
        case = c["case"]
        source = (HERE / "fresh-captures" / case / "prefix.json.gz") if c in fresh else (
            EARLIER / "prefixes" / f"{case}.v3.json.gz"
        )
        raw = gzip.decompress(source.read_bytes())
        base = json.loads(raw)
        assert base["reasoning"]["effort"] == "medium" and base["provider"]["only"] == ["primeintellect/fp4"]
        assert system_text(base["messages"][0]).endswith(V3.read_text())
        assert base["messages"][1]["role"] == "user"
        assert not any(root in json.dumps(m) for m in base["messages"][1:] for root in DEMO_ROOTS)
        variants = {"v3": base, **{v: compose(base, v, native, appendix) for v in "ab"}}
        assert all({k: v for k, v in p.items() if k != "messages"} ==
                   {k: v for k, v in base.items() if k != "messages"} for p in variants.values())
        assert variants["a"]["messages"][1:] == base["messages"][1:]
        assert variants["b"]["messages"][1:1 + len(native)] == native
        assert variants["b"]["messages"][1 + len(native):] == base["messages"][1:]
        manifests[case] = {}
        for variant, body in variants.items():
            path = PREFIXES / f"{case}.{variant}.json.gz"
            data = raw if variant == "v3" else json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
            zipped = gzip.compress(data, compresslevel=3, mtime=0)
            if path.exists():
                assert gzip.decompress(path.read_bytes()) == data, f"Refusing to change {path}"
            else:
                path.write_bytes(zipped)
            manifests[case][variant] = sha256(data).hexdigest()
    sample.write(HERE / "prefix-integrity.json", manifests)
    return baseline, fresh


def scheduled(cases, prefix, seed):
    rng = random.Random(seed)
    rows = []
    for replicate in (1, 2):
        shuffle = cases.copy()
        rng.shuffle(shuffle)
        for c in shuffle:
            variants = list(ARMS)
            rng.shuffle(variants)
            rows += [(c, v, replicate) for v in variants]
    return [(f"{prefix}{i:03}", *row) for i, row in enumerate(rows, 1)]


def execute(indexed, budget, workers):
    prior = [read(p) for p in SAMPLES.glob("*/result.json")]
    spend = sample.Spend(budget, prior)
    sample.OUT = SAMPLES
    sample.payload = payload
    key = sample.load_key(sample.CREDENTIAL)
    # First request checks live native-message acceptance and still counts as a scheduled sample.
    if not prior:
        probe = next(r for r in indexed if r[1]["case"] == "textual-im-004" and r[2] == "b")
        sample.run(probe, spend, key)
        record = read(SAMPLES / probe[0] / "result.json")
        sample.write(HERE / "native-acceptance-preflight.json", {
            "sample": probe[0], "http_status": record["http_status"], "provider": record.get("provider"),
            "finish_reason": record.get("finish_reason"), "status": record["status"],
        })
        print("Native preflight", record["http_status"], record["status"], flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for _ in pool.map(lambda item: sample.run(item, spend, key), indexed):
            pass
    print("Total known spend", spend.charged, "held", spend.held, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--budget", type=Decimal)
    parser.add_argument("--concurrency", type=int, default=12)
    args = parser.parse_args()
    baseline, fresh = prepare()
    indexed = scheduled(baseline, "s", 6120719) + scheduled(fresh, "f", 6120819)
    plan = [{"blind_id": i, "case": c["case"], "variant": v, "replicate": r} for i, c, v, r in indexed]
    sample.write(HERE / "sampling-plan.json", plan)
    print("Scheduled", len(indexed), "single responses, reservation sum",
          round(sum(payload(c, v)[1] for _, c, v, _ in indexed), 3), flush=True)
    if args.budget is not None:
        assert 0 < args.budget <= Decimal("5.50")
        SAMPLES.mkdir(exist_ok=True)
        execute(indexed, args.budget, args.concurrency)
