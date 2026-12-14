#!/usr/bin/env python3
"""Extend the v2 dataset (kept unchanged) with positions from games v2 never used.

The split of every new position is fixed from its game id BEFORE any labelling or tuning:
  final_test : held out for the final beta2 evaluation only
  train / dev: extensions of the v2 splits
Labelling is resumable (oracle JSONL cache); rerun the same command after an interruption.

usage: build_dataset_v3.py [--extra 4200] [--workers 2] [--nodes 600000]
"""
import argparse, hashlib, json, multiprocessing as mp, os, random, sys, time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_dataset_v2 as v2  # noqa: E402
from sfv2_common import mirror_key, pos_key  # noqa: E402

SEED = "sacrificefish-v3-20261214"


def split_of(game_id: str) -> str:
    v = int(hashlib.sha1((SEED + game_id).encode()).hexdigest(), 16) % 100
    return "final_test" if v < 25 else ("train" if v < 80 else "dev")


def old_rows():
    rows = []
    for sp in ("train", "dev", "test"):
        rows += json.load(open(os.path.join(v2.DS, f"v2_{sp}.json"), encoding="utf-8"))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--extra", type=int, default=4200)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--nodes", type=int, default=600_000)
    args = ap.parse_args()

    old = old_rows()
    seen = set()
    for r in old:
        seen.add(pos_key(r["fen"]))
        seen.add(mirror_key(r["fen"]))
    used_games = {r["game_id"] for r in old}

    manifest = os.path.join(v2.DS, "v3_manifest.json")
    if os.path.exists(manifest):
        new = json.load(open(manifest, encoding="utf-8"))
    else:
        v2.SEED = SEED  # different shuffle order than v2
        cands = v2.extract_new(args.extra * 2, seen)
        new = [x for x in cands if x["game_id"] not in used_games]
        random.Random(SEED).shuffle(new)
        new = new[: args.extra]
        for x in new:
            x["source"] = "raw_pgn_v2"
            x["split_fixed"] = split_of(x["game_id"])
        json.dump(new, open(manifest, "w", encoding="utf-8"))
    print(f"new positions {len(new)} {Counter(x['split_fixed'] for x in new)}", flush=True)

    t0 = time.time()
    done = []
    with mp.Pool(args.workers, initializer=v2._init, initargs=(args.nodes,)) as pool:
        for i, (item, best, played) in enumerate(pool.imap_unordered(v2._label, new, chunksize=1)):
            r = v2.finalize(item, best, played)
            r["split"] = item["split_fixed"]
            r["source"] = "raw_pgn_v3"
            done.append(r)
            if (i + 1) % 250 == 0:
                el = time.time() - t0
                print(f"  {i + 1}/{len(new)} {el / 60:.1f} min eta "
                      f"{(len(new) - i - 1) * el / (i + 1) / 60:.1f} min", flush=True)

    done.sort(key=lambda r: (r["split"], r["game_id"], r["fen"]))
    for sp in ("train", "dev", "final_test"):
        json.dump([r for r in done if r["split"] == sp],
                  open(os.path.join(v2.DS, f"v3_{sp}.json"), "w", encoding="utf-8"), indent=1)

    every = old + done
    keys = {}
    for r in every:
        name = "final_test" if r["split"] == "final_test" else r["split"]
        keys.setdefault(name, {"k": set(), "m": set(), "g": set()})
        keys[name]["k"].add(pos_key(r["fen"]))
        keys[name]["m"].add(mirror_key(r["fen"]))
        keys[name]["g"].add(r["game_id"])
    leak = {f"final_test-{o}": {"same": len(keys["final_test"]["k"] & keys[o]["k"]),
                                "mirror": len(keys["final_test"]["k"] & keys[o]["m"]),
                                "games": len(keys["final_test"]["g"] & keys[o]["g"])}
            for o in keys if o != "final_test"}
    summary = {
        "total_unique": len({pos_key(r["fen"]) for r in every}), "v2": len(old), "new": len(done),
        "seed": SEED, "reference": f"Stockfish 19, 1 thread, nodes={args.nodes}",
        "new_splits": Counter(r["split"] for r in done),
        "new_labels": Counter(r["label"] for r in done),
        "new_zones": Counter(r["zone"] for r in done),
        "all_labels": Counter(r["label"] for r in every),
        "all_themes": Counter(t for r in every for t in r["themes"]),
        "leakage": leak, "label_minutes": round((time.time() - t0) / 60, 1),
    }
    json.dump(summary, open(os.path.join(v2.DS, "v3_summary.json"), "w", encoding="utf-8"), indent=1)
    print(json.dumps({k: summary[k] for k in ("total_unique", "new_splits", "new_labels", "leakage")}))


if __name__ == "__main__":
    main()
