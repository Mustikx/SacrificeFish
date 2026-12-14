#!/usr/bin/env python3
"""Independent evaluation of engine/mode configurations on a v2 dataset split.

Each configuration searches every position with the same fixed node budget (1 thread, fresh hash).
The chosen move is then judged by the reference oracle (unmodified Stockfish 19), NOT by the
engine's own claims:
  sacrifice   : the reference line after the chosen move leaves the mover >= 1 pawn down
  sound sac   : sacrifice with reference loss <= 30 cp and same result class
  bad sac     : sacrifice with reference loss >= 100 cp or worse result class
Brilliant candidates claimed by the engine are cross-checked with SF19 and SF18 at a higher budget.

Usage: python scripts/eval_v2.py --split test [--nodes 150000] [--limit 0]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sfv2_common import ROOT, UCI, Oracle, norm_score, result_class, sac_profile  # noqa: E402

B1, B2 = "SacrificeFish-2.0.0-beta1.exe", "SacrificeFish-2.0.0-beta2.exe"
CONFIGS = [  # label, exe, mode
    ("b2_normal", B2, "Normal"),
    ("v120_maxsac", "SacrificeFish-1.2.0.exe", "MaximumSacrifice"),
    ("b1_balanced", B1, "Balanced"),
    ("b1_maxsac", B1, "MaximumSacrifice"),
    ("b2_balanced", B2, "Balanced"),
    ("b2_maxsac", B2, "MaximumSacrifice"),
    ("b2_spectacular", B2, "Spectacular"),
]
SF18 = os.path.join(ROOT, "opponents", "sf18", "stockfish", "stockfish-windows-x86-64-avx2.exe")


def wilson(k: int, n: int):
    if n == 0:
        return None
    z, p = 1.96, k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * (c - h), 1), round(100 * (c + h), 1)]


def rate(k, n):
    return {"k": k, "n": n, "pct": round(100 * k / n, 2) if n else 0.0, "ci95": wilson(k, n)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="v3")
    ap.add_argument("--split", default="final_test")
    ap.add_argument("--nodes", type=int, default=150_000)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default=None)
    ap.add_argument("--only", default=None, help="comma separated config labels")
    ap.add_argument("--exe", default=None, help="evaluate this exe in MaximumSacrifice mode")
    ap.add_argument("--opt", action="append", default=[], help="name=value for every config")
    args = ap.parse_args()

    items = json.load(open(os.path.join(ROOT, "datasets", f"{args.data}_{args.split}.json"), encoding="utf-8"))
    if args.limit:
        items = items[: args.limit]
    ref_nodes = int(items[0]["ref_nodes"])
    oracle = Oracle(os.path.join(ROOT, "datasets", "v2_cache", "sf19_eval.jsonl"), nodes=ref_nodes)
    results, brilliants = {}, []
    out = args.out or os.path.join(ROOT, "results", f"eval_{args.data}_{args.split}.json")

    configs = [c for c in CONFIGS if not args.only or c[0] in args.only.split(",")]
    if args.exe:
        configs = [("maxsac", args.exe, "MaximumSacrifice")]
    extra = dict(o.split("=", 1) for o in args.opt)
    for label, exe, mode in configs:
        t0 = time.time()
        eng = UCI(os.path.join(ROOT, exe), {"Threads": "1", "Hash": "32", "SacrificeMode": mode, **extra})
        c = dict(n=0, ref_match=0, sac=0, sound_sac=0, bad_sac=0, bad_sac_winning_equal=0,
                 winning_equal=0, sound_pos=0, sound_found=0, wrong_pos=0, wrong_avoided=0,
                 mate_pos=0, mate_kept=0, loss_sum=0, blunders=0, nps=[], brilliant_claimed=0)
        rows = []
        for it in items:
            r = eng.go(it["fen"], f"nodes {args.nodes}")
            mv = r["bestmove"]
            ev = oracle.move_eval(it["fen"], mv)
            bcp = it["ref_best_cp"]
            pcp = it["ref_best_cp"] if mv == it["ref_best_move"] else ev["score"]
            line = it["ref_best_pv"] if mv == it["ref_best_move"] else [mv] + ev["pv"][1:]
            prof = sac_profile(it["fen"], line if line and line[0] == mv else [mv])
            loss = max(0, bcp - pcp)
            same = result_class(pcp) >= result_class(bcp)
            is_sac = prof["is_sac"]
            good = is_sac and loss <= 30 and same
            bad = is_sac and (loss >= 100 or not same)
            c["n"] += 1
            c["ref_match"] += mv == it["ref_best_move"]
            c["loss_sum"] += min(loss, 1000)
            c["blunders"] += (loss >= 100 and not same)
            c["sac"] += is_sac
            c["sound_sac"] += good
            c["bad_sac"] += bad
            if bcp > -150:
                c["winning_equal"] += 1
                c["bad_sac_winning_equal"] += bad
            if it["label"] == "sound_sac":
                c["sound_pos"] += 1
                c["sound_found"] += good or mv == it["played_uci"]
            if it["label"] == "unsound_sac":
                c["wrong_pos"] += 1
                c["wrong_avoided"] += mv != it["played_uci"]
            if 9000 <= bcp:
                c["mate_pos"] += 1
                c["mate_kept"] += pcp >= 9000
            if r["nps"]:
                c["nps"].append(r["nps"])
            if r["sac"].get("brilliant_cand") == "true" and r["sac"].get("played_sac") == "true":
                c["brilliant_claimed"] += 1
                brilliants.append({"config": label, "fen": it["fen"], "move": mv})
            rows.append({"fen": it["fen"], "move": mv, "loss": loss, "sac": is_sac, "bad": bad})
        eng.quit()
        results[label] = {
            "mode": mode, "exe": exe, "positions": c["n"],
            "ref_best_match": rate(c["ref_match"], c["n"]),
            "sound_sac_detection": rate(c["sound_found"], c["sound_pos"]),
            "unsound_sac_avoidance": rate(c["wrong_avoided"], c["wrong_pos"]),
            "sacrifices_played": c["sac"], "sound_sacrifices_played": c["sound_sac"],
            "bad_sacrifices_played": c["bad_sac"],
            "bad_sac_rate_winning_equal": rate(c["bad_sac_winning_equal"], c["winning_equal"]),
            "mate_preservation": rate(c["mate_kept"], c["mate_pos"]),
            "avg_cp_loss": round(c["loss_sum"] / max(1, c["n"]), 2),
            "result_changing_blunders": c["blunders"],
            "brilliant_claimed": c["brilliant_claimed"],
            "avg_nps_loaded_machine": int(sum(c["nps"]) / max(1, len(c["nps"]))),
            "minutes": round((time.time() - t0) / 60, 1),
        }
        json.dump(rows, open(out.replace(".json", f"_{label}_rows.json"), "w"), indent=0)
        print(label, json.dumps(results[label]), flush=True)
    oracle.close()

    # cross-verification of claimed brilliant candidates
    verified = []
    hi = 3_000_000
    o19 = Oracle(os.path.join(ROOT, "datasets", "v2_cache", "sf19_brill.jsonl"), nodes=hi)
    o18 = Oracle(os.path.join(ROOT, "datasets", "v2_cache_sf18", "sf18_brill.jsonl"), nodes=hi, exe=SF18)
    seen = set()
    for b in brilliants:
        key = (b["fen"], b["move"])
        if key in seen:
            continue
        seen.add(key)
        ok, det = True, {}
        for name, o in (("sf19", o19), ("sf18", o18)):
            best = o.query(b["fen"], "best")
            ev = o.move_eval(b["fen"], b["move"])
            prof = sac_profile(b["fen"], ev["pv"] if ev["pv"][:1] == [b["move"]] else [b["move"]])
            loss = max(0, best["score"] - ev["score"])
            det[name] = {"best": best["move"], "best_cp": best["score"], "move_cp": ev["score"],
                         "loss": loss, "deficit": prof["deficit2"], "pv": ev["pv"][:8]}
            ok = ok and loss <= 25 and ev["score"] >= -35 and prof["deficit2"] >= 100
        verified.append(dict(b, verified=ok, detail=det))
    o19.close()
    o18.close()
    summary = {"split": args.split, "nodes_per_move": args.nodes, "ref_nodes": ref_nodes,
               "positions": len(items), "configs": results,
               "brilliant": {"unique_claims": len(verified),
                             "cross_verified": sum(v["verified"] for v in verified),
                             "items": verified}}
    json.dump(summary, open(out, "w", encoding="utf-8"), indent=1)
    print("brilliant claims", len(verified), "verified", summary["brilliant"]["cross_verified"])


if __name__ == "__main__":
    main()
