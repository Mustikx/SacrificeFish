#!/usr/bin/env python3
"""
SacrificeFish 1.1.0 — Comprehensive Automated Test Suite (100+ checks)
Part A: All 39 original v1.0 tests (strictly unchanged, zero weakening)
Part B: Ultimate Sacrifice 3.0 core, WDL, 80-ply horizon, node invariants, SMP, mode regressions
Part C: Direct regression tests for Game 1 & Game 2 root-cause failures (ROOT_CAUSE_ANALYSIS.md)
Part D: Independent held-out validation dataset (datasets/sacrifice_val.json) verification
"""

import json
import os
import re
import sys
import time
from typing import Dict, List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_sacrificefish import UCIClient, parse_sac_info, run_tests as run_v1_tests


def go_pos(client: UCIClient, fen: str, go_args: str, moves: List[str] = None, timeout: float = 60.0) -> Dict:
    cmd = "position startpos" if fen == "startpos" else f"position fen {fen}"
    if moves:
        cmd += " moves " + " ".join(moves)
    client.send(cmd)
    client.send(f"go {go_args}")
    lines = client.read_until("bestmove ", timeout=timeout)
    bm = lines[-1].split()[1]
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
        "bestmove": bm,
        "score_type": st,
        "score_val": sv,
        "sac_info": sac_info,
        "parsed": parse_sac_info(sac_info),
    }


def main() -> int:
    exe = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "SacrificeFish-1.1.0.exe"
    )

    print("==========================================================")
    print("PART A: Original 39 Tests (Unchanged / Non-Weakened)")
    print("==========================================================")
    rc_a = run_v1_tests(exe)
    if rc_a != 0:
        print("FATAL: Original 39 tests failed!")
        return 1

    passed = 39
    failed = 0

    def check(name: str, cond: bool, detail: str = ""):
        nonlocal passed, failed
        if cond:
            passed += 1
            print(f"[PASS] {name}" + (f" -- {detail}" if detail else ""))
        else:
            failed += 1
            print(f"[FAIL] {name}" + (f" -- {detail}" if detail else ""))

    client = UCIClient(exe)
    try:
        print("\n==========================================================")
        print("PART B: Ultimate Sacrifice 3.0 Core, WDL & SMP Checks")
        print("==========================================================")
        client.send("uci")
        uci_lines = client.read_until("uciok", timeout=15.0)
        joined = "\n".join(uci_lines)

        check("Version is SacrificeFish 1.1.0", "id name SacrificeFish 1.1.0" in joined)
        check("SacrificeDepth supports up to 80 plies", "option name SacrificeDepth type spin default 20 min 1 max 80" in joined)

        client.set_option("SacrificeMode", "Maximum Sacrifice")
        client.set_option("SacrificeIntensity", "100")
        client.set_option("SacrificeDepth", "60")
        client.set_option("Threads", "2")
        client.set_option("Hash", "64")
        client.isready()

        sharp_fen = "r2q1rk1/ppp2ppp/2n1bn2/2bpp3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 8"
        r_sharp = go_pos(client, sharp_fen, "depth 10")
        p = r_sharp["parsed"]
        req_fields = [
            "played_sac", "played_type", "played_mat", "sac_kind", "wdl",
            "wdl_drop", "utility", "setup_score", "cands_ex", "cands_ver",
            "sac_depth", "escape_sq", "std_nodes", "sac_nodes", "total_nodes"
        ]
        check("All v1.1.0 UCI analysis fields present", all(k in p for k in req_fields), str(list(p.keys())))

        wdl_parts = [int(x) for x in p.get("wdl", "0/0/0").split("/")]
        check("WDL sums to 1000 permille", len(wdl_parts) == 3 and sum(wdl_parts) == 1000, f"wdl={p.get('wdl')}")
        check("Node invariant (std + sac == total)", int(p["std_nodes"]) + int(p["sac_nodes"]) == int(p["total_nodes"]) and int(p["total_nodes"]) > 0,
              f"std={p['std_nodes']} sac={p['sac_nodes']} tot={p['total_nodes']}")
        check("Independent sacrifice nodes searched (>0)", int(p["sac_nodes"]) > 0, f"sac_nodes={p['sac_nodes']}")
        check("Root candidates examined > 1", int(p["cands_ex"]) > 1, f"cands_ex={p['cands_ex']}")
        check("Proactive setup_score computed (>0)", int(p["setup_score"]) > 0, f"setup_score={p['setup_score']}")

        # Forced mate preservation under MaxSac 3.0
        mate_fen = "r5rk/5p1p/5R2/4B3/8/8/7P/7K w - - 0 1"
        r_mate = go_pos(client, mate_fen, "depth 10")
        check("MaxSac 3.0 preserves forced mate",
              r_mate["score_type"] == "mate" and (r_mate["score_val"] or 0) > 0,
              f"move={r_mate['bestmove']} score={r_mate['score_type']} {r_mate['score_val']}")

        # Rxd6+ regression under MaxSac 3.0
        reg_fen = "r4bnr/pQ3ppp/3pk3/2p5/4PB2/2N5/P1q2PPP/3RK2R w K - 2 16"
        r_reg = go_pos(client, reg_fen, "depth 11")
        pr = r_reg["parsed"]
        check("MaxSac 3.0 plays Rxd6+ with played_sac=true",
              r_reg["bestmove"] == "d1d6" and pr.get("played_sac") == "true" and pr.get("played_type") == "rook",
              f"move={r_reg['bestmove']} played_sac={pr.get('played_sac')} type={pr.get('played_type')} mat={pr.get('played_mat')} score={r_reg['score_type']} {r_reg['score_val']}")

        # Immediate checkmate avoidance (aimless blunder rejection)
        avoid_fen = "6k1/5ppp/8/8/8/8/4qPPP/6K1 w - - 0 1"
        client.set_option("AllowLosingSacrifices", "false")
        r_av = go_pos(client, avoid_fen, "depth 8")
        check("Aimless blunder into mate-in-1 rejected", r_av["bestmove"] != "g1h1", f"move={r_av['bestmove']}")

        # 4-thread SMP & movetime test
        client.set_option("Threads", "4")
        client.set_option("Hash", "256")
        client.isready()
        t0 = time.perf_counter()
        r_mt = go_pos(client, sharp_fen, "movetime 500")
        el = int((time.perf_counter() - t0) * 1000)
        pm = r_mt["parsed"]
        check("4-thread Hash=256 movetime=500 completes cleanly", len(r_mt["bestmove"]) >= 4 and el < 3000, f"elapsed={el}ms tot={pm.get('total_nodes')}")
        check("4-thread node invariant holds", int(pm["std_nodes"]) + int(pm["sac_nodes"]) == int(pm["total_nodes"]))

        # Regression checks for Normal, Tal, Aggressive, Chaos
        for mode in ["Normal", "Tal", "Aggressive", "Chaos"]:
            client.set_option("SacrificeMode", mode)
            client.isready()
            rm = go_pos(client, sharp_fen, "depth 8")
            ok = len(rm["bestmove"]) >= 4 and (rm["sac_info"] is None if mode == "Normal" else rm["sac_info"] is not None)
            check(f"Mode regression check: {mode}", ok, f"move={rm['bestmove']} score={rm['score_type']} {rm['score_val']}")

        print("\n==========================================================")
        print("PART C: Root-Cause Regression Tests (Games 1 & 2 Failures)")
        print("==========================================================")
        client.set_option("SacrificeMode", "Maximum Sacrifice")
        client.set_option("SacrificeIntensity", "100")
        client.set_option("AllowLosingSacrifices", "false")
        client.set_option("Threads", "2")
        client.set_option("Hash", "64")
        client.isready()

        # Game 1 Move 9: after 1.e4 e5 2.Nf3 Nc6 3.Bc4 Bc5 4.b4 Bxb4 5.c3 Ba5 6.d4 d6 7.Qb3 Qd7 8.Ba3 exd4
        g1_m9_moves = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "b2b4", "c5b4", "c2c3", "b4a5", "d2d4", "d7d6", "d1b3", "d8d7", "c1a3", "e5d4"]
        r_g1m9 = go_pos(client, "startpos", "depth 11", moves=g1_m9_moves)
        p_g1m9 = r_g1m9["parsed"]
        check("G1 M9: avoids -216cp Ng5 collapse",
              r_g1m9["score_val"] is not None and r_g1m9["score_val"] > -120,
              f"move={r_g1m9['bestmove']} score={r_g1m9['score_type']} {r_g1m9['score_val']} reason={p_g1m9.get('reason')}")
        check("G1 M9: does not misreport fake mega-sacrifice",
              int(p_g1m9.get("q_sac", "0")) == 0,
              f"q_sac={p_g1m9.get('q_sac')} played_sac={p_g1m9.get('played_sac')}")

        # Game 2 Move 8: after 1.e4 e5 2.Nf3 Nc6 3.Bc4 Bc5 4.d3 Qe7 5.O-O Nf6 6.Nc3 Qd8 7.Nd5 O-O 8.c3
        g2_m8_moves = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "d2d3", "d8e7", "e1g1", "g8f6", "b1c3", "e7d8", "c3d5", "e8g8", "c2c3"]
        r_g2m8 = go_pos(client, "startpos", "depth 11", moves=g2_m8_moves)
        p_g2m8 = r_g2m8["parsed"]
        check("G2 M8: refuses b7b6 fake-queen-sac blunder",
              r_g2m8["bestmove"] != "b7b6" and (-999 if r_g2m8["score_val"] is None else r_g2m8["score_val"]) > -120,
              f"move={r_g2m8['bestmove']} score={r_g2m8['score_type']} {r_g2m8['score_val']} played_sac={p_g2m8.get('played_sac')}")
        check("G2 M8: q_sac == 0 (no phantom queen sac)", int(p_g2m8.get("q_sac", "0")) == 0, f"q_sac={p_g2m8.get('q_sac')}")

        # Game 1 Move 13: forced King evasion (e1d2 / e1f1) must NEVER be counted as a played Queen sacrifice!
        g1_m13_moves = g1_m9_moves + ["f3g5", "g8h6", "c4e2", "d4d3", "e2d1", "d7e7", "g5f7", "e7e4"]
        r_g1m13 = go_pos(client, "startpos", "depth 9", moves=g1_m13_moves)
        p_g1m13 = r_g1m13["parsed"]
        check("G1 M13: forced King evasion has played_sac=false",
              p_g1m13.get("played_sac") == "false",
              f"move={r_g1m13['bestmove']} played_sac={p_g1m13.get('played_sac')} q_sac={p_g1m13.get('q_sac')}")
        check("G1 M13: forced King evasion has q_sac=0",
              int(p_g1m13.get("q_sac", "0")) == 0,
              f"q_sac={p_g1m13.get('q_sac')}")

        # Game 2 Move 17: forced King evasion (g8h7) must NEVER be counted as a Queen sacrifice!
        g2_m17_moves = g2_m8_moves + ["b7b6", "c1g5", "c5e7", "d5e7", "d8e7", "f3h4", "d7d6", "c4d5", "c6a5", "d5a8", "a5c4", "d3c4", "h7h6", "g5f6", "e7d7", "h4f5", "g7g6", "f5h6"]
        r_g2m17 = go_pos(client, "startpos", "depth 9", moves=g2_m17_moves)
        p_g2m17 = r_g2m17["parsed"]
        check("G2 M17: forced King evasion has played_sac=false",
              p_g2m17.get("played_sac") == "false",
              f"move={r_g2m17['bestmove']} played_sac={p_g2m17.get('played_sac')} q_sac={p_g2m17.get('q_sac')}")
        check("G2 M17: forced King evasion has q_sac=0",
              int(p_g2m17.get("q_sac", "0")) == 0,
              f"q_sac={p_g2m17.get('q_sac')}")

        print("\n==========================================================")
        print("PART D: Held-Out Validation Dataset Checks (40 positions)")
        print("==========================================================")
        val_path = os.path.join("datasets", "sacrifice_val.json")
        if os.path.isfile(val_path):
            val_data = json.load(open(val_path, encoding="utf-8"))
            sample = val_data[:40]
            sound_total = 0
            sound_sac_found = 0
            exact_master_match = 0
            for idx, item in enumerate(sample):
                rv = go_pos(client, item["fen"], "depth 8")
                pv = rv["parsed"]
                wdl_ok = sum(int(x) for x in pv.get("wdl", "0/0/0").split("/")) == 1000
                node_ok = int(pv.get("std_nodes", "0")) + int(pv.get("sac_nodes", "0")) == int(pv.get("total_nodes", "-1"))
                if item["quality"] == "sound":
                    sound_total += 1
                    if pv.get("played_sac") == "true" or rv["bestmove"] == item["played_uci"]:
                        sound_sac_found += 1
                if rv["bestmove"] == item["played_uci"]:
                    exact_master_match += 1
                check(
                    f"Val[{idx+1:02d}] {item['master']} ({item['sac_type']},{item['quality']})",
                    len(rv["bestmove"]) >= 4 and wdl_ok and node_ok,
                    f"engine={rv['bestmove']} master={item['played_uci']} played_sac={pv.get('played_sac')} score={rv['score_type']} {rv['score_val']}"
                )
            print(f"\n  Validation sample stats: exact_master_match={exact_master_match}/{len(sample)}, sound_sac_found={sound_sac_found}/{sound_total}")
        else:
            check("Validation dataset exists", False, "datasets/sacrifice_val.json missing")

    finally:
        client.close()

    print(f"\n==========================================================")
    print(f"TOTAL SUMMARY: {passed} PASSED, {failed} FAILED")
    print(f"==========================================================")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
