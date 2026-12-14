#!/usr/bin/env python3
"""
SacrificeFish 1.0.1 vs Official Unmodified Stockfish 20-Game Tournament Runner
- Sequential 1 game at a time, Ponder OFF, equal Threads=8 & Hash=2048 MB
- 10 balanced openings, colors reversed (20 games: 10 White, 10 Black)
- Full clock management (wtime/btime/winc/binc, default 180+2s)
- Saves full PGN, per-game UCI logs, JSON & CSV stats, and post-game vanilla Stockfish
  independent verification of SacrificeFish's sacrifices.
"""

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple


OPENINGS: List[Tuple[str, str, List[str]]] = [
    ("Italian Giuoco Piano", "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4", ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5"]),
    ("Ruy Lopez Morphy Defense", "r1bqkbnr/1ppp1ppp/p1n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 4", ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6"]),
    ("Sicilian Najdorf", "rnbqkb1r/1p2pppp/p2p1n2/8/3NP3/2N5/PPP2PPP/R1BQKB1R w KQkq - 0 6", ["e2e4", "c7c5", "g1f3", "d7d6", "d2d4", "c5d4", "f3d4", "g8f6", "b1c3", "a7a6"]),
    ("Sicilian Dragon", "rnbqkb1r/pp2pp1p/3p1np1/8/3NP3/2N5/PPP2PPP/R1BQKB1R w KQkq - 0 6", ["e2e4", "c7c5", "g1f3", "d7d6", "d2d4", "c5d4", "f3d4", "g8f6", "b1c3", "g7g6"]),
    ("French Winawer", "rnbqk1nr/ppp2ppp/4p3/3p4/1b1PP3/2N5/PPP2PPP/R1BQKBNR w KQkq - 2 4", ["e2e4", "e7e6", "d2d4", "d7d5", "b1c3", "f8b4"]),
    ("Caro-Kann Classical", "rn1qkbnr/pp2pppp/2p5/5b2/3PN3/8/PPP2PPP/R1BQKBNR w KQkq - 1 5", ["e2e4", "c7c6", "d2d4", "d7d5", "b1c3", "d5e4", "c3e4", "c8f5"]),
    ("Queen's Gambit Declined", "rnbqkb1r/ppp2ppp/4pn2/3p4/2PP4/2N5/PP2PPPP/R1BQKBNR w KQkq - 2 4", ["d2d4", "d7d5", "c2c4", "e7e6", "b1c3", "g8f6"]),
    ("Slav Defense", "rnbqkb1r/pp2pppp/2p2n2/3p4/2PP4/2N2N2/PP2PPPP/R1BQKB1R b KQkq - 3 4", ["d2d4", "d7d5", "c2c4", "c7c6", "g1f3", "g8f6", "b1c3"]),
    ("King's Indian Classical", "rnbqk2r/ppp1ppbp/3p1np1/8/2PPP3/2N5/PP3PPP/R1BQKBNR w KQkq - 1 5", ["d2d4", "g8f6", "c2c4", "g7g6", "b1c3", "f8g7", "e2e4", "d7d6"]),
    ("Nimzo-Indian Defense", "rnbqk2r/pppp1ppp/4pn2/8/1bPP4/2N5/PP2PPPP/R1BQKBNR w KQkq - 2 4", ["d2d4", "g8f6", "c2c4", "e7e6", "b1c3", "f8b4"]),
]


def sample_system_stats() -> Dict[str, Optional[float]]:
    ram_used_pct = None
    temp_c = None
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command",
             "$os=Get-CimInstance Win32_OperatingSystem; "
             "$used=[math]::Round((($os.TotalVisibleMemorySize-$os.FreePhysicalMemory)/$os.TotalVisibleMemorySize)*100,1); "
             "Write-Output \"RAM=$used\"; "
             "try { $t=Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction Stop | Select-Object -First 1; "
             "if ($t) { Write-Output ('TEMP=' + [math]::Round(($t.CurrentTemperature/10)-273.15,1)) } } catch { Write-Output 'TEMP=NA' }"],
            text=True, timeout=5
        )
        for ln in out.splitlines():
            if ln.startswith("RAM="):
                ram_used_pct = float(ln.split("=")[1])
            elif ln.startswith("TEMP=") and ln.split("=")[1] != "NA":
                temp_c = float(ln.split("=")[1])
    except Exception:
        pass
    return {"ram_used_pct": ram_used_pct, "temp_c": temp_c}


class TournamentEngine:
    def __init__(self, name: str, exe_path: str, options: Dict[str, str], log_fp):
        self.name = name
        self.exe_path = exe_path
        self.log_fp = log_fp
        self.proc = subprocess.Popen(
            [exe_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self.send("uci")
        self.read_until("uciok", timeout=30.0)
        for k, v in options.items():
            self.send(f"setoption name {k} value {v}")
        self.isready()

    def log(self, msg: str) -> None:
        self.log_fp.write(f"[{self.name}] {msg}\n")

    def send(self, cmd: str) -> None:
        assert self.proc.stdin is not None
        self.log(f">> {cmd}")
        self.proc.stdin.write(cmd + "\n")
        self.proc.stdin.flush()

    def read_until(self, prefix: str, timeout: float = 300.0) -> List[str]:
        assert self.proc.stdout is not None
        lines: List[str] = []
        deadline = time.time() + timeout
        while time.time() < deadline:
            ln = self.proc.stdout.readline()
            if not ln:
                break
            ln = ln.rstrip("\r\n")
            self.log(f"<< {ln}")
            lines.append(ln)
            if ln.startswith(prefix):
                return lines
        raise TimeoutError(f"[{self.name}] Timed out waiting for '{prefix}' after {timeout}s")

    def isready(self) -> None:
        self.send("isready")
        self.read_until("readyok", timeout=60.0)

    def new_game(self) -> None:
        self.send("ucinewgame")
        self.isready()

    def get_fen(self, opening_moves: List[str], played_moves: List[str]) -> str:
        all_moves = opening_moves + played_moves
        cmd = "position startpos"
        if all_moves:
            cmd += " moves " + " ".join(all_moves)
        self.send(cmd)
        self.send("d")
        lines = self.read_until("Checkers:", timeout=15.0)
        for ln in lines:
            if ln.startswith("Fen: "):
                return ln[5:].strip()
        return ""

    def go_clock(self, all_moves: List[str], wtime_ms: int, btime_ms: int, winc_ms: int, binc_ms: int) -> Dict:
        cmd = "position startpos"
        if all_moves:
            cmd += " moves " + " ".join(all_moves)
        self.send(cmd)
        t0 = time.perf_counter()
        self.send(f"go wtime {max(100, wtime_ms)} btime {max(100, btime_ms)} winc {winc_ms} binc {binc_ms}")
        lines = self.read_until("bestmove ", timeout=max(60.0, max(wtime_ms, btime_ms) / 1000.0 + 30.0))
        elapsed_ms = int((time.perf_counter() - t0) * 1000)

        bestmove = lines[-1].split()[1]
        depth = 0
        nodes = 0
        nps = 0
        score_type, score_val = None, None
        sac_parsed: Dict[str, str] = {}

        for ln in lines:
            if ln.startswith("info depth ") and " score " in ln:
                m_d = re.search(r"\bdepth (\d+)", ln)
                m_n = re.search(r"\bnodes (\d+)", ln)
                m_p = re.search(r"\bnps (\d+)", ln)
                m_s = re.search(r"\bscore (cp|mate) (-?\d+)", ln)
                if m_d:
                    depth = max(depth, int(m_d.group(1)))
                if m_n:
                    nodes = int(m_n.group(1))
                if m_p:
                    nps = int(m_p.group(1))
                if m_s:
                    score_type, score_val = m_s.group(1), int(m_s.group(2))
            elif ln.startswith("info string sacrifice "):
                toks = ln.split()
                i = toks.index("sacrifice") + 1
                while i < len(toks) - 1:
                    k = toks[i]
                    if k == "obj_score" and i + 2 < len(toks):
                        sac_parsed[k] = f"{toks[i+1]} {toks[i+2]}"
                        i += 3
                    else:
                        sac_parsed[k] = toks[i + 1]
                        i += 2

        return {
            "bestmove": bestmove,
            "elapsed_ms": elapsed_ms,
            "depth": depth,
            "nodes": nodes,
            "nps": nps,
            "score_type": score_type,
            "score_val": score_val,
            "sac": sac_parsed,
        }

    def close(self) -> None:
        try:
            self.send("quit")
            self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()


def format_pgn(game: Dict, date_str: str) -> str:
    headers = [
        '[Event "SacrificeFish 1.0.1 vs Official Stockfish Tournament"]',
        '[Site "Local Windows x64 (i5-1135G7, 8T, 2048MB Hash)"]',
        f'[Date "{date_str}"]',
        f'[Round "{game["game_num"]}"]',
        f'[White "{game["white"]}"]',
        f'[Black "{game["black"]}"]',
        f'[Result "{game["result"]}"]',
        f'[Opening "{game["opening"]}"]',
        f'[TimeControl "{game["tc"]}"]',
    ]
    moves = game["all_moves"]
    body_parts = []
    for i in range(0, len(moves), 2):
        mn = i // 2 + 1
        pair = f"{mn}. {moves[i]}"
        if i + 1 < len(moves):
            pair += f" {moves[i+1]}"
        body_parts.append(pair)
    body_parts.append(game["result"])
    body = " ".join(body_parts)
    return "\n".join(headers) + "\n\n" + body + "\n\n"


def verify_sacrifices_with_stockfish(sf_exe: str, sac_events: List[Dict], verify_depth: int = 12) -> None:
    if not sac_events:
        return
    print(f"  Verifying {len(sac_events)} sacrifice event(s) with vanilla Stockfish (depth={verify_depth})...")
    with open(os.devnull, "w") as devnull:
        sf = TournamentEngine(
            "VerifierSF",
            sf_exe,
            {"Threads": "4", "Hash": "256", "MultiPV": "1", "Skill Level": "20", "UCI_LimitStrength": "false"},
            devnull,
        )
        try:
            for ev in sac_events:
                fen = ev.get("fen_after", "")
                if not fen:
                    ev["sf_verify_quality"] = "unknown"
                    continue
                sf.send(f"position fen {fen}")
                sf.send(f"go depth {verify_depth}")
                lines = sf.read_until("bestmove ", timeout=60.0)
                st, sv = None, None
                for ln in lines:
                    if ln.startswith("info depth ") and " score " in ln:
                        m = re.search(r"\bscore (cp|mate) (-?\d+)", ln)
                        if m:
                            st, sv = m.group(1), int(m.group(2))
                # Score is from opponent's POV after the sacrifice; invert to SacrificeFish POV
                if st == "mate" and sv is not None:
                    sf_cp = -20000 if sv > 0 else 20000
                    ev["sf_verify_score"] = f"mate {-sv}"
                elif st == "cp" and sv is not None:
                    sf_cp = -sv
                    ev["sf_verify_score"] = f"cp {sf_cp}"
                else:
                    sf_cp = 0
                    ev["sf_verify_score"] = "unknown"

                if sf_cp >= -50:
                    ev["sf_verify_quality"] = "sound"
                elif sf_cp >= -200:
                    ev["sf_verify_quality"] = "speculative"
                else:
                    ev["sf_verify_quality"] = "unsound"
        finally:
            sf.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sf101", default="SacrificeFish-1.0.1.exe")
    ap.add_argument("--stockfish", default=os.path.join("opponent_stockfish", "stockfish.exe"))
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--base-sec", type=float, default=180.0)
    ap.add_argument("--inc-sec", type=float, default=2.0)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--hash-mb", type=int, default=2048)
    ap.add_argument("--verify-depth", type=int, default=10)
    ap.add_argument("--pgn-out", default="tournament_20_games.pgn")
    ap.add_argument("--json-out", default="sacrifice_stats.json")
    ap.add_argument("--csv-out", default="sacrifice_stats.csv")
    args = ap.parse_args()

    os.makedirs("logs/tournament", exist_ok=True)
    date_str = datetime.now().strftime("%Y.%m.%d")
    tc_str = f"{args.base_sec}+{args.inc_sec}"

    sf_opts = {
        "Threads": str(args.threads),
        "Hash": str(args.hash_mb),
        "MultiPV": "1",
        "Skill Level": "20",
        "UCI_LimitStrength": "false",
        "Ponder": "false",
    }
    sac_opts = {
        "SacrificeMode": "Maximum Sacrifice",
        "SacrificeIntensity": "100",
        "SacrificeDepth": "40",
        "Threads": str(args.threads),
        "Hash": str(args.hash_mb),
        "MultiPV": "1",
        "Ponder": "false",
    }

    all_games: List[Dict] = []
    all_sac_events: List[Dict] = []
    pgn_chunks: List[str] = []

    print(f"=== Tournament: SacrificeFish 1.1.0 (MaxSac 3.0) vs Stockfish ===")
    print(f"Games: {args.games} | TC: {tc_str}s | Threads: {args.threads} | Hash: {args.hash_mb} MB | Ponder: OFF\n")

    for g_idx in range(args.games):
        game_num = g_idx + 1
        op_name, _op_fen, op_moves = OPENINGS[(g_idx // 2) % len(OPENINGS)]
        sac_is_white = (g_idx % 2 == 0)
        white_name = "SacrificeFish 1.1.0" if sac_is_white else "Stockfish"
        black_name = "Stockfish" if sac_is_white else "SacrificeFish 1.1.0"

        log_path = os.path.join("logs", "tournament", f"game_{game_num:02d}.log")
        print(f"--- Game {game_num}/{args.games}: {white_name} vs {black_name} [{op_name}] ---")
        sys_start = sample_system_stats()

        with open(log_path, "w", encoding="utf-8") as log_fp:
            # Start engines sequentially (same hardware resources, strictly one game at a time)
            eng_sac = TournamentEngine("SacrificeFish 1.1.0", args.sf101, sac_opts, log_fp)
            eng_sf = TournamentEngine("Stockfish", args.stockfish, sf_opts, log_fp)
            eng_white = eng_sac if sac_is_white else eng_sf
            eng_black = eng_sf if sac_is_white else eng_sac
            eng_sac.new_game()
            eng_sf.new_game()

            wtime_ms = int(args.base_sec * 1000)
            btime_ms = int(args.base_sec * 1000)
            inc_ms = int(args.inc_sec * 1000)

            played_moves: List[str] = []
            sac_events_game: List[Dict] = []
            sac_depths: List[int] = []
            sac_nps: List[int] = []
            sac_nodes_total = 0
            sac_std_nodes = 0
            sac_special_nodes = 0
            sf_depths: List[int] = []
            sf_nps: List[int] = []
            sf_nodes_total = 0

            q_sacs = r_sacs = m_sacs = p_sacs = multi_sacs = accepted = declined = 0
            biggest_sac_mat = 0
            biggest_sac_desc = "none"

            result = "1/2-1/2"
            term = "max_plies"
            win_streak = 0
            draw_streak = 0
            last_score = (None, None)

            try:
                for ply in range(240):
                    is_white_turn = ((len(op_moves) + ply) % 2 == 0)
                    eng = eng_white if is_white_turn else eng_black
                    is_sac_turn = (eng is eng_sac)
                    all_moves = op_moves + played_moves

                    res = eng.go_clock(all_moves, wtime_ms, btime_ms, inc_ms, inc_ms)
                    bm = res["bestmove"]

                    if is_white_turn:
                        wtime_ms = max(0, wtime_ms - res["elapsed_ms"] + inc_ms)
                    else:
                        btime_ms = max(0, btime_ms - res["elapsed_ms"] + inc_ms)

                    if is_sac_turn:
                        if res["depth"] > 0:
                            sac_depths.append(res["depth"])
                        if res["nps"] > 0:
                            sac_nps.append(res["nps"])
                        sac_nodes_total += res["nodes"]
                        sd = res["sac"]
                        if "std_nodes" in sd:
                            sac_std_nodes += int(sd["std_nodes"])
                        if "sac_nodes" in sd:
                            sac_special_nodes += int(sd["sac_nodes"])
                        # Strictly count ONLY actually played ply-0 sacrifices (v1.1.0 played_sac=true)
                        # Fallback to sac_material>=100 only for older binaries lacking played_sac field
                        has_played_field = "played_sac" in sd
                        is_played = (sd.get("played_sac") == "true") if has_played_field else (int(sd.get("sac_material", "0")) >= 100)
                        sm = int(sd.get("played_mat", sd.get("sac_material", "0")))
                        if is_played and sm >= 100 and bm != "(none)":
                            ptype = sd.get("played_type", "none")
                            if has_played_field:
                                if ptype == "queen":
                                    q_sacs += 1
                                elif ptype == "rook":
                                    r_sacs += 1
                                elif ptype in ("minor", "exchange"):
                                    m_sacs += 1
                                elif ptype == "pawn":
                                    p_sacs += 1
                                qs, rs, ms, ps = int(sd.get("q_sac", "0")), int(sd.get("r_sac", "0")), int(sd.get("m_sac", "0")), int(sd.get("p_sac", "0"))
                                if (qs + rs + ms + ps) >= 2:
                                    multi_sacs += 1
                            else:
                                qs = int(sd.get("q_sac", "0"))
                                rs = int(sd.get("r_sac", "0"))
                                ms = int(sd.get("m_sac", "0"))
                                ps = int(sd.get("p_sac", "0"))
                                q_sacs += qs
                                r_sacs += rs
                                m_sacs += ms
                                p_sacs += ps
                                if (qs + rs + ms + ps) >= 2:
                                    multi_sacs += 1
                            ds = sd.get("defense_status", "none")
                            if ds == "accepted":
                                accepted += 1
                            elif ds == "declined":
                                declined += 1
                            if sm > biggest_sac_mat:
                                biggest_sac_mat = sm
                                biggest_sac_desc = f"{bm} ({sd.get('sac_chain', 'none')}, {sm}cp)"
                            fen_before = eng_sf.get_fen(op_moves, played_moves)
                            fen_after = eng_sf.get_fen(op_moves, played_moves + [bm])
                            sac_ev = {
                                "game_num": game_num,
                                "opening": op_name,
                                "color": "White" if sac_is_white else "Black",
                                "move_num": (len(all_moves) // 2) + 1,
                                "move": bm,
                                "sac_material": sm,
                                "sac_score": int(sd.get("sac_score", "0")),
                                "sac_chain": sd.get("sac_chain", "none"),
                                "obj_score": sd.get("obj_score", "unknown"),
                                "best_defense": sd.get("best_defense", "none"),
                                "defense_status": ds,
                                "risk": sd.get("risk", "unknown"),
                                "override": sd.get("override", "false") == "true",
                                "fen_before": fen_before,
                                "fen_after": fen_after,
                                "reason": sd.get("reason", ""),
                            }
                            sac_events_game.append(sac_ev)
                    else:
                        if res["depth"] > 0:
                            sf_depths.append(res["depth"])
                        if res["nps"] > 0:
                            sf_nps.append(res["nps"])
                        sf_nodes_total += res["nodes"]

                    if bm == "(none)" or bm == "0000":
                        if last_score[0] == "mate":
                            result = "0-1" if is_white_turn else "1-0"
                            term = "checkmate"
                        else:
                            result = "1/2-1/2"
                            term = "stalemate"
                        break

                    played_moves.append(bm)
                    last_score = (res["score_type"], res["score_val"])

                    # Check forced mate in 1..2
                    if res["score_type"] == "mate" and res["score_val"] is not None:
                        if 0 < res["score_val"] <= 2:
                            result = "1-0" if is_white_turn else "0-1"
                            term = "mate_adjudicated"
                            break
                        if -2 <= res["score_val"] < 0:
                            result = "0-1" if is_white_turn else "1-0"
                            term = "mate_adjudicated"
                            break

                    # Standard decisive adjudication: >= 1000 cp for 6 consecutive plies
                    if res["score_type"] == "cp" and res["score_val"] is not None:
                        if abs(res["score_val"]) >= 1000:
                            win_streak += 1
                            draw_streak = 0
                            if win_streak >= 6:
                                result = ("1-0" if is_white_turn else "0-1") if res["score_val"] > 0 else ("0-1" if is_white_turn else "1-0")
                                term = "score_adjudicated"
                                break
                        elif abs(res["score_val"]) <= 15 and ply >= 80:
                            draw_streak += 1
                            win_streak = 0
                            if draw_streak >= 14:
                                result = "1/2-1/2"
                                term = "draw_adjudicated"
                                break
                        else:
                            win_streak = 0
                            draw_streak = 0
            finally:
                eng_sac.close()
                eng_sf.close()

        sys_end = sample_system_stats()

        # Independent post-game verification of sacrifices using vanilla Stockfish
        verify_sacrifices_with_stockfish(args.stockfish, sac_events_game, verify_depth=args.verify_depth)
        sound_sacs = sum(1 for e in sac_events_game if e.get("sf_verify_quality") == "sound")
        spec_sacs = sum(1 for e in sac_events_game if e.get("sf_verify_quality") == "speculative")
        unsound_sacs = sum(1 for e in sac_events_game if e.get("sf_verify_quality") == "unsound")
        all_sac_events.extend(sac_events_game)

        sf_result_label = (
            "win" if (result == "1-0" and sac_is_white) or (result == "0-1" and not sac_is_white)
            else "loss" if (result == "0-1" and sac_is_white) or (result == "1-0" and not sac_is_white)
            else "draw"
        )

        game_rec = {
            "game_num": game_num,
            "opening": op_name,
            "white": white_name,
            "black": black_name,
            "sac_color": "White" if sac_is_white else "Black",
            "result": result,
            "sac_outcome": sf_result_label,
            "termination": term,
            "tc": tc_str,
            "plies": len(op_moves) + len(played_moves),
            "moves_count": (len(op_moves) + len(played_moves) + 1) // 2,
            "all_moves": op_moves + played_moves,
            "q_sacs": q_sacs,
            "r_sacs": r_sacs,
            "m_sacs": m_sacs,
            "p_sacs": p_sacs,
            "multi_sacs": multi_sacs,
            "sac_events_total": len(sac_events_game),
            "accepted": accepted,
            "declined": declined,
            "sound_sacs": sound_sacs,
            "speculative_sacs": spec_sacs,
            "unsound_sacs": unsound_sacs,
            "biggest_sac": biggest_sac_desc,
            "biggest_sac_mat": biggest_sac_mat,
            "sac_avg_nps": sum(sac_nps) // max(1, len(sac_nps)),
            "sac_max_nps": max(sac_nps, default=0),
            "sac_avg_depth": round(sum(sac_depths) / max(1, len(sac_depths)), 2),
            "sac_total_nodes": sac_nodes_total,
            "sac_std_nodes": sac_std_nodes,
            "sac_special_nodes": sac_special_nodes,
            "sf_avg_nps": sum(sf_nps) // max(1, len(sf_nps)),
            "sf_max_nps": max(sf_nps, default=0),
            "sf_avg_depth": round(sum(sf_depths) / max(1, len(sf_depths)), 2),
            "sf_total_nodes": sf_nodes_total,
            "ram_used_pct_start": sys_start["ram_used_pct"],
            "ram_used_pct_end": sys_end["ram_used_pct"],
            "temp_c_end": sys_end["temp_c"],
        }
        all_games.append(game_rec)
        pgn_chunks.append(format_pgn(game_rec, date_str))

        print(
            f"  Result: {result} ({sf_result_label}, {term}) | Moves: {game_rec['moves_count']} "
            f"| Sacs: {len(sac_events_game)} (Q:{q_sacs} R:{r_sacs} M:{m_sacs} P:{p_sacs}, sound:{sound_sacs} unsound:{unsound_sacs}) "
            f"| AvgNPS: {game_rec['sac_avg_nps']:,} | RAM: {sys_end['ram_used_pct']}% | Temp: {sys_end['temp_c']}"
        )

        # Save incremental outputs after EVERY game (never lose progress!)
        with open(args.pgn_out, "w", encoding="utf-8") as f:
            f.write("".join(pgn_chunks))

        top10 = sorted(all_sac_events, key=lambda e: (e["sac_score"], e["sac_material"]), reverse=True)[:10]
        summary = {
            "games_completed": len(all_games),
            "time_control": tc_str,
            "threads": args.threads,
            "hash_mb": args.hash_mb,
            "wins": sum(1 for g in all_games if g["sac_outcome"] == "win"),
            "draws": sum(1 for g in all_games if g["sac_outcome"] == "draw"),
            "losses": sum(1 for g in all_games if g["sac_outcome"] == "loss"),
            "games": all_games,
            "top_10_sacrifices": top10,
            "all_sacrifice_events": all_sac_events,
        }
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)

        if all_games:
            fieldnames = [k for k in all_games[0].keys() if k != "all_moves"]
            with open(args.csv_out, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=fieldnames)
                w.writeheader()
                for g in all_games:
                    row = {k: v for k, v in g.items() if k != "all_moves"}
                    w.writerow(row)

    wins = sum(1 for g in all_games if g["sac_outcome"] == "win")
    draws = sum(1 for g in all_games if g["sac_outcome"] == "draw")
    losses = sum(1 for g in all_games if g["sac_outcome"] == "loss")
    print(f"\n=== TOURNAMENT COMPLETE: W={wins} D={draws} L={losses} ===")
    print(f"PGN: {args.pgn_out} | JSON: {args.json_out} | CSV: {args.csv_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
