#!/usr/bin/env python3
"""Staged, resumable parameter search for the beta2 staged sacrifice search.

stage1: >=48 seeded parameter sets (incl. the A-F strategy defaults) on a small dev subset
stage2: the best 8 on a larger dev subset
(stage 3 = short matches, run with match_v2.py on the winners.)
Fixed node budget per move, 1 thread; moves are judged by the Stockfish 19 oracle (cached).

usage: evolve_v2.py EXE stage1|stage2|validate [--nodes N] [--max-minutes M]
"""
import argparse, json, os, random, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sfv2_common import ROOT, UCI, Oracle, result_class, sac_profile  # noqa: E402

SEED = 20261214
OUT = os.path.join(ROOT, "results", "evolution_v2")
SPACE = {
    "SacrificeStrategy": ["Forcing", "Compensation", "Adaptive", "WdlRisk", "Hybrid"],
    "VerifyCandidates": [1, 2, 3, 4, 6, 8],
    "VerifyDepthBonus": [1, 2, 3, 4, 5],
    "MainSearchPercent": [40, 50, 60, 70, 80, 90],
    "SoundLossTolerance": [8, 12, 15, 20],
    "RiskyLossTolerance": [20, 30, 45, 60],
    "WdlTolerance": [15, 25, 40, 60],
    "ForcingPriority": [50, 100, 200],
    "CompensationWeight": [0, 50, 100, 200],
    "MaterialLimit": [500, 900],
    "KingAttackWeight": [80, 115, 160],
}


def configs():
    base = {k: v for k, v in (("VerifyCandidates", 4), ("VerifyDepthBonus", 4),
                              ("MainSearchPercent", 70), ("SoundLossTolerance", 15),
                              ("RiskyLossTolerance", 45), ("WdlTolerance", 40))}
    out = [dict(base, SacrificeStrategy=s) for s in
           ("Static", "Dynamic", "Forcing", "Compensation", "Adaptive", "WdlRisk", "Hybrid")]
    rng = random.Random(SEED)
    while len(out) < 48:
        c = {k: rng.choice(v) for k, v in SPACE.items()}
        if c not in out:
            out.append(c)
    return out


def subset(n, data="v2_dev"):
    rows = json.load(open(os.path.join(ROOT, "datasets", data + ".json"), encoding="utf-8"))
    rng = random.Random(SEED)
    rng.shuffle(rows)
    want = {"sound_sac": n // 3, "unsound_sac": n // 8, "speculative_sac": n // 12,
            "control_best_is_sac": n // 12}
    pick, have = [], {}
    for r in rows:
        k = r["label"]
        if k in want and have.get(k, 0) < want[k]:
            pick.append(r)
            have[k] = have.get(k, 0) + 1
    pick += [r for r in rows if r["label"] == "control_wrong_sac_absent"][: n - len(pick)]
    return pick


def evaluate(exe, mode, opts, rows, nodes, oracle):
    eng = UCI(exe, dict({"Threads": "1", "Hash": "32", "SacrificeMode": mode},
                        **{k: str(v) for k, v in opts.items()}))
    c = dict(n=0, match=0, loss=0, bad=0, we=0, sound_pos=0, sound_found=0, sac=0, good_sac=0)
    for it in rows:
        mv = eng.go(it["fen"], f"nodes {nodes}")["bestmove"]
        if mv == it["ref_best_move"]:
            pcp, line = it["ref_best_cp"], it["ref_best_pv"]
        else:
            ev = oracle.move_eval(it["fen"], mv)
            pcp, line = ev["score"], [mv] + ev["pv"][1:]
        bcp = it["ref_best_cp"]
        loss = max(0, bcp - pcp)
        same = result_class(pcp) >= result_class(bcp)
        sac = sac_profile(it["fen"], line if line and line[0] == mv else [mv])["is_sac"]
        c["n"] += 1
        c["match"] += mv == it["ref_best_move"]
        c["loss"] += min(loss, 1000)
        c["sac"] += sac
        c["good_sac"] += sac and loss <= 30 and same
        if bcp > -150:
            c["we"] += 1
            c["bad"] += sac and (loss >= 100 or not same)
        if it["label"] == "sound_sac":
            c["sound_pos"] += 1
            c["sound_found"] += (sac and loss <= 30 and same) or mv == it["played_uci"]
    eng.quit()
    c["avg_loss"] = round(c["loss"] / c["n"], 2)
    return c


def fitness(c):
    """Safety first, then strength, then sacrifice discovery."""
    return round(-400 * c["bad"] / max(1, c["we"]) - 1.0 * c["avg_loss"]
                 + 40 * c["sound_found"] / max(1, c["sound_pos"]) + 30 * c["good_sac"] / c["n"], 3)


def pareto(rows):
    def dom(a, b):
        ka = (-a["bad"], -a["avg_loss"], a["good_sac"])
        kb = (-b["bad"], -b["avg_loss"], b["good_sac"])
        return all(x >= y for x, y in zip(ka, kb)) and ka != kb
    return [r["id"] for r in rows if not any(dom(o["m"], r["m"]) for o in rows)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("exe")
    ap.add_argument("stage", choices=["stage1", "stage2", "validate"])
    ap.add_argument("--nodes", type=int, default=250_000)
    ap.add_argument("--tag", default="")
    ap.add_argument("--max-minutes", type=float, default=9)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    exe = os.path.abspath(a.exe)
    oracle = Oracle(os.path.join(ROOT, "datasets", "v2_cache", "sf19_eval.jsonl"), nodes=600_000)
    cfgs = configs()
    if a.stage == "stage1":
        ids, rows = list(range(len(cfgs))), subset(120)
    elif a.stage == "validate":  # positions never seen by stage1/2; 6 = shipped defaults
        # winner 14 without its material cap (keeps queen sacrifices), with and without quiet candidates
        cfgs += [dict(cfgs[14], MaterialLimit=900),
                 dict(cfgs[14], MaterialLimit=900, SacrificeStrategy="Hybrid")]
        ids, rows = [6, 14, 15, 31, 48, 49], subset(420, "v3_dev")
    else:
        s1 = [json.loads(x) for x in open(os.path.join(OUT, "stage1.jsonl"), encoding="utf-8")]
        ids = [r["id"] for r in sorted(s1, key=lambda r: -r["fit"])[:8]]
        rows = subset(420)
    path = os.path.join(OUT, f"{a.stage}{a.tag}.jsonl")
    done = []
    if os.path.exists(path):
        done = [json.loads(x) for x in open(path, encoding="utf-8") if x.strip()]
    have = {r["id"] for r in done}
    t0 = time.time()
    todo = [(i, cfgs[i]) for i in ids if i not in have]
    if "normal" not in have:
        todo.insert(0, ("normal", {}))
    for i, c in todo:
        if time.time() - t0 > a.max_minutes * 60:
            break
        m = evaluate(exe, "Normal" if i == "normal" else "MaximumSacrifice", c, rows, a.nodes, oracle)
        rec = {"id": i, "cfg": c, "m": m, "fit": fitness(m), "nodes": a.nodes, "positions": len(rows)}
        done.append(rec)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    oracle.close()
    best = sorted(done, key=lambda r: -r["fit"])[:6]
    print(f"{a.stage}: {len(done)}/{len(ids) + 1} done; pareto={pareto(done)}")
    for r in best:
        m = r["m"]
        print(r["id"], r["fit"], f"bad={m['bad']}/{m['we']} loss={m['avg_loss']} "
              f"found={m['sound_found']}/{m['sound_pos']} good={m['good_sac']} match={m['match']}/{m['n']}")


if __name__ == "__main__":
    main()
