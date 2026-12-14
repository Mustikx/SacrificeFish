#!/usr/bin/env python3
"""SacrificeFish 2.0 beta2 tests: staged search, strategies, chess rules, mates, determinism,
classifier boundaries, stop/quit handling and dataset leakage.

Expected values come from python-chess (legality, mate-in-1), from the engine's own Normal mode
(forced mates must not be lost in sacrifice modes) or from the classifier's documented rules.

usage: python tests/test_sacrificefish_v3.py [engine.exe]
"""
import json
import os
import subprocess
import sys
import time

import chess

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
from sfv2_common import ROOT, UCI, mirror_key, pos_key  # noqa: E402

ENGINE = os.path.abspath(sys.argv[1] if len(sys.argv) > 1
                         else os.path.join(ROOT, "SacrificeFish-2.0.0-beta2.exe"))
MODES = ["Balanced", "MaximumSacrifice", "Spectacular", "Experimental", "Analysis", "Tal",
         "Aggressive", "Chaos", "Normal"]
STRATEGIES = ["Hybrid", "Static", "Dynamic", "Forcing", "Compensation", "Adaptive", "WdlRisk"]
SPECIAL = {
    "startpos": chess.STARTING_FEN,
    "castling": "r3k2r/pppq1ppp/2n2n2/3pp3/3PP3/2N2N2/PPPQ1PPP/R3K2R w KQkq - 0 8",
    "en passant": "rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3",
    "promotion": "8/P6k/8/8/8/8/6K1/8 w - - 0 1",
    "under-promotion choice": "8/5P1k/8/8/8/8/6K1/8 w - - 0 1",
    "check evasion": "4k3/8/8/8/8/8/4r3/4K3 w - - 0 1",
    "pinned piece": "4k3/4r3/8/8/8/8/4B3/4K3 w - - 0 1",
    "double check": "4k3/8/8/8/8/3n4/4r3/4K2R w K - 0 1",
    "black to move": "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 4 4",
    "one legal move": "7k/8/8/8/8/8/1q6/K7 w - - 0 1",
    "halfmove 99": "8/8/4k3/8/8/4K3/4R3/8 w - - 99 80",
}
TACTICAL = "r2q1rk1/ppp2ppp/2n1bn2/2bpp3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 8"
passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    passed, failed = passed + bool(cond), failed + (not cond)
    if not cond:
        print(f"[FAIL] {name} -- {detail}")


def legal(fen, move):
    try:
        return chess.Move.from_uci(move) in chess.Board(fen).legal_moves
    except ValueError:
        return False


def setopt(eng, **opts):
    for k, v in opts.items():
        eng.send(f"setoption name {k} value {v}")
    eng.ready()


def section_options(eng):
    eng.send("uci")
    text = "\n".join(eng.wait_for("uciok", 30))
    check("engine identifies as beta2", "id name SacrificeFish 2.0.0-beta2" in text)
    for decl in ("SacrificeStrategy type combo default Forcing", "VerifyCandidates type spin default 3 min 1 max 16",
                 "VerifyDepthBonus type spin default 5 min 0 max 8", "VerifyNodePercent type spin default 80",
                 "MainSearchPercent type spin default 60 min 30 max 100", "SoundLossTolerance type spin default 15",
                 "RiskyLossTolerance type spin default 45", "WdlTolerance type spin default 60",
                 "ForcingPriority type spin default 200", "CompensationWeight type spin default 100",
                 "MaterialLimit type spin default 900 min 100 max 900", "SacrificeReport type check default false"):
        check(f"option {decl}", f"option name {decl}" in text)
    for s in STRATEGIES:
        check(f"strategy {s} offered", f"var {s}" in text)
    for m in MODES:
        check(f"mode {m} offered", f"var {m}" in text)


def section_matrix(eng):
    """Every mode x strategy searches a tactical position and keeps the node accounting valid."""
    for mode in MODES:
        for strat in STRATEGIES:
            setopt(eng, SacrificeMode=mode, SacrificeStrategy=strat)
            r = eng.go(TACTICAL, "nodes 60000")
            check(f"{mode}/{strat} legal move", legal(TACTICAL, r["bestmove"]), r["bestmove"])
            if mode != "Normal":
                s = r["sac"]
                ok = bool(s) and int(s.get("std_nodes", -1)) + int(s.get("sac_nodes", -1)) == int(
                    s.get("total_nodes", -3))
                check(f"{mode}/{strat} node accounting", ok, str(s)[:120])


def section_rules(eng):
    setopt(eng, SacrificeStrategy="Hybrid")
    for mode in MODES:
        setopt(eng, SacrificeMode=mode)
        for name, fen in SPECIAL.items():
            r = eng.go(fen, "depth 8")
            check(f"{mode} legal: {name}", legal(fen, r["bestmove"]), r["bestmove"])
        for name, fen in (("checkmate", "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3"),
                          ("stalemate", "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")):
            r = eng.go(fen, "depth 6")
            check(f"{mode} no move on {name}", r["bestmove"] in ("(none)", "0000"), r["bestmove"])


def mate_positions(limit=25):
    """Mate-in-1/2 positions: all mates the reference labelled in the dev set, verified by search."""
    rows = []
    for sp in ("v2_dev", "v2_train"):
        rows += json.load(open(os.path.join(ROOT, "datasets", f"{sp}.json"), encoding="utf-8"))
    return [r for r in rows if r["ref_best_cp"] >= 9900][:limit]


def mates_in_one(eng):
    setopt(eng, SacrificeStrategy="Hybrid")
    rows = mate_positions()
    check("mate test positions available", len(rows) >= 15, str(len(rows)))
    for i, row in enumerate(rows):
        fen = row["fen"]
        setopt(eng, SacrificeMode="Normal")
        base = eng.go(fen, "depth 10")
        if not base["mate"] or base["mate"] <= 0:
            continue
        for mode in ("Balanced", "MaximumSacrifice", "Spectacular"):
            setopt(eng, SacrificeMode=mode)
            r = eng.go(fen, "depth 10")
            tol = {"Balanced": 0, "MaximumSacrifice": 4, "Spectacular": 5}[mode]
            ok = r["mate"] is not None and 0 < r["mate"] <= base["mate"] + tol
            check(f"{mode} keeps mate #{i} (mate {base['mate']})", ok, f"got mate={r['mate']} cp={r['cp']}")
            if base["mate"] == 1:
                b = chess.Board(fen)
                b.push_uci(r["bestmove"])
                check(f"{mode} mate-in-1 #{i} actually mates", b.is_checkmate(), r["bestmove"])


def section_determinism(eng):
    fens = [TACTICAL, SPECIAL["castling"], SPECIAL["black to move"], SPECIAL["en passant"],
            "r4bnr/pQ3ppp/3pk3/2p5/4PB2/2N5/P1q2PPP/3RK2R w K - 2 16"]
    for mode in ("Balanced", "MaximumSacrifice", "Spectacular", "Analysis"):
        setopt(eng, SacrificeMode=mode, SacrificeStrategy="Hybrid", Threads="1")
        for i, fen in enumerate(fens):
            a, b = eng.go(fen, "nodes 80000"), eng.go(fen, "nodes 80000")
            check(f"{mode} deterministic move #{i}", a["bestmove"] == b["bestmove"],
                  f"{a['bestmove']} vs {b['bestmove']}")


def section_classifier(eng):
    cases = [  # mode, best, cand, alt, wdlDrop, stable, class, allowed
        ("Balanced", 100, 100, -30000, 0, 1, "sound", True),
        ("Balanced", 100, 92, -30000, 8, 1, "sound", True),
        ("Balanced", 100, 91, -30000, 8, 1, "sound", False),
        ("MaximumSacrifice", 100, 85, -30000, 15, 1, "sound", True),
        ("MaximumSacrifice", 100, 84, -30000, 15, 1, "risky", True),
        ("MaximumSacrifice", 100, 56, -30000, 40, 1, "risky", True),
        ("MaximumSacrifice", 100, 54, -30000, 40, 1, "speculative", False),
        ("MaximumSacrifice", 100, 80, -30000, 41, 1, "speculative", False),
        ("MaximumSacrifice", 100, 100, -30000, 0, 0, "speculative", False),
        ("MaximumSacrifice", 100, 100, 0, 0, 1, "forced", True),
        ("MaximumSacrifice", 100, 100, 1, 0, 1, "sound", True),
        ("MaximumSacrifice", 200, 149, -30000, 10, 1, "unsound", False),
        ("MaximumSacrifice", 0, -150, -30000, 10, 1, "unsound", False),
        ("MaximumSacrifice", -300, -330, -30000, 20, 1, "desperado", True),
        ("MaximumSacrifice", -300, -331, -30000, 20, 1, "unsound", False),
        ("Balanced", -300, -310, -30000, 0, 1, "desperado", True),
        ("Balanced", -300, -311, -30000, 0, 1, "desperado", False),
        ("Normal", 100, 100, -30000, 0, 1, "sound", False),
        ("Analysis", 100, 100, -30000, 0, 1, "sound", False),
        ("Analysis", -500, -500, -30000, 0, 1, "desperado", False),
    ]
    # The strict gate is checked at MaxSacLossLimit=45; the default is deliberately looser.
    eng.send("setoption name MaxSacLossLimit value 45")
    for mode, best, cand, alt, wdl, stable, cls, allowed in cases:
        eng.send(f"sacclassify {mode} {best} {cand} {alt} {wdl} {stable}")
        line = eng.wait_for("info string sacclassify", 5)[-1]
        words = line.split()
        got_cls, got_ok = words[words.index("class") + 1], words[words.index("allowed") + 1] == "true"
        check(f"classify {mode} {best}/{cand}/{alt}/{wdl}/{stable}",
              got_cls.startswith(cls) and got_ok == allowed, line)
    eng.send("setoption name MaxSacLossLimit value 400")
    for mode, allowed in (("MaximumSacrifice", True), ("Balanced", False), ("Spectacular", False)):
        eng.send(f"sacclassify {mode} 200 0 -30000 100 1")
        line = eng.wait_for("info string sacclassify", 5)[-1]
        check(f"default limit, unsound offer in {mode}", f"allowed {str(allowed).lower()}" in line, line)


def section_process():
    """stop/quit during the main search or verification, and no engine left behind."""
    def run(go, delay, cmd):
        p = subprocess.Popen([ENGINE], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True)
        p.stdin.write(f"setoption name SacrificeMode value MaximumSacrifice\nposition fen {TACTICAL}\n{go}\n")
        p.stdin.flush()
        time.sleep(delay)
        t0 = time.time()
        p.stdin.write(cmd + "\n")
        p.stdin.flush()
        try:
            if cmd == "stop":
                line = ""
                while not line.startswith("bestmove"):
                    line = p.stdout.readline()
                    if not line:
                        break
                took = time.time() - t0
                ok = line.startswith("bestmove") and legal(TACTICAL, line.split()[1]) and took < 1.5
                p.stdin.write("quit\n")
                p.stdin.flush()
                p.wait(5)
                return ok, f"{line.strip()} after {took:.2f}s"
            p.communicate(timeout=5)
            return p.returncode == 0, f"rc={p.returncode} {time.time() - t0:.2f}s"
        except subprocess.TimeoutExpired:
            p.kill()
            return False, "process did not exit"

    for go in ("go infinite", "go movetime 20000", "go depth 40", "go nodes 500000000",
               "go wtime 600000 btime 600000"):
        for delay in (0.05, 0.6):
            for cmd in ("stop", "quit"):
                ok, detail = run(go, delay, cmd)
                check(f"{cmd} during '{go}' after {delay}s", ok, detail)


def section_searchmoves(eng):
    for mode in ("Balanced", "MaximumSacrifice", "Analysis"):
        setopt(eng, SacrificeMode=mode, SacrificeStrategy="Hybrid", Threads="1")
        for move in ("a2a3", "c4d5", "h2h3", "f3e5"):
            r = eng.go(TACTICAL, f"depth 8 searchmoves {move}")
            check(f"{mode} respects searchmoves {move}", r["bestmove"] == move, r["bestmove"])
    # regression: queen captures must not take every verification slot
    setopt(eng, SacrificeMode="MaximumSacrifice", SacrificeStrategy="Forcing", SacrificeReport="true")
    eng.send("position fen r4bnr/pQ3ppp/3pk3/2p5/4PB2/2N5/P1q2PPP/3RK2R w K - 2 16")
    eng.send("go depth 11")
    lines = eng.wait_for("bestmove", 120)
    check("rook sacrifice gets a verification slot",
          any(l.startswith("info string candidate d1d6 ") for l in lines))
    setopt(eng, SacrificeReport="false")


def section_leakage():
    def load(name):
        p = os.path.join(ROOT, "datasets", f"{name}.json")
        return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []

    splits = {s: load(f"v2_{s}") + load(f"v3_{s}") for s in ("train", "dev")}
    splits["test"] = load("v2_test")
    splits["final_test"] = load("v3_final_test")
    check("final test split exists", len(splits["final_test"]) >= 500, str(len(splits["final_test"])))
    keys = {s: {pos_key(r["fen"]) for r in v} for s, v in splits.items()}
    mirrors = {s: {mirror_key(r["fen"]) for r in v} for s, v in splits.items()}
    games = {s: {r["game_id"] for r in v} for s, v in splits.items()}
    names = list(splits)
    for i, a in enumerate(names):
        check(f"{a}: no duplicate positions", len(keys[a]) == len(splits[a]))
        check(f"{a}: all positions legal", all(chess.Board(r["fen"]).is_valid() for r in splits[a]))
        for b in names[i + 1:]:
            check(f"leak {a}/{b} positions", not keys[a] & keys[b])
            check(f"leak {a}/{b} mirrored", not keys[a] & mirrors[b])
            check(f"leak {a}/{b} games", not games[a] & games[b], str(len(games[a] & games[b])))


def main():
    eng = UCI(ENGINE, {"Threads": "1", "Hash": "16"})
    for name, fn in (("options", section_options), ("matrix", section_matrix), ("rules", section_rules),
                     ("mates", mates_in_one), ("determinism", section_determinism),
                     ("classifier", section_classifier), ("searchmoves", section_searchmoves)):
        before = passed + failed
        fn(eng)
        print(f"{name}: {passed + failed - before} checks, {failed} failures so far", flush=True)
    eng.quit()
    before = passed + failed
    section_process()
    print(f"process: {passed + failed - before} checks")
    section_leakage()
    print(f"V3 SUMMARY: {passed} PASSED, {failed} FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
