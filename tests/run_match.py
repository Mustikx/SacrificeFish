#!/usr/bin/env python3
"""
SacrificeFish Match Runner: Chaos (sacrifice-oriented) vs Normal (baseline Stockfish)
Measures real W/D/L, sacrifice frequency, average sacrificed material, and NPS.
Uses only Python standard library.
"""

import os
import re
import subprocess
import sys
import time
from typing import Dict, List, Optional, Tuple


class EngineProc:
    def __init__(self, exe_path: str, mode: str, intensity: int = 100, threads: int = 1, hash_mb: int = 16):
        self.mode = mode
        self.proc = subprocess.Popen(
            [exe_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self.send("uci")
        self.read_until("uciok")
        self.send(f"setoption name Threads value {threads}")
        self.send(f"setoption name Hash value {hash_mb}")
        self.send(f"setoption name SacrificeMode value {mode}")
        self.send(f"setoption name SacrificeIntensity value {intensity}")
        self.send("isready")
        self.read_until("readyok")

    def send(self, cmd: str) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(cmd + "\n")
        self.proc.stdin.flush()

    def read_until(self, prefix: str, timeout: float = 60.0) -> List[str]:
        assert self.proc.stdout is not None
        lines: List[str] = []
        deadline = time.time() + timeout
        while time.time() < deadline:
            ln = self.proc.stdout.readline()
            if not ln:
                break
            ln = ln.rstrip("\r\n")
            lines.append(ln)
            if ln.startswith(prefix):
                return lines
        raise TimeoutError(f"Timeout waiting for {prefix}")

    def new_game(self) -> None:
        self.send("ucinewgame")
        self.send("isready")
        self.read_until("readyok")

    def think(self, opening_fen: str, moves: List[str], depth: int) -> Dict:
        cmd = "position startpos" if opening_fen == "startpos" else f"position fen {opening_fen}"
        if moves:
            cmd += " moves " + " ".join(moves)
        self.send(cmd)
        self.send(f"go depth {depth}")
        lines = self.read_until("bestmove ")
        bestmove = lines[-1].split()[1]

        sac_mat = 0
        sac_score = 0
        sac_override = False
        nps = 0
        score_type, score_val = None, None

        for ln in lines:
            if ln.startswith("info string sacrifice "):
                m_mat = re.search(r"\bsac_material (\d+)", ln)
                m_sc = re.search(r"\bsac_score (\d+)", ln)
                m_ov = re.search(r"\boverride (true|false)", ln)
                if m_mat:
                    sac_mat = int(m_mat.group(1))
                if m_sc:
                    sac_score = int(m_sc.group(1))
                if m_ov:
                    sac_override = m_ov.group(1) == "true"
            elif ln.startswith("info depth ") and " score " in ln:
                m_nps = re.search(r"\bnps (\d+)", ln)
                if m_nps:
                    nps = int(m_nps.group(1))
                m_s = re.search(r"score (cp|mate) (-?\d+)", ln)
                if m_s:
                    score_type, score_val = m_s.group(1), int(m_s.group(2))

        return {
            "bestmove": bestmove,
            "sac_mat": sac_mat,
            "sac_score": sac_score,
            "sac_override": sac_override,
            "nps": nps,
            "score_type": score_type,
            "score_val": score_val,
        }

    def close(self) -> None:
        try:
            self.send("quit")
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def play_game(
    white: EngineProc,
    black: EngineProc,
    opening_fen: str,
    depth: int,
    max_plies: int = 120,
) -> Dict:
    white.new_game()
    black.new_game()
    moves: List[str] = []
    sac_count_white = 0
    sac_mat_white = 0
    override_count_white = 0
    sac_count_black = 0
    sac_mat_black = 0
    override_count_black = 0
    nps_white: List[int] = []
    nps_black: List[int] = []
    win_streak = 0
    result = "1/2-1/2"
    last_score = None

    for ply in range(max_plies):
        eng = white if (ply % 2 == 0) else black
        res = eng.think(opening_fen, moves, depth)
        bm = res["bestmove"]

        if ply % 2 == 0:
            if res["nps"] > 0:
                nps_white.append(res["nps"])
            if res["sac_mat"] >= 100:
                sac_count_white += 1
                sac_mat_white += res["sac_mat"]
            if res["sac_override"]:
                override_count_white += 1
        else:
            if res["nps"] > 0:
                nps_black.append(res["nps"])
            if res["sac_mat"] >= 100:
                sac_count_black += 1
                sac_mat_black += res["sac_mat"]
            if res["sac_override"]:
                override_count_black += 1

        if bm == "(none)" or bm == "0000":
            # Terminal position (mate or stalemate)
            if last_score and last_score[0] == "mate":
                result = "0-1" if (ply % 2 == 0) else "1-0"
            else:
                result = "1/2-1/2"
            break

        moves.append(bm)
        last_score = (res["score_type"], res["score_val"])

        # Adjudicate forced mate in 1 or decisive crushing advantage
        if res["score_type"] == "mate" and res["score_val"] is not None:
            if res["score_val"] > 0 and res["score_val"] <= 3:
                result = "1-0" if (ply % 2 == 0) else "0-1"
                break
            if res["score_val"] < 0 and res["score_val"] >= -3:
                result = "0-1" if (ply % 2 == 0) else "1-0"
                break

        if res["score_type"] == "cp" and res["score_val"] is not None and abs(res["score_val"]) >= 900:
            win_streak += 1
            if win_streak >= 6:
                if res["score_val"] > 0:
                    result = "1-0" if (ply % 2 == 0) else "0-1"
                else:
                    result = "0-1" if (ply % 2 == 0) else "1-0"
                break
        else:
            win_streak = 0

    return {
        "result": result,
        "plies": len(moves),
        "sac_count_w": sac_count_white,
        "sac_mat_w": sac_mat_white,
        "override_w": override_count_white,
        "sac_count_b": sac_count_black,
        "sac_mat_b": sac_mat_black,
        "override_b": override_count_black,
        "nps_w": sum(nps_white) // max(1, len(nps_white)),
        "nps_b": sum(nps_black) // max(1, len(nps_black)),
        "moves": moves,
    }


def main() -> int:
    exe = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "sacrificefish.exe"
    )
    depth = int(sys.argv[2]) if len(sys.argv) > 2 else 7

    openings = [
        ("Startpos", "startpos"),
        ("King's Gambit", "rnbqkbnr/pppp1ppp/8/4p3/4PP2/8/PPPP2PP/RNBQKBNR b KQkq - 0 2"),
        ("Sicilian Najdorf", "rnbqkb1r/1p2pppp/p2p1n2/8/3NP3/2N5/PPP2PPP/R1BQKB1R w KQkq - 0 6"),
        ("Italian Giuoco Piano", "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4"),
    ]

    chaos = EngineProc(exe, mode="Chaos", intensity=100, threads=1, hash_mb=16)
    normal = EngineProc(exe, mode="Normal", intensity=0, threads=1, hash_mb=16)

    chaos_wins = chaos_draws = chaos_losses = 0
    total_chaos_sacs = 0
    total_chaos_mat = 0
    total_chaos_overrides = 0
    total_chaos_moves = 0
    chaos_nps_all = []
    normal_nps_all = []

    try:
        print(f"=== SacrificeFish Chaos vs Normal Match (depth={depth}, {len(openings)*2} games) ===")
        for idx, (name, fen) in enumerate(openings):
            # Game A: Chaos = White, Normal = Black
            g1 = play_game(chaos, normal, fen, depth=depth)
            r1 = g1["result"]
            if r1 == "1-0":
                chaos_wins += 1
            elif r1 == "0-1":
                chaos_losses += 1
            else:
                chaos_draws += 1
            total_chaos_sacs += g1["sac_count_w"]
            total_chaos_mat += g1["sac_mat_w"]
            total_chaos_overrides += g1["override_w"]
            total_chaos_moves += (g1["plies"] + 1) // 2
            chaos_nps_all.append(g1["nps_w"])
            normal_nps_all.append(g1["nps_b"])
            print(
                f"  Game {idx*2+1} [{name}] Chaos(W) vs Normal(B): {r1} | plies={g1['plies']} "
                f"| Chaos sacs={g1['sac_count_w']} mat={g1['sac_mat_w']} overrides={g1['override_w']} "
                f"| NPS C={g1['nps_w']} N={g1['nps_b']}"
            )

            # Game B: Normal = White, Chaos = Black
            g2 = play_game(normal, chaos, fen, depth=depth)
            r2 = g2["result"]
            if r2 == "0-1":
                chaos_wins += 1
            elif r2 == "1-0":
                chaos_losses += 1
            else:
                chaos_draws += 1
            total_chaos_sacs += g2["sac_count_b"]
            total_chaos_mat += g2["sac_mat_b"]
            total_chaos_overrides += g2["override_b"]
            total_chaos_moves += g2["plies"] // 2
            chaos_nps_all.append(g2["nps_b"])
            normal_nps_all.append(g2["nps_w"])
            print(
                f"  Game {idx*2+2} [{name}] Normal(W) vs Chaos(B): {r2} | plies={g2['plies']} "
                f"| Chaos sacs={g2['sac_count_b']} mat={g2['sac_mat_b']} overrides={g2['override_b']} "
                f"| NPS N={g2['nps_w']} C={g2['nps_b']}"
            )
    finally:
        chaos.close()
        normal.close()

    total_games = chaos_wins + chaos_draws + chaos_losses
    score_pct = (chaos_wins + 0.5 * chaos_draws) * 100.0 / max(1, total_games)
    sac_freq = total_chaos_sacs * 100.0 / max(1, total_chaos_moves)
    avg_sac_mat = total_chaos_mat / max(1, total_chaos_sacs)
    avg_chaos_nps = sum(chaos_nps_all) // max(1, len(chaos_nps_all))
    avg_normal_nps = sum(normal_nps_all) // max(1, len(normal_nps_all))

    print("\n=== Match Summary ===")
    print(f"Chaos W/D/L         : {chaos_wins} / {chaos_draws} / {chaos_losses} ({score_pct:.1f}%)")
    print(f"Chaos total moves   : {total_chaos_moves}")
    print(f"Chaos sac events    : {total_chaos_sacs} ({sac_freq:.2f}% of moves)")
    print(f"Chaos sac overrides : {total_chaos_overrides}")
    print(f"Avg sac material    : {avg_sac_mat:.1f} cp per sacrifice")
    print(f"Avg NPS (Chaos)     : {avg_chaos_nps:,}")
    print(f"Avg NPS (Normal)    : {avg_normal_nps:,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
