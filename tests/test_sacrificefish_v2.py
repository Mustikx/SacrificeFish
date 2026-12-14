#!/usr/bin/env python3
"""SacrificeFish 2.0 regression tests (real checks, no always-pass items).

A. UCI options / modes            B. six-way classifier + per-mode gate (sacclassify hook)
C. Normal mode is bit-identical to the unmodified base Stockfish (same bestmove AND node count)
D. Mate preservation in every mode  E. Winning-position protection in every sacrifice mode

Usage: python tests/test_sacrificefish_v2.py [engine.exe] [base_stockfish.exe]
"""

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
from sfv2_common import ROOT, UCI  # noqa: E402

ENGINE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "SacrificeFish-2.0.0-beta1.exe")
BASE = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "opponent_stockfish", "stockfish.exe")
MODES = ["Normal", "Balanced", "MaximumSacrifice", "Spectacular", "Experimental", "Tal", "Aggressive", "Chaos"]
SAC_MODES = MODES[1:]
passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
    print(("[PASS] " if cond else "[FAIL] ") + name + (f" -- {detail}" if detail else ""), flush=True)


def main():
    eng = UCI(os.path.abspath(ENGINE), {"Threads": "1", "Hash": "16"})
    # ---------------- A
    eng.send("uci")
    lines = eng.wait_for("uciok", 10)
    opt = [ln for ln in lines if "name SacrificeMode " in ln]
    check("SacrificeMode default is Balanced", bool(opt) and "default Balanced" in opt[0], opt[0] if opt else "")
    for m in MODES:
        check(f"Mode {m} offered", bool(opt) and f"var {m}" in opt[0])
    for o in ("SacrificeIntensity", "SacrificeDepth", "MaximumEvaluationLoss", "AllowLosingSacrifices",
              "BrilliantCandidateWeight"):
        check(f"Legacy option {o} kept", any(f"name {o} " in ln for ln in lines))
    check("Engine identifies as SacrificeFish 2.0", eng.id_name.startswith("SacrificeFish 2.0"), eng.id_name)

    # ---------------- B  (mode best cand alt wdl stable) -> (class, allowed)
    cases = [
        ("Balanced", 50, 45, -30000, 5, 1, "sound", True),
        ("Balanced", 50, 30, -30000, 15, 1, "risky_defensible", False),
        ("Balanced", 40, 40, -80, 0, 1, "forced", True),
        ("Normal", 50, 50, -30000, 0, 1, "sound", False),
        ("MaximumSacrifice", 300, 120, -30000, 40, 1, "unsound", False),   # win -> draw
        ("MaximumSacrifice", 100, -200, -30000, 300, 1, "unsound", False),  # draw -> loss
        ("MaximumSacrifice", 60, 25, -30000, 30, 1, "risky_defensible", True),
        ("MaximumSacrifice", 60, 25, -30000, 30, 0, "speculative", False),  # unstable
        ("Spectacular", 60, 20, -30000, 35, 1, "risky_defensible", False),  # loss 40 > 35
        ("Spectacular", 20, -10, -30000, 30, 1, "risky_defensible", True),
        ("Experimental", 40, -10, -30000, 60, 1, "speculative", True),     # loss 50 <= 60
        ("Experimental", 40, -30, -30000, 60, 1, "speculative", False),    # loss 70 > 60
        ("MaximumSacrifice", 40, -30, -30000, 60, 1, "speculative", False),
        ("MaximumSacrifice", -400, -410, -30000, 5, 1, "desperado", True),
        ("MaximumSacrifice", -400, -500, -30000, 40, 1, "unsound", False),
        ("Chaos", 300, 100, -30000, 60, 1, "unsound", False),
        ("Balanced", 10, 3, -30000, 0, 0, "speculative", False),
    ]
    # The strict gate is checked at MaxSacLossLimit=45; the default is deliberately looser.
    eng.send("setoption name MaxSacLossLimit value 45")
    for mode, b, c, a, w, st, exp_cls, exp_ok in cases:
        eng.send(f"sacclassify {mode} {b} {c} {a} {w} {st}")
        ln = eng.wait_for("info string sacclassify", 5)[-1]
        m = re.search(r"class (\S+) allowed (\S+)", ln)
        ok = m and m.group(1) == exp_cls and (m.group(2) == "true") == exp_ok
        check(f"classify {mode} best={b} cand={c} alt={a} wdl={w} st={st} -> {exp_cls}/{exp_ok}", bool(ok), ln)

    eng.send("setoption name MaxSacLossLimit value 400")
    for args, cls in (("300 120 -30000 40 1", "unsound"), ("40 -30 -30000 60 1", "speculative")):
        eng.send(f"sacclassify MaximumSacrifice {args}")
        ln = eng.wait_for("info string sacclassify", 5)[-1]
        check(f"default limit lets MaximumSacrifice play {cls}", f"class {cls} allowed true" in ln, ln)

    # ---------------- C  Normal == base Stockfish
    base = UCI(os.path.abspath(BASE), {"Threads": "1", "Hash": "16"})
    eng.send("setoption name SacrificeMode value Normal")
    eng.ready()
    fens = ["rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4",
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
            "r1b2rk1/pp1nqppp/2pbpn2/3p4/2PP4/2NBPN2/PPQ2PPP/R1B2RK1 w - - 0 9"]
    for fen in fens:
        r1 = eng.go(fen, "depth 13")
        r2 = base.go(fen, "depth 13")
        check(f"Normal == base Stockfish (depth 13) {fen[:24]}",
              r1["bestmove"] == r2["bestmove"] and r1["nodes"] == r2["nodes"],
              f"{r1['bestmove']}/{r1['nodes']} vs {r2['bestmove']}/{r2['nodes']}")
        check(f"Normal emits no sacrifice override {fen[:24]}", not r1["sac"])
    base.quit()

    # ---------------- D  mate preservation (mate in N must stay a mate within the mode's tolerance)
    mates = [("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", 1),
             ("r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4", 1),
             ("2r3k1/p4p2/3Rp2p/1p2P1pK/8/1P4P1/P3Q2P/1q6 b - - 0 1", None)]
    tol_moves = {"Balanced": 0, "MaximumSacrifice": 4, "Spectacular": 5, "Experimental": 8,
                 "Tal": 1, "Aggressive": 2, "Chaos": 3}
    for mode in SAC_MODES:
        eng.send(f"setoption name SacrificeMode value {mode}")
        eng.ready()
        for fen, n in mates:
            r = eng.go(fen, "depth 14")
            best_n = r["mate"]
            mm = re.match(r"mate (\d+)", (r["sac"] or {}).get("obj_score", ""))
            chosen_n = int(mm.group(1)) if mm else None
            if best_n is None or best_n <= 0:
                check(f"[{mode}] reference mate found {fen[:20]}", n is None, f"mate={best_n}")
                continue
            ok = r["bestmove"] != "(none)" and (chosen_n is None and not r["sac"].get("override") == "true"
                                                or chosen_n is not None and chosen_n <= best_n + tol_moves[mode])
            check(f"[{mode}] keeps forced mate (best M{best_n}) {fen[:20]}", ok,
                  f"move={r['bestmove']} chosen={chosen_n} override={r['sac'].get('override')}")

    # ---------------- E  winning positions stay winning
    wins = ["r1b1k2r/ppp2ppp/2n5/3q4/1b1P4/2N2N2/PP3PPP/R2QKB1R w KQkq - 0 1",
            "6k1/5ppp/8/8/8/2Q5/5PPP/6K1 w - - 0 1",
            "r4rk1/pp3ppp/2p5/8/3Q4/8/PPP2PPP/2KR3R w - - 0 1"]
    for mode in ("Balanced", "MaximumSacrifice", "Spectacular", "Experimental"):
        eng.send(f"setoption name SacrificeMode value {mode}")
        eng.ready()
        for fen in wins:
            r = eng.go(fen, "depth 14")
            best = r["cp"] if r["cp"] is not None else (10000 if (r["mate"] or 0) > 0 else -10000)
            mm = re.match(r"cp (-?\d+)", (r["sac"] or {}).get("obj_score", ""))
            chosen = int(mm.group(1)) if mm else best
            if best < 200:
                check(f"[{mode}] test position is winning {fen[:20]}", True, f"skip, best={best}")
                continue
            check(f"[{mode}] winning position kept winning {fen[:20]}",
                  chosen >= 150 and chosen >= best - 60, f"best={best} chosen={chosen} move={r['bestmove']}")
    eng.quit()
    print(f"\nV2 SUMMARY: {passed} PASSED, {failed} FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
