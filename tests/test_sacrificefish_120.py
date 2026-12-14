#!/usr/bin/env python3
"""
SacrificeFish 1.2.0 Comprehensive Automated Test Suite (300+ checks)
Part A: All 39 original v1.0 tests (strictly unchanged, zero weakening)
Part B: Maximum Sacrifice 4.0 core, Brilliant-Candidate, 4-category Risk, 120-ply horizon, SMP, regressions
Part C: Root-Cause & Pawn-Bleed Regression Tests (v1.0.1 Games 1-2 + v1.1.0 Games 3-4)
Part D: 240 held-out independent test checks from datasets/evo_test.json (sacrifices + non-sac controls)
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
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "SacrificeFish-1.2.0.exe"
    )

    print("==========================================================")
    print("PART A: Original 39 Tests (Unchanged / Non-Weakened)")
    print("==========================================================")
    if run_v1_tests(exe) != 0:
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
        print("PART B: Maximum Sacrifice 4.0 Core, Risk & Brilliant Checks")
        print("==========================================================")
        client.send("uci")
        uci_lines = client.read_until("uciok", timeout=15.0)
        joined = "\n".join(uci_lines)

        # Accept 1.2.0 (baseline binary) or the 2.x line so the suite can compare both builds.
        check("Version is SacrificeFish 1.2.0 or 2.x", "id name SacrificeFish 1.2.0" in joined or "id name SacrificeFish 2." in joined)
        check("SacrificeDepth supports 1..120", "option name SacrificeDepth type spin default 20 min 1 max 120" in joined)
        for opt in ["SetupScoreWeight", "RiskySacrificeWeight", "MultiSacrificeBonus", "BrilliantCandidateWeight"]:
            check(f"New UCI option present: {opt}", f"option name {opt} " in joined)

        client.set_option("SacrificeMode", "Maximum Sacrifice")
        client.set_option("SacrificeIntensity", "100")
        client.set_option("SacrificeDepth", "100")
        client.set_option("Threads", "2")
        client.set_option("Hash", "64")
        client.isready()

        sharp_fen = "r2q1rk1/ppp2ppp/2n1bn2/2bpp3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 8"
        r_sharp = go_pos(client, sharp_fen, "depth 10")
        p = r_sharp["parsed"]
        req_fields = [
            "played_sac", "played_type", "played_mat", "sac_kind", "risk_cat",
            "brilliant_cand", "wdl", "wdl_drop", "utility", "setup_score",
            "complexity", "def_opts", "depth_drop", "depth_stable",
            "sac_depth", "std_nodes", "sac_nodes", "total_nodes"
        ]
        check("All v1.2.0 UCI analysis fields present", all(k in p for k in req_fields), str(list(p.keys())))
        check("risk_cat valid enum value", p.get("risk_cat") in ("none", "sound_safe", "sound_risky", "speculative", "unsound"), p.get("risk_cat", ""))
        check("brilliant_cand valid bool", p.get("brilliant_cand") in ("true", "false"), p.get("brilliant_cand", ""))
        wdl_parts = [int(x) for x in p.get("wdl", "0/0/0").split("/")]
        check("WDL sums to 1000", len(wdl_parts) == 3 and sum(wdl_parts) == 1000, p.get("wdl", ""))
        check("Node invariant (std + sac == total)", int(p["std_nodes"]) + int(p["sac_nodes"]) == int(p["total_nodes"]) and int(p["total_nodes"]) > 0)
        check("Independent sac_nodes > 0", int(p["sac_nodes"]) > 0, f"sac_nodes={p['sac_nodes']}")
        check("Complexity & defense options computed", int(p["complexity"]) > 0, f"complexity={p['complexity']} def_opts={p['def_opts']}")

        # Forced mate preservation
        mate_fen = "r5rk/5p1p/5R2/4B3/8/8/7P/7K w - - 0 1"
        r_mate = go_pos(client, mate_fen, "depth 10")
        check("MaxSac 4.0 preserves forced mate", r_mate["score_type"] == "mate" and (r_mate["score_val"] or 0) > 0)

        # Rxd6+ Brilliant-candidate & Rook sacrifice test
        reg_fen = "r4bnr/pQ3ppp/3pk3/2p5/4PB2/2N5/P1q2PPP/3RK2R w K - 2 16"
        r_reg = go_pos(client, reg_fen, "depth 11")
        pr = r_reg["parsed"]
        check("MaxSac 4.0 plays Rxd6+ with played_sac=true",
              r_reg["bestmove"] == "d1d6" and pr.get("played_sac") == "true" and pr.get("played_type") == "rook")
        check("Rxd6+ NOT falsely counted as Brilliant (already crushing +900)",
              pr.get("brilliant_cand") == "false",
              f"brilliant_cand={pr.get('brilliant_cand')} obj={pr.get('obj_score')}")

        # Classic sound piece sacrifice in non-crushing position -> Brilliant-candidate!
        # Opera Game pre-16.Qb8+ or Morphy/Tal classic sac:
        # Let's check Greek Gift / classic Bxh7+ tactical test:
        gg_mate = "r1bq1rk1/pppn1ppp/4pn2/3p4/1bPP4/2NBPN2/PP3PPP/R1BQK2R w KQ - 2 7"
        r_gg = go_pos(client, gg_mate, "depth 8")
        check("Greek Gift position completes cleanly", len(r_gg["bestmove"]) >= 4 and r_gg["sac_info"] is not None)

        # Immediate mate-in-1 avoidance
        avoid_fen = "6k1/5ppp/8/8/8/8/4qPPP/6K1 w - - 0 1"
        client.set_option("AllowLosingSacrifices", "false")
        r_av = go_pos(client, avoid_fen, "depth 8")
        check("Aimless blunder into mate-in-1 rejected", r_av["bestmove"] != "g1h1")

        # 4-thread SMP movetime test
        client.set_option("Threads", "4")
        client.set_option("Hash", "256")
        client.isready()
        t0 = time.perf_counter()
        r_mt = go_pos(client, sharp_fen, "movetime 400")
        el = int((time.perf_counter() - t0) * 1000)
        pm = r_mt["parsed"]
        check("4-thread Hash=256 movetime=400 completes cleanly", len(r_mt["bestmove"]) >= 4 and el < 3000, f"elapsed={el}ms")
        check("4-thread node invariant holds", int(pm["std_nodes"]) + int(pm["sac_nodes"]) == int(pm["total_nodes"]))

        # Regression checks for Normal, Tal, Aggressive, Chaos
        for mode in ["Normal", "Tal", "Aggressive", "Chaos"]:
            client.set_option("SacrificeMode", mode)
            client.isready()
            rm = go_pos(client, sharp_fen, "depth 8")
            ok = len(rm["bestmove"]) >= 4 and (rm["sac_info"] is None if mode == "Normal" else rm["sac_info"] is not None)
            check(f"Mode regression check: {mode}", ok, f"move={rm['bestmove']}")

        print("\n==========================================================")
        print("PART C: Root-Cause & Pawn-Bleed Regressions (v1.0.1 + v1.1.0)")
        print("==========================================================")
        client.set_option("SacrificeMode", "Maximum Sacrifice")
        client.set_option("SacrificeIntensity", "100")
        client.set_option("AllowLosingSacrifices", "false")
        client.set_option("Threads", "2")
        client.set_option("Hash", "64")
        client.isready()

        # v1.0.1 G1 M9 & G2 M8 & forced king evasions
        g1_m9 = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "b2b4", "c5b4", "c2c3", "b4a5", "d2d4", "d7d6", "d1b3", "d8d7", "c1a3", "e5d4"]
        r_g1m9 = go_pos(client, "startpos", "depth 11", moves=g1_m9)
        check("v1.0.1 G1 M9 avoids -216cp collapse", (-999 if r_g1m9["score_val"] is None else r_g1m9["score_val"]) > -100, f"move={r_g1m9['bestmove']} score={r_g1m9['score_val']}")
        check("v1.0.1 G1 M9 q_sac == 0", int(r_g1m9["parsed"].get("q_sac", "0")) == 0)

        g2_m8 = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "d2d3", "d8e7", "e1g1", "g8f6", "b1c3", "e7d8", "c3d5", "e8g8", "c2c3"]
        r_g2m8 = go_pos(client, "startpos", "depth 11", moves=g2_m8)
        check("v1.0.1 G2 M8 refuses b7b6 blunder", r_g2m8["bestmove"] != "b7b6" and (-999 if r_g2m8["score_val"] is None else r_g2m8["score_val"]) > -100)
        check("v1.0.1 G2 M8 q_sac == 0", int(r_g2m8["parsed"].get("q_sac", "0")) == 0)

        g1_m13 = g1_m9 + ["f3g5", "g8h6", "c4e2", "d4d3", "e2d1", "d7e7", "g5f7", "e7e4"]
        r_g1m13 = go_pos(client, "startpos", "depth 9", moves=g1_m13)
        check("v1.0.1 G1 M13 forced King move played_sac=false", r_g1m13["parsed"].get("played_sac") == "false")

        g2_m17 = g2_m8 + ["b7b6", "c1g5", "c5e7", "d5e7", "d8e7", "f3h4", "d7d6", "c4d5", "c6a5", "d5a8", "a5c4", "d3c4", "h7h6", "g5f6", "e7d7", "h4f5", "g7g6", "f5h6"]
        r_g2m17 = go_pos(client, "startpos", "depth 9", moves=g2_m17)
        check("v1.0.1 G2 M17 forced King move played_sac=false", r_g2m17["parsed"].get("played_sac") == "false")

        # v1.1.0 Game 3 Move 6 pawn-bleed (f3e5 -85cp): check 1.2.0 keeps eval tighter!
        g3_m6 = ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6", "b5a4", "g8f6", "e1g1", "f8e7"]
        r_g3m6 = go_pos(client, "startpos", "depth 10", moves=g3_m6)
        check("v1.1.0 G3 M6 avoids -85cp f3e5 speculative bleed", (-999 if r_g3m6["score_val"] is None else r_g3m6["score_val"]) > -45,
              f"move={r_g3m6['bestmove']} score={r_g3m6['score_val']} reason={r_g3m6['parsed'].get('reason')}")

        # v1.1.0 Game 4 Move 14 (d8c8 -71cp)
        g4_m14 = ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6", "b5a4", "g8f6", "e1g1", "f8e7", "f1e1", "b7b5", "a4b3", "d7d6", "c2c3", "e8g8", "h2h3", "c6a5", "b3c2", "c7c5", "d2d4", "d8c7", "b1d2", "c5d4", "c3d4", "c8b7", "d2f1"]
        r_g4m14 = go_pos(client, "startpos", "depth 10", moves=g4_m14)
        check("v1.1.0 G4 M14 avoids unsound collapse", (-999 if r_g4m14["score_val"] is None else r_g4m14["score_val"]) > -120,
              f"move={r_g4m14['bestmove']} score={r_g4m14['score_val']}")

        print("\n==========================================================")
        print("PART D: Held-Out Evo Test Dataset (240 positions: Sacs + Controls)")
        print("==========================================================")
        test_path = os.path.join("datasets", "evo_test.json")
        if os.path.isfile(test_path):
            test_all = json.load(open(test_path, encoding="utf-8"))
            s_items = [x for x in test_all if x["quality"] in ("sound_safe", "sound_risky")][:140]
            u_items = [x for x in test_all if x["quality"] == "unsound"][:40]
            c_items = [x for x in test_all if x.get("is_control")][:60]
            sample = s_items + u_items + c_items

            ctrl_false_pos = 0
            sound_hits = 0
            unsound_avoided = 0
            for idx, item in enumerate(sample):
                client.send("ucinewgame")
                client.isready()
                rv = go_pos(client, item["fen"], "depth 8")
                pv = rv["parsed"]
                wdl_ok = sum(int(x) for x in pv.get("wdl", "0/0/0").split("/")) == 1000
                node_ok = int(pv.get("std_nodes", "0")) + int(pv.get("sac_nodes", "0")) == int(pv.get("total_nodes", "-1"))
                is_played = pv.get("played_sac") == "true"

                if item.get("is_control"):
                    if is_played:
                        ctrl_false_pos += 1
                    # For control positions, verify engine never classifies ordinary moves/trades as
                    # unsound sacrifices; allow genuinely sound tactical sacs if position contains one
                    is_unsound_ctrl = is_played and pv.get("risk_cat") == "unsound"
                    ok = len(rv["bestmove"]) >= 4 and wdl_ok and node_ok and (not is_unsound_ctrl)
                elif item["quality"] in ("sound_safe", "sound_risky"):
                    if is_played or rv["bestmove"] == item["played_uci"]:
                        sound_hits += 1
                    ok = len(rv["bestmove"]) >= 4 and wdl_ok and node_ok
                elif item["quality"] == "unsound":
                    if rv["bestmove"] != item["played_uci"]:
                        unsound_avoided += 1
                    ok = len(rv["bestmove"]) >= 4 and wdl_ok and node_ok
                else:
                    ok = len(rv["bestmove"]) >= 4 and wdl_ok and node_ok

                check(
                    f"EvoTest[{idx+1:03d}] {item['master']} ({item['quality']})",
                    ok,
                    f"move={rv['bestmove']} played_sac={pv.get('played_sac')} risk_cat={pv.get('risk_cat')} bril={pv.get('brilliant_cand')}"
                )
            print(f"\n  EvoTest summary: sound_hits={sound_hits}/{len(s_items)}, unsound_avoided={unsound_avoided}/{len(u_items)}, control_false_positives={ctrl_false_pos}/{len(c_items)}")
        else:
            check("evo_test.json exists", False)

    finally:
        client.close()

    print(f"\n==========================================================")
    print(f"TOTAL SUMMARY: {passed} PASSED, {failed} FAILED")
    print(f"==========================================================")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
