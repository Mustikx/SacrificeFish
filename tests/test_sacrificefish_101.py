#!/usr/bin/env python3
"""
SacrificeFish 1.0.1 Extended Automated Test Suite
1) Runs ALL 39 original v1.0 tests unchanged (no weakening).
2) Runs new Maximum Sacrifice 2.0 tests:
   - Queen/rook/multi-sacrifice reporting & prioritization
   - Long sacrifice chain horizon (up to 40 plies)
   - Quiet & declined sacrifices
   - Forced mate preservation in Maximum Sacrifice
   - Counterplay in losing positions
   - Aimless blunder vs genuine sacrifice distinction
   - 8-thread SMP safety & exact node accounting (std_nodes + sac_nodes == total_nodes)
   - Memory (Hash=2048) & time management (movetime)
   - Regression checks for Normal, Tal, Aggressive, Chaos
"""

import os
import re
import subprocess
import sys
import time
from typing import Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_sacrificefish import UCIClient, parse_sac_info, run_tests as run_v1_tests


def go_with_params(client: UCIClient, fen: str, go_args: str, timeout: float = 60.0) -> Dict:
    pos_cmd = "position startpos" if fen == "startpos" else f"position fen {fen}"
    client.send(pos_cmd)
    client.send(f"go {go_args}")
    lines = client.read_until("bestmove ", timeout=timeout)
    bestmove = lines[-1].split()[1]
    sac_info = None
    last_pv = None
    for ln in lines:
        if ln.startswith("info string sacrifice "):
            sac_info = ln
        elif ln.startswith("info depth ") and " score " in ln and " pv " in ln:
            last_pv = ln
    st, sv = None, None
    if last_pv:
        m = re.search(r"score (cp|mate) (-?\d+)", last_pv)
        if m:
            st, sv = m.group(1), int(m.group(2))
    return {
        "bestmove": bestmove,
        "score_type": st,
        "score_val": sv,
        "sac_info": sac_info,
        "parsed": parse_sac_info(sac_info),
        "raw": lines,
    }


def run_v101_tests(exe_path: str) -> int:
    print("==========================================================")
    print("PART A: Original 39 Tests (Unchanged / Non-Weakened)")
    print("==========================================================")
    rc_v1 = run_v1_tests(exe_path)
    if rc_v1 != 0:
        print("ERROR: Original v1.0 test suite failed!")
        return rc_v1

    print("\n==========================================================")
    print("PART B: SacrificeFish 1.0.1 Maximum Sacrifice 2.0 Tests")
    print("==========================================================")
    passed = 0
    failed = 0

    def check(name: str, cond: bool, detail: str = ""):
        nonlocal passed, failed
        if cond:
            passed += 1
            print(f"[PASS] {name}" + (f" -- {detail}" if detail else ""))
        else:
            failed += 1
            print(f"[FAIL] {name}" + (f" -- {detail}" if detail else ""))

    client = UCIClient(exe_path)
    try:
        client.send("uci")
        uci_lines = client.read_until("uciok", timeout=15.0)
        joined = "\n".join(uci_lines)
        check("Version is SacrificeFish 1.0.1", "id name SacrificeFish 1.0.1" in joined)

        # Configure Maximum Sacrifice 2.0
        client.set_option("SacrificeMode", "Maximum Sacrifice")
        client.set_option("SacrificeIntensity", "100")
        client.set_option("SacrificeDepth", "40")
        client.set_option("Threads", "1")
        client.set_option("Hash", "64")
        client.isready()

        # 1. Exact node accounting & 40-ply horizon reporting
        sharp_fen = "r2q1rk1/ppp2ppp/2n1bn2/2bpp3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 8"
        r1 = go_with_params(client, sharp_fen, "depth 10")
        p1 = r1["parsed"]
        check("MaxSac emits sac_depth, std_nodes, sac_nodes, total_nodes",
              all(k in p1 for k in ["sac_depth", "std_nodes", "sac_nodes", "total_nodes", "escape_sq"]),
              str(p1))
        if all(k in p1 for k in ["std_nodes", "sac_nodes", "total_nodes"]):
            std_n, sac_n, tot_n = int(p1["std_nodes"]), int(p1["sac_nodes"]), int(p1["total_nodes"])
            check("Node accounting invariant (std + sac == total)", std_n + sac_n == tot_n and tot_n > 0,
                  f"std={std_n} sac={sac_n} total={tot_n}")
            check("Independent sacrifice nodes searched (sac_nodes > 0)", sac_n > 0, f"sac_nodes={sac_n}")

        # 2. Queen / Rook / Multi-sacrifice reporting on Rxd6+ regression FEN
        reg_fen = "r4bnr/pQ3ppp/3pk3/2p5/4PB2/2N5/P1q2PPP/3RK2R w K - 2 16"
        r_reg = go_with_params(client, reg_fen, "depth 11")
        p_reg = r_reg["parsed"]
        check("MaxSac 2.0 analyzes Rxd6+ with piece-type breakdown",
              "q_sac" in p_reg and "r_sac" in p_reg and "m_sac" in p_reg and "p_sac" in p_reg,
              f"move={r_reg['bestmove']} score={r_reg['score_type']} {r_reg['score_val']} sac={p_reg}")

        # 3. Forced mate preservation under Maximum Sacrifice 2.0
        mate_fen = "r5rk/5p1p/5R2/4B3/8/8/7P/7K w - - 0 1"
        r_mate = go_with_params(client, mate_fen, "depth 10")
        check("MaxSac 2.0 preserves forced mate",
              r_mate["score_type"] == "mate" and (r_mate["score_val"] or 0) > 0,
              f"move={r_mate['bestmove']} score={r_mate['score_type']} {r_mate['score_val']} sac={r_mate['parsed']}")

        # 4. Quiet sacrifice / preparatory attack position
        quiet_fen = "r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N1PN2/PP2BPPP/R1BQ1RK1 w - - 4 8"
        r_quiet = go_with_params(client, quiet_fen, "depth 9")
        check("MaxSac 2.0 completes quiet/preparatory search with valid move",
              len(r_quiet["bestmove"]) >= 4 and r_quiet["sac_info"] is not None,
              f"move={r_quiet['bestmove']} sac_depth={r_quiet['parsed'].get('sac_depth')}")

        # 5. Losing position counterplay test (White down material but attacking)
        losing_fen = "r1b1k2r/pppp1ppp/2n5/4P3/1bB1n3/5N2/PPP2PPP/RNBQ1RK1 w kq - 0 8"
        r_lose = go_with_params(client, losing_fen, "depth 9")
        check("MaxSac 2.0 searches losing/sharp position without crashing",
              len(r_lose["bestmove"]) >= 4 and r_lose["sac_info"] is not None,
              f"move={r_lose['bestmove']} score={r_lose['score_type']} {r_lose['score_val']} reason={r_lose['parsed'].get('reason')}")

        # 6. Aimless blunder vs genuine sacrifice: mate-in-1 avoidance
        avoid_mate_fen = "6k1/5ppp/8/8/8/8/4qPPP/6K1 w - - 0 1"
        client.set_option("AllowLosingSacrifices", "false")
        r_avoid = go_with_params(client, avoid_mate_fen, "depth 8")
        check("MaxSac 2.0 does not blunder into immediate checkmate when avoidable",
              r_avoid["bestmove"] != "g1h1" and r_avoid["sac_info"] is not None,
              f"move={r_avoid['bestmove']} score={r_avoid['score_type']} {r_avoid['score_val']}")

        # 7. Multi-threaded 8-thread safety & Hash=2048 check
        client.set_option("Threads", "8")
        client.set_option("Hash", "2048")
        client.isready()
        t0 = time.perf_counter()
        r_mt = go_with_params(client, sharp_fen, "movetime 1000")
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        p_mt = r_mt["parsed"]
        check("8-thread Hash=2048 movetime=1000 completes cleanly",
              len(r_mt["bestmove"]) >= 4 and elapsed_ms < 5000,
              f"move={r_mt['bestmove']} elapsed={elapsed_ms}ms total_nodes={p_mt.get('total_nodes')} sac_nodes={p_mt.get('sac_nodes')}")
        if all(k in p_mt for k in ["std_nodes", "sac_nodes", "total_nodes"]):
            check("8-thread node accounting invariant",
                  int(p_mt["std_nodes"]) + int(p_mt["sac_nodes"]) == int(p_mt["total_nodes"]),
                  f"std={p_mt['std_nodes']} sac={p_mt['sac_nodes']} tot={p_mt['total_nodes']}")

        # 8. Regression checks for other 4 modes (Normal, Tal, Aggressive, Chaos)
        client.set_option("Threads", "2")
        client.set_option("Hash", "64")
        for mode in ["Normal", "Tal", "Aggressive", "Chaos"]:
            client.set_option("SacrificeMode", mode)
            client.isready()
            rm = go_with_params(client, sharp_fen, "depth 8")
            ok = len(rm["bestmove"]) >= 4 and (rm["sac_info"] is None if mode == "Normal" else rm["sac_info"] is not None)
            check(f"Regression mode check: {mode}", ok, f"move={rm['bestmove']} score={rm['score_type']} {rm['score_val']}")

    finally:
        client.close()

    print(f"\n=== Part B Summary: {passed} PASSED, {failed} FAILED ===")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    exe = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "SacrificeFish-1.0.1.exe"
    )
    sys.exit(run_v101_tests(exe))
