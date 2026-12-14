#!/usr/bin/env python3
"""Brilliant 2.0: independent multi-engine verification of brilliant sacrifice candidates.

This is SacrificeFish's own definition; it does not reproduce any website's "Brilliant" rule.

A move is VERIFIED only when all of these hold:
  * more than one legal move exists;
  * real material is given up: at least 150 cp after the best reply, in the deep reference line;
  * Stockfish 16, 17, 18 and 19 each rate it within --max-loss cp of their own best move and keep
    the game result class (win / draw / loss);
  * the position was not already trivially winning: the best *other* move scores below +500;
  * a 4x deeper Stockfish 19 search does not refute it.
"difficulty" records the smallest node budget at which Stockfish 19 itself picks the move.

usage:
  brilliant_v2.py collect EXE --split dev --limit 200 --tag beta2   # sacrifices the engine plays
  brilliant_v2.py verify --tag beta2                                # verify what was collected
Both steps are resumable (--max-minutes).
"""
import argparse, json, os, random, sys, time

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sfv2_common import ROOT, SF19, UCI, Oracle, parse_search, norm_score, result_class, sac_profile, sac_type  # noqa: E402

OUT = os.path.join(ROOT, "results", "brilliant_v2")
REFS = {v: os.path.join(ROOT, "opponents", v, "stockfish", "stockfish-windows-x86-64-avx2.exe")
        for v in ("sf16", "sf17", "sf18")}
REFS["sf19"] = SF19
SEED = 20261214


def read_jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def append(path, rec):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


def collect(a):
    path = os.path.join(OUT, f"played_{a.tag}.jsonl")
    done = {r["fen"] for r in read_jsonl(path)}
    with open(os.path.join(ROOT, "datasets", f"v3_{a.split}.json"), encoding="utf-8") as f:
        rows = json.load(f)
    rng = random.Random(SEED)
    rng.shuffle(rows)
    # half positions with a known sound sacrifice, half anything else
    sound = [r for r in rows if r["label"] == "sound_sac"][: a.limit // 2]
    rows = sound + [r for r in rows if r["label"] != "sound_sac"][: a.limit - len(sound)]
    exe = os.path.abspath(a.exe)
    eng = UCI(exe, {"Threads": "1", "Hash": "64", "SacrificeMode": a.mode})
    t0 = time.time()
    for r in rows:
        if r["fen"] in done:
            continue
        if time.time() - t0 > a.max_minutes * 60:
            break
        res = eng.go(r["fen"], f"nodes {a.nodes}")
        mv = res["bestmove"]
        pv = res["pv"] if res["pv"][:1] == [mv] else [mv]
        sac = res["sac"].get("played_sac") == "true" or sac_profile(r["fen"], pv)["is_sac"]
        append(path, {"fen": r["fen"], "move": mv, "sac": sac, "label": r["label"],
                      "claimed": res["sac"].get("brilliant_cand") == "true" and sac})
    eng.quit()
    recs = read_jsonl(path)
    print(f"{a.tag}: {len(recs)}/{len(rows)} searched, {sum(r['sac'] for r in recs)} sacrifices, "
          f"{sum(r['claimed'] for r in recs)} claimed brilliant")


class Verifier:
    def __init__(self, nodes, max_loss):
        self.nodes, self.max_loss = nodes, max_loss
        self.oracles = {n: Oracle(os.path.join(OUT, "cache", n, f"w{os.getpid()}.jsonl"), nodes, exe)
                        for n, exe in REFS.items()}
        self.alt = None

    def best_other(self, fen, move):
        others = [m.uci() for m in chess.Board(fen).legal_moves if m.uci() != move]
        if self.alt is None:
            self.alt = UCI(SF19, {"Threads": "1", "Hash": "64"})
        r = self.alt.go(fen, f"nodes {self.nodes} searchmoves {' '.join(others)}", timeout=600)
        return norm_score(r)

    def verify(self, fen, move):
        rec = {"fen": fen, "move": move, "verdict": "rejected", "reason": "", "engines": {}}
        if chess.Board(fen).legal_moves.count() < 2:
            return dict(rec, reason="only_legal_move")
        sf19 = self.oracles["sf19"]
        deep = Oracle(os.path.join(OUT, "cache", "sf19", f"deep{os.getpid()}.jsonl"),
                      self.nodes * 4, SF19)
        try:
            best, mine = deep.query(fen), deep.move_eval(fen, move)
        finally:
            deep.close()
        line = mine["pv"] if mine["pv"][:1] == [move] else [move]
        prof = sac_profile(fen, line)
        rec.update(deficit=prof["deficit2"], type=sac_type(prof["deficit2"]),
                   permanent=prof["permanent"], cp=mine["score"], best_cp=best["score"])
        if prof["deficit2"] < 150:
            return dict(rec, reason="no_real_material")
        if not self._ok(best["score"], mine["score"]):
            return dict(rec, reason="refuted_deeper")
        for name, o in self.oracles.items():
            b, m = o.query(fen), o.move_eval(fen, move)
            rec["engines"][name] = {"loss": max(0, b["score"] - m["score"]),
                                    "ok": self._ok(b["score"], m["score"])}
        agree = sum(e["ok"] for e in rec["engines"].values())
        rec["agree"] = agree
        if agree < 3:
            return dict(rec, reason="engines_disagree")
        rec["alt_cp"] = self.best_other(fen, move)
        if rec["alt_cp"] >= 500:
            return dict(rec, reason="already_winning")
        rec["difficulty"] = next((n for n in (1_000, 10_000, 100_000, 1_000_000)
                                  if self._picks(sf19, fen, n) == move), None)
        rec["verdict"] = "verified" if agree == 4 else "probable"
        return rec

    def _ok(self, best, mine):
        return result_class(mine) >= result_class(best) and best - mine <= self.max_loss

    @staticmethod
    def _picks(oracle, fen, nodes):
        eng = oracle._engine()
        return eng.go(fen, f"nodes {nodes}")["bestmove"]

    def close(self):
        for o in self.oracles.values():
            o.close()
        if self.alt:
            self.alt.quit()


def verify(a):
    path = os.path.join(OUT, f"verified_{a.tag}.jsonl")
    done = {(r["fen"], r["move"]) for r in read_jsonl(path)}
    played = [r for r in read_jsonl(os.path.join(OUT, f"played_{a.tag}.jsonl")) if r["sac"]]
    v = Verifier(a.nodes, a.max_loss)
    t0 = time.time()
    for r in played:
        if (r["fen"], r["move"]) in done:
            continue
        if time.time() - t0 > a.max_minutes * 60:
            break
        append(path, dict(v.verify(r["fen"], r["move"]), claimed=r["claimed"]))
    v.close()
    recs = read_jsonl(path)
    ok = [r for r in recs if r["verdict"] == "verified"]
    claimed = [r for r in recs if r["claimed"]]
    reasons = {}
    for r in recs:
        k = r["reason"] or r["verdict"]
        reasons[k] = reasons.get(k, 0) + 1
    summary = {"tag": a.tag, "sacrifices_checked": len(recs), "of": len(played), "verified": len(ok),
               "claimed": len(claimed),
               "claimed_verified": sum(r["verdict"] == "verified" for r in claimed),
               "reasons": reasons}
    with open(os.path.join(OUT, f"summary_{a.tag}.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=1)
    print(json.dumps(summary))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("exe")
    c.add_argument("--split", default="dev")
    c.add_argument("--limit", type=int, default=200)
    c.add_argument("--mode", default="MaximumSacrifice")
    c.add_argument("--nodes", type=int, default=600_000)
    v = sub.add_parser("verify")
    v.add_argument("--nodes", type=int, default=1_000_000)
    v.add_argument("--max-loss", type=int, default=30)
    for p in (c, v):
        p.add_argument("--tag", required=True)
        p.add_argument("--max-minutes", type=float, default=120)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    collect(a) if a.cmd == "collect" else verify(a)


if __name__ == "__main__":
    main()
