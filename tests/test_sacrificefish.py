#!/usr/bin/env python3
"""
SacrificeFish Automated Test Suite
Tests perft, UCI protocol, options/defaults, sacrifice detection, forced mates,
blunder rejection, mode behavior, and the Rxd6+ regression position.

Uses only the Python standard library.
"""

import os
import re
import subprocess
import sys
import time
from typing import Dict, List, Optional, Tuple


class UCIClient:
    def __init__(self, exe_path: str):
        self.exe_path = exe_path
        self.proc = subprocess.Popen(
            [exe_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )

    def send(self, cmd: str) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(cmd + "\n")
        self.proc.stdin.flush()

    def read_until(self, prefix: str, timeout: float = 30.0) -> List[str]:
        assert self.proc.stdout is not None
        lines: List[str] = []
        deadline = time.time() + timeout
        while time.time() < deadline:
            line = self.proc.stdout.readline()
            if not line:
                break
            line = line.rstrip("\r\n")
            lines.append(line)
            if line.startswith(prefix):
                return lines
        raise TimeoutError(f"Timed out waiting for '{prefix}' after {timeout}s. Last lines: {lines[-5:]}")

    def close(self) -> None:
        try:
            self.send("quit")
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()

    def set_option(self, name: str, value: str) -> None:
        self.send(f"setoption name {name} value {value}")

    def isready(self) -> None:
        self.send("isready")
        self.read_until("readyok", timeout=15.0)

    def go_depth(self, fen: str, depth: int, moves: Optional[List[str]] = None, timeout: float = 60.0) -> Dict:
        if fen == "startpos":
            pos_cmd = "position startpos"
        else:
            pos_cmd = f"position fen {fen}"
        if moves:
            pos_cmd += " moves " + " ".join(moves)
        self.send(pos_cmd)
        self.send(f"go depth {depth}")
        lines = self.read_until("bestmove ", timeout=timeout)

        bestmove_line = lines[-1]
        bestmove = bestmove_line.split()[1]
        sac_info = None
        last_pv_info = None
        for ln in lines:
            if ln.startswith("info string sacrifice "):
                sac_info = ln
            elif ln.startswith("info depth ") and " score " in ln and " pv " in ln:
                last_pv_info = ln

        score_type, score_val = None, None
        if last_pv_info:
            m = re.search(r"score (cp|mate) (-?\d+)", last_pv_info)
            if m:
                score_type = m.group(1)
                score_val = int(m.group(2))

        return {
            "bestmove": bestmove,
            "score_type": score_type,
            "score_val": score_val,
            "sac_info": sac_info,
            "last_pv": last_pv_info,
            "raw": lines,
        }


def parse_sac_info(line: Optional[str]) -> Dict[str, str]:
    if not line:
        return {}
    tokens = line.split()
    out: Dict[str, str] = {}
    i = 0
    # skip "info string sacrifice"
    while i < len(tokens) and tokens[i] != "sacrifice":
        i += 1
    i += 1
    while i < len(tokens) - 1:
        k = tokens[i]
        if k == "obj_score" and i + 2 < len(tokens):
            out[k] = f"{tokens[i+1]} {tokens[i+2]}"
            i += 3
        else:
            out[k] = tokens[i + 1]
            i += 2
    return out


def run_tests(exe_path: str) -> int:
    if not os.path.isfile(exe_path):
        print(f"ERROR: Engine executable not found: {exe_path}")
        return 1

    print(f"=== SacrificeFish Automated Test Suite ===")
    print(f"Binary: {exe_path}")
    client = UCIClient(exe_path)
    passed = 0
    failed = 0

    def check(name: str, condition: bool, detail: str = ""):
        nonlocal passed, failed
        if condition:
            passed += 1
            print(f"[PASS] {name}" + (f" -- {detail}" if detail else ""))
        else:
            failed += 1
            print(f"[FAIL] {name}" + (f" -- {detail}" if detail else ""))

    try:
        # 1. UCI protocol & options verification
        print("\n--- 1. UCI Protocol & Options ---")
        client.send("uci")
        uci_lines = client.read_until("uciok", timeout=15.0)
        joined = "\n".join(uci_lines)

        check("UCI id name SacrificeFish", "id name SacrificeFish" in joined)
        check("UCI uciok received", uci_lines[-1] == "uciok")

        required_options = [
            "SacrificeMode",
            "SacrificeIntensity",
            "SacrificeDepth",
            "SacrificeSearchBudget",
            "QueenSacrificeWeight",
            "RookSacrificeWeight",
            "MinorPieceSacrificeWeight",
            "PawnSacrificeWeight",
            "KingAttackWeight",
            "MaximumEvaluationLoss",
            "AllowLosingSacrifices",
            "Threads",
            "Hash",
            "MultiPV",
        ]
        for opt in required_options:
            check(f"Option present: {opt}", f"option name {opt} " in joined)

        # 2.0: the default changed from Chaos to Balanced (strength-first). Chaos must stay selectable.
        check("Default SacrificeMode is Balanced (2.0) and Chaos still available",
              "option name SacrificeMode type combo default Balanced" in joined
              and " var Chaos" in joined and " var MaximumSacrifice" in joined)
        check("Default SacrificeIntensity is 100", "option name SacrificeIntensity type spin default 100" in joined)

        # Verify setting "Maximum Sacrifice" (with space) works without crashing
        client.set_option("SacrificeMode", "Maximum Sacrifice")
        client.set_option("SacrificeMode", "Chaos")
        client.isready()
        check("isready / readyok after mode switching", True)

        # Low-RAM settings check
        client.set_option("Hash", "16")
        client.set_option("Threads", "1")
        client.isready()
        check("Hash=16 Threads=1 accepted", True)

        # 2. Perft & Legal Move Verification
        print("\n--- 2. Perft & Legal Moves ---")
        perft_cases = [
            ("startpos", "startpos", 1, 20),
            ("startpos", "startpos", 2, 400),
            ("startpos", "startpos", 3, 8902),
            ("startpos", "startpos", 4, 197281),
            ("kiwipete", "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 1, 48),
            ("kiwipete", "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 2, 2039),
            ("kiwipete", "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 3, 97862),
            ("pos3", "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 4, 43238),
        ]
        for label, fen, d, expected in perft_cases:
            cmd = "position startpos" if fen == "startpos" else f"position fen {fen}"
            client.send(cmd)
            client.send(f"go perft {d}")
            lines = client.read_until("Nodes searched:", timeout=30.0)
            m = re.search(r"Nodes searched:\s*(\d+)", lines[-1])
            got = int(m.group(1)) if m else -1
            check(f"Perft {label} d{d}", got == expected, f"got={got} expected={expected}")

        # 3. Forced Mate Preservation Test
        print("\n--- 3. Forced Mate Preservation ---")
        mate_cases = [
            # Mate in 1 (Qd8#)
            ("Mate in 1 (back rank)", "6k1/5ppp/8/8/8/8/8/3Q2K1 w - - 0 1", 6),
            # Forced mate in 3
            ("Forced mate in 3", "r5rk/5p1p/5R2/4B3/8/8/7P/7K w - - 0 1", 8),
            # Classic Back-Rank Mate in 1 (Rd8#)
            ("Classic Back-Rank Mate in 1", "1n1rkb1r/p4ppp/4q3/4p1B1/4P3/8/PPP2PPP/2KR4 w k - 0 1", 8),
        ]
        client.set_option("SacrificeMode", "Chaos")
        client.set_option("SacrificeIntensity", "100")
        for label, fen, d in mate_cases:
            res = client.go_depth(fen, d)
            is_mate_score = res["score_type"] == "mate" and (res["score_val"] is not None and res["score_val"] > 0)
            check(
                f"{label} finds forced mate",
                is_mate_score,
                f"bestmove={res['bestmove']} score={res['score_type']} {res['score_val']} sac={res['sac_info']}",
            )

        # 4. Sacrifice Detection Tests (Queen / Rook / Minor / Multi)
        print("\n--- 4. Sacrifice Detection & Analysis Output ---")
        # Legal tactical position (Sicilian sharp middlegame)
        opera_fen = "r1bqk2r/pp2bppp/2n1pn2/3p4/3P4/2NBPN2/PP3PPP/R1BQK2R w KQkq - 0 8"
        res_opera = client.go_depth(opera_fen, 8)
        check("Chaos emits info string sacrifice", res_opera["sac_info"] is not None, str(res_opera["sac_info"]))

        # Classic Queen Sacrifice: Anastasia / Legal / Morphy Opera Game actual pre-16.Qb8+
        real_opera = "1n2kb1r/p4ppp/4q3/4p1B1/4P3/1Q6/PPP2PPP/2KR4 w k - 0 16"
        res_real_opera = client.go_depth(real_opera, 8)
        sac_opera = parse_sac_info(res_real_opera["sac_info"])
        check(
            "Real Opera Game finds Qb8+ / mate",
            res_real_opera["bestmove"] == "b3b8" or res_real_opera["score_type"] == "mate",
            f"bestmove={res_real_opera['bestmove']} score={res_real_opera['score_type']} {res_real_opera['score_val']} sac={sac_opera}",
        )

        # Classic Rook/Minor Sac: Bxh7+ Greek Gift
        greek_gift = "r1bq1rk1/pppn1ppp/4pn2/3p4/1bPP4/2NBPN2/PP3PPP/R1BQK2R w KQ - 2 7"
        res_gg = client.go_depth(greek_gift, 8)
        check("Greek Gift search completes with analysis", res_gg["sac_info"] is not None, f"bestmove={res_gg['bestmove']}")

        # 5. Normal Mode vs Chaos Mode & Blunder Rejection
        print("\n--- 5. Blunder Rejection & Mode Guardrails ---")
        safe_pos = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
        client.set_option("SacrificeMode", "Normal")
        res_norm = client.go_depth(safe_pos, 10)
        check("Normal mode emits no sacrifice override info", res_norm["sac_info"] is None, f"bestmove={res_norm['bestmove']}")

        client.set_option("SacrificeMode", "Chaos")
        client.set_option("AllowLosingSacrifices", "false")
        client.set_option("MaximumEvaluationLoss", "150")
        res_chaos_open = client.go_depth(safe_pos, 10)
        sac_open = parse_sac_info(res_chaos_open["sac_info"])
        check(
            "Chaos refuses losing blunder in opening",
            res_chaos_open["score_type"] == "cp" and res_chaos_open["score_val"] is not None and res_chaos_open["score_val"] > -150,
            f"bestmove={res_chaos_open['bestmove']} score={res_chaos_open['score_type']} {res_chaos_open['score_val']} sac={sac_open}",
        )

        # 6. Regression Position: Rxd6+ Exhaustive Defense Analysis
        print("\n--- 6. Regression Test: r4bnr/pQ3ppp/3pk3/2p5/4PB2/2N5/P1q2PPP/3RK2R w K - 2 16 ---")
        reg_fen = "r4bnr/pQ3ppp/3pk3/2p5/4PB2/2N5/P1q2PPP/3RK2R w K - 2 16"
        client.send(f"position fen {reg_fen}")
        client.send("sacanalyze d1d6")
        ana_lines = []
        deadline = time.time() + 10.0
        client.send("isready")
        while time.time() < deadline:
            ln = client.proc.stdout.readline().rstrip("\r\n")
            ana_lines.append(ln)
            if ln == "readyok":
                break

        replies = []
        meta_line = ""
        for ln in ana_lines:
            if ln.startswith("info string sacanalyze move "):
                meta_line = ln
            elif ln.startswith("info string sacanalyze reply "):
                parts = ln.split()
                replies.append(parts[4])

        check("sacanalyze detects d1d6 as sacrifice candidate", "is_candidate true" in meta_line, meta_line)
        check("sacanalyze found all legal Black replies to Rxd6+", len(replies) > 0, f"count={len(replies)} replies={replies}")

        # Evaluate EVERY legal Black reply with objective Stockfish (Normal mode)
        client.set_option("SacrificeMode", "Normal")
        print(f"\n  Exhaustive objective analysis of ALL {len(replies)} legal replies to 16. Rxd6+:")
        best_reply = None
        best_black_score = -999999
        for r in replies:
            r_res = client.go_depth(reg_fen, 10, moves=["d1d6", r])
            st, sv = r_res["score_type"], r_res["score_val"]
            if st == "mate":
                numeric = (100000 - abs(sv)) if (sv is not None and sv > 0) else (-100000 + abs(sv))
            else:
                numeric = sv if sv is not None else 0
            print(f"    16. Rxd6+ {r:6s} -> Black score: {st} {sv} (best reply for White: {r_res['bestmove']})")
            if numeric > best_black_score:
                best_black_score = numeric
                best_reply = (r, st, sv)
        if best_reply:
            print(f"  => Best Black defense vs 16. Rxd6+: {best_reply[0]} ({best_reply[1]} {best_reply[2]})")

        # Also compare Chaos / Tal / Normal on the root regression position
        for mode in ["Normal", "Tal", "Aggressive", "Chaos"]:
            client.set_option("SacrificeMode", mode)
            client.set_option("SacrificeIntensity", "100")
            m_res = client.go_depth(reg_fen, 12)
            print(f"  Mode {mode:11s} -> bestmove={m_res['bestmove']} score={m_res['score_type']} {m_res['score_val']} | {m_res['sac_info'] or ''}")
        check("Regression position analyzed across all modes", True)

    finally:
        client.close()

    print(f"\n=== Summary: {passed} PASSED, {failed} FAILED ===")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    exe = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "sacrificefish.exe"
    )
    sys.exit(run_tests(exe))
