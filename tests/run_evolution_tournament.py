#!/usr/bin/env python3
"""
SacrificeFish 1.2.0 Crash-Resumable Staged Tournament Runner
- Supports Stockfish 16, 17, 18, 19 (unmodified official binaries from opponents/manifest.json)
- Runs strictly 1 game at a time, Ponder OFF, equal Threads & Hash
- Paired balanced openings (colors swapped) + separate sacrificial/tactical opening suite
- Crash-resumable: saves full state, clean unannotated SAN PGNs (ready for Chess.com Game Review),
  annotated JSON, CSV, and per-game UCI logs after EVERY single game
- Post-game independent Stockfish 19 verification (`sf_before_cp`, `#2 alt`, `sf_after_cp`,
  `sf_eval_drop`) classifying into sound_safe, sound_risky, speculative, unsound, brilliant_candidate
- Computes all Section 14 metrics with explicit numerators/denominators + 95% Wilson CI
"""

import argparse
import csv
import json
import math
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import chess
import chess.pgn


BALANCED_OPENINGS: List[Tuple[str, List[str]]] = [
    ("Italian Giuoco Piano", ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5"]),
    ("Ruy Lopez Morphy", ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6"]),
    ("Sicilian Najdorf", ["e2e4", "c7c5", "g1f3", "d7d6", "d2d4", "c5d4", "f3d4", "g8f6", "b1c3", "a7a6"]),
    ("Sicilian Dragon", ["e2e4", "c7c5", "g1f3", "d7d6", "d2d4", "c5d4", "f3d4", "g8f6", "b1c3", "g7g6"]),
    ("French Winawer", ["e2e4", "e7e6", "d2d4", "d7d5", "b1c3", "f8b4"]),
    ("Caro-Kann Classical", ["e2e4", "c7c6", "d2d4", "d7d5", "b1c3", "d5e4", "c3e4", "c8f5"]),
    ("Queen's Gambit Declined", ["d2d4", "d7d5", "c2c4", "e7e6", "b1c3", "g8f6"]),
    ("Slav Defense", ["d2d4", "d7d5", "c2c4", "c7c6", "g1f3", "g8f6", "b1c3"]),
    ("King's Indian Classical", ["d2d4", "g8f6", "c2c4", "g7g6", "b1c3", "f8g7", "e2e4", "d7d6"]),
    ("Nimzo-Indian Defense", ["d2d4", "g8f6", "c2c4", "e7e6", "b1c3", "f8b4"]),
]

TACTICAL_OPENINGS: List[Tuple[str, List[str]]] = [
    ("King's Gambit Accepted", ["e2e4", "e7e5", "f2f4", "e5f4", "g1f3"]),
    ("Evans Gambit", ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "b2b4", "c5b4"]),
    ("Danish Gambit", ["e2e4", "e7e5", "d2d4", "e5d4", "c2c3", "d4c3"]),
    ("Benko Gambit", ["d2d4", "g8f6", "c2c4", "c7c5", "d4d5", "b7b5"]),
    ("Smith-Morra Gambit", ["e2e4", "c7c5", "d2d4", "c5d4", "c2c3", "d4c3"]),
]


def wilson_ci(wins_eq: float, n: int, z: float = 1.96) -> Tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = wins_eq / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n) / denom
    return (round(max(0.0, center - half) * 100.0, 1), round(min(1.0, center + half) * 100.0, 1))


def sample_sys() -> Dict[str, Optional[float]]:
    ram_pct = None
    temp_c = None
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command",
             "$os=Get-CimInstance Win32_OperatingSystem; "
             "Write-Output ('RAM=' + [math]::Round((($os.TotalVisibleMemorySize-$os.FreePhysicalMemory)/$os.TotalVisibleMemorySize)*100,1)); "
             "try { $t=Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction Stop | Select-Object -First 1; "
             "if ($t) { Write-Output ('TEMP=' + [math]::Round(($t.CurrentTemperature/10)-273.15,1)) } } catch { Write-Output 'TEMP=NA' }"],
            text=True, timeout=5
        )
        for ln in out.splitlines():
            if ln.startswith("RAM="):
                ram_pct = float(ln.split("=")[1])
            elif ln.startswith("TEMP=") and ln.split("=")[1] != "NA":
                temp_c = float(ln.split("=")[1])
    except Exception:
        pass
    return {"ram_pct": ram_pct, "temp_c": temp_c}


class UCIMatchEngine:
    def __init__(self, name: str, exe: str, opts: Dict[str, str], log_fp):
        self.name = name
        self.log_fp = log_fp
        self.proc = subprocess.Popen(
            [exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1
        )
        self.send("uci")
        self.read_until("uciok", 30.0)
        for k, v in opts.items():
            self.send(f"setoption name {k} value {v}")
        self.isready()

    def send(self, cmd: str) -> None:
        assert self.proc.stdin is not None
        if self.log_fp:
            self.log_fp.write(f"[{self.name}] >> {cmd}\n")
        self.proc.stdin.write(cmd + "\n")
        self.proc.stdin.flush()

    def read_until(self, prefix: str, timeout: float = 300.0) -> List[str]:
        assert self.proc.stdout is not None
        lines = []
        deadline = time.time() + timeout
        while time.time() < deadline:
            ln = self.proc.stdout.readline()
            if not ln:
                break
            ln = ln.rstrip("\r\n")
            if self.log_fp:
                self.log_fp.write(f"[{self.name}] << {ln}\n")
            lines.append(ln)
            if ln.startswith(prefix):
                return lines
        raise TimeoutError(f"[{self.name}] timeout waiting for {prefix}")

    def isready(self) -> None:
        self.send("isready")
        self.read_until("readyok", 60.0)

    def new_game(self) -> None:
        self.send("ucinewgame")
        self.isready()

    def go_clock(self, all_moves: List[str], wtime_ms: int, btime_ms: int, inc_ms: int) -> Dict:
        cmd = "position startpos" + (" moves " + " ".join(all_moves) if all_moves else "")
        self.send(cmd)
        t0 = time.perf_counter()
        self.send(f"go wtime {max(100, wtime_ms)} btime {max(100, btime_ms)} winc {inc_ms} binc {inc_ms}")
        lines = self.read_until("bestmove ", max(60.0, max(wtime_ms, btime_ms) / 1000.0 + 30.0))
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        bm = lines[-1].split()[1]
        depth = nodes = nps = 0
        st, sv = None, None
        sac_d: Dict[str, str] = {}
        for ln in lines:
            if ln.startswith("info depth ") and " score " in ln:
                md = re.search(r"\bdepth (\d+)", ln)
                mn = re.search(r"\bnodes (\d+)", ln)
                mp = re.search(r"\bnps (\d+)", ln)
                ms = re.search(r"\bscore (cp|mate) (-?\d+)", ln)
                if md:
                    depth = max(depth, int(md.group(1)))
                if mn:
                    nodes = int(mn.group(1))
                if mp:
                    nps = int(mp.group(1))
                if ms:
                    st, sv = ms.group(1), int(ms.group(2))
            elif ln.startswith("info string sacrifice "):
                toks = ln.split()
                i = toks.index("sacrifice") + 1
                while i < len(toks) - 1:
                    k = toks[i]
                    if k == "obj_score" and i + 2 < len(toks):
                        sac_d[k] = f"{toks[i+1]} {toks[i+2]}"
                        i += 3
                    else:
                        sac_d[k] = toks[i + 1]
                        i += 2
        return {"bestmove": bm, "elapsed_ms": elapsed_ms, "depth": depth, "nodes": nodes, "nps": nps, "st": st, "sv": sv, "sac": sac_d}

    def verify_multipv2_and_after(self, fen: str, mv_uci: str, depth: int = 10) -> Dict:
        self.send("setoption name MultiPV value 2")
        self.isready()
        self.send(f"position fen {fen}")
        self.send(f"go depth {depth}")
        lines1 = self.read_until("bestmove ")
        pvs: Dict[int, Tuple[int, str]] = {}
        for ln in lines1:
            if ln.startswith("info depth ") and " score " in ln and " pv " in ln:
                mpv = re.search(r"\bmultipv (\d+)", ln)
                ms = re.search(r"\bscore (cp|mate) (-?\d+)", ln)
                mp = re.search(r"\bpv (\S+)", ln)
                if ms and mp:
                    idx = int(mpv.group(1)) if mpv else 1
                    st, sv = ms.group(1), int(ms.group(2))
                    cp = (20000 - abs(sv) * 10) if (st == "mate" and sv > 0) else ((-20000 + abs(sv) * 10) if st == "mate" else sv)
                    pvs[idx] = (cp, mp.group(1))
        self.send("setoption name MultiPV value 1")
        self.isready()
        self.send(f"position fen {fen} moves {mv_uci}")
        self.send(f"go depth {depth}")
        lines2 = self.read_until("bestmove ")
        opp_best = lines2[-1].split()[1] if lines2 else ""
        aft_cp = 0
        for ln in lines2:
            if ln.startswith("info depth ") and " score " in ln:
                ms = re.search(r"\bscore (cp|mate) (-?\d+)", ln)
                if ms:
                    st, sv = ms.group(1), int(ms.group(2))
                    aft_cp = (20000 - abs(sv) * 10) if (st == "mate" and sv > 0) else ((-20000 + abs(sv) * 10) if st == "mate" else sv)
        aft_cp = -aft_cp  # Mover POV
        b1_cp, b1_mv = pvs.get(1, (0, ""))
        b2_cp, _ = pvs.get(2, (b1_cp, b1_mv))
        alt_cp = b2_cp if b1_mv == mv_uci else b1_cp
        drop = b1_cp - aft_cp
        return {"before_cp": b1_cp, "before_best": b1_mv, "alt_cp": alt_cp, "after_cp": aft_cp, "eval_drop": drop, "opp_best": opp_best}

    def close(self) -> None:
        try:
            self.send("quit")
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def to_clean_san_pgn(game_rec: Dict, date_str: str) -> str:
    """Export 100% clean, unannotated standard SAN PGN suitable for Chess.com Game Review."""
    g = chess.pgn.Game()
    g.headers["Event"] = game_rec.get("event", "SacrificeFish vs Stockfish")
    g.headers["Site"] = "Local Windows x64"
    g.headers["Date"] = date_str
    g.headers["Round"] = str(game_rec["game_num"])
    g.headers["White"] = game_rec["white"]
    g.headers["Black"] = game_rec["black"]
    g.headers["Result"] = game_rec["result"]
    g.headers["Opening"] = game_rec["opening"]
    g.headers["TimeControl"] = game_rec["tc"]

    node = g
    board = chess.Board()
    for uci in game_rec["all_moves"]:
        mv = chess.Move.from_uci(uci)
        if mv not in board.legal_moves:
            break
        node = node.add_variation(mv)
        board.push(mv)
    exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=False)
    return g.accept(exporter) + "\n\n"


def compute_stage_summary(games: List[Dict], all_sacs: List[Dict]) -> Dict:
    n = len(games)
    w = sum(1 for g in games if g["sac_outcome"] == "win")
    d = sum(1 for g in games if g["sac_outcome"] == "draw")
    l = sum(1 for g in games if g["sac_outcome"] == "loss")
    pts = w + 0.5 * d
    ci_lo, ci_hi = wilson_ci(pts, n)

    tot_sacs = len(all_sacs)
    sound_safe = sum(1 for e in all_sacs if e.get("sf19_cat") == "sound_safe")
    sound_risky = sum(1 for e in all_sacs if e.get("sf19_cat") == "sound_risky")
    speculative = sum(1 for e in all_sacs if e.get("sf19_cat") == "speculative")
    unsound = sum(1 for e in all_sacs if e.get("sf19_cat") == "unsound")
    bril_cands = sum(1 for e in all_sacs if e.get("sf19_brilliant_cand"))
    sound_total = sound_safe + sound_risky

    return {
        "games": n,
        "wins": w,
        "draws": d,
        "losses": l,
        "points": pts,
        "win_rate_pct": round(w * 100.0 / max(1, n), 1),
        "score_pct": round(pts * 100.0 / max(1, n), 1),
        "score_95_wilson_ci": [ci_lo, ci_hi],
        "games_with_sac": sum(1 for g in games if g["played_sacs"] > 0),
        "games_with_sac_pct": round(sum(1 for g in games if g["played_sacs"] > 0) * 100.0 / max(1, n), 1),
        "wins_with_sac": sum(1 for g in games if g["sac_outcome"] == "win" and g["played_sacs"] > 0),
        "total_played_sacs": tot_sacs,
        "sacs_per_game": round(tot_sacs / max(1, n), 2),
        "sound_sacs": sound_total,
        "sound_sacs_per_game": round(sound_total / max(1, n), 2),
        "sound_safe": sound_safe,
        "sound_risky": sound_risky,
        "speculative": speculative,
        "unsound": unsound,
        "sound_accuracy_pct": round(sound_total * 100.0 / tot_sacs, 1) if tot_sacs else 0.0,
        "sound_risky_pct": round(sound_risky * 100.0 / tot_sacs, 1) if tot_sacs else 0.0,
        "speculative_pct": round(speculative * 100.0 / tot_sacs, 1) if tot_sacs else 0.0,
        "unsound_pct": round(unsound * 100.0 / tot_sacs, 1) if tot_sacs else 0.0,
        "brilliant_candidates": bril_cands,
        "brilliant_per_game": round(bril_cands / max(1, n), 2),
        "q_sacs": sum(g["q_sacs"] for g in games),
        "r_sacs": sum(g["r_sacs"] for g in games),
        "m_sacs": sum(g["m_sacs"] for g in games),
        "p_sacs": sum(g["p_sacs"] for g in games),
        "multi_sacs": sum(g["multi_sacs"] for g in games),
        "avg_sac_material": round(sum(e["sac_material"] for e in all_sacs) / max(1, tot_sacs), 1) if tot_sacs else 0.0,
        "avg_game_moves": round(sum(g["moves_count"] for g in games) / max(1, n), 1),
        "avg_nps": sum(g["sac_avg_nps"] for g in games) // max(1, n),
        "max_nps": max((g["sac_max_nps"] for g in games), default=0),
        "avg_depth": round(sum(g["sac_avg_depth"] for g in games) / max(1, n), 2),
        "total_nodes": sum(g["sac_total_nodes"] for g in games),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage-id", required=True)
    ap.add_argument("--engine-name", default="SacrificeFish 1.2.0")
    ap.add_argument("--engine-exe", required=True)
    ap.add_argument("--opponent", choices=["sf16", "sf17", "sf18", "sf19"], required=True)
    ap.add_argument("--games", type=int, default=10)
    ap.add_argument("--base-sec", type=float, default=15.0)
    ap.add_argument("--inc-sec", type=float, default=0.3)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--hash-mb", type=int, default=512)
    ap.add_argument("--verify-depth", type=int, default=10)
    ap.add_argument("--openings", choices=["balanced", "tactical"], default="balanced")
    ap.add_argument("--sac-mode", default="Maximum Sacrifice")
    args = ap.parse_args()

    manifest = json.load(open(os.path.join("opponents", "manifest.json"), encoding="utf-8"))
    opp_info = manifest[args.opponent]
    opp_exe = opp_info["exe"]
    opp_label = opp_info["id_name"]
    sf19_exe = manifest["sf19"]["exe"]

    os.makedirs(os.path.join("evolution", "stages"), exist_ok=True)
    os.makedirs(os.path.join("evolution", "clean_pgns"), exist_ok=True)
    os.makedirs(os.path.join("evolution", "logs", args.stage_id), exist_ok=True)

    state_path = os.path.join("evolution", "stages", f"{args.stage_id}_state.json")
    clean_pgn_path = os.path.join("evolution", "clean_pgns", f"{args.stage_id}.pgn")
    csv_path = os.path.join("evolution", "stages", f"{args.stage_id}.csv")

    games: List[Dict] = []
    all_sacs: List[Dict] = []
    if os.path.isfile(state_path):
        saved = json.load(open(state_path, encoding="utf-8"))
        games = saved.get("games", [])
        all_sacs = saved.get("all_sacrifices", [])
        print(f"Resuming {args.stage_id}: {len(games)}/{args.games} games already completed.")

    openings_pool = BALANCED_OPENINGS if args.openings == "balanced" else TACTICAL_OPENINGS
    tc_str = f"{args.base_sec}+{args.inc_sec}"
    date_str = datetime.now().strftime("%Y.%m.%d")

    opp_opts = {
        "Threads": str(args.threads),
        "Hash": str(args.hash_mb),
        "MultiPV": "1",
        "Skill Level": "20",
        "UCI_LimitStrength": "false",
        "Ponder": "false",
    }
    sac_opts = {
        "SacrificeMode": args.sac_mode,
        "SacrificeIntensity": "100",
        "SacrificeDepth": "40",
        "Threads": str(args.threads),
        "Hash": str(args.hash_mb),
        "MultiPV": "1",
        "Ponder": "false",
    }

    start_idx = len(games)
    for g_idx in range(start_idx, args.games):
        game_num = g_idx + 1
        op_name, op_moves = openings_pool[(g_idx // 2) % len(openings_pool)]
        sac_is_white = (g_idx % 2 == 0)
        w_name = args.engine_name if sac_is_white else opp_label
        b_name = opp_label if sac_is_white else args.engine_name

        print(f"[{args.stage_id}] Game {game_num}/{args.games}: {w_name} vs {b_name} [{op_name}]...")
        log_fp = open(os.path.join("evolution", "logs", args.stage_id, f"game_{game_num:02d}.log"), "w", encoding="utf-8")

        eng_sac = UCIMatchEngine(args.engine_name, args.engine_exe, sac_opts, log_fp)
        eng_opp = UCIMatchEngine(opp_label, opp_exe, opp_opts, log_fp)
        eng_w = eng_sac if sac_is_white else eng_opp
        eng_b = eng_opp if sac_is_white else eng_sac
        eng_sac.new_game()
        eng_opp.new_game()

        wtime_ms = int(args.base_sec * 1000)
        btime_ms = int(args.base_sec * 1000)
        inc_ms = int(args.inc_sec * 1000)

        board = chess.Board()
        for u in op_moves:
            board.push(chess.Move.from_uci(u))

        played_moves: List[str] = []
        game_sacs: List[Dict] = []
        sac_depths, sac_nps = [], []
        sac_nodes_tot = 0
        q_s = r_s = m_s = p_s = multi_s = acc_s = dec_s = 0
        result = "1/2-1/2"
        term = "max_plies"
        win_streak = draw_streak = 0
        last_score = (None, None)

        try:
            for ply in range(240):
                if board.is_game_over(claim_draw=True):
                    res_obj = board.outcome(claim_draw=True)
                    result = res_obj.result() if res_obj else "1/2-1/2"
                    term = str(res_obj.termination.name).lower() if res_obj else "rule_draw"
                    break

                is_w = (board.turn == chess.WHITE)
                eng = eng_w if is_w else eng_b
                is_sac_turn = (eng is eng_sac)
                all_mv = op_moves + played_moves

                res = eng.go_clock(all_mv, wtime_ms, btime_ms, inc_ms)
                bm = res["bestmove"]
                if is_w:
                    wtime_ms = max(0, wtime_ms - res["elapsed_ms"] + inc_ms)
                else:
                    btime_ms = max(0, btime_ms - res["elapsed_ms"] + inc_ms)

                if is_sac_turn:
                    if res["depth"] > 0:
                        sac_depths.append(res["depth"])
                    if res["nps"] > 0:
                        sac_nps.append(res["nps"])
                    sac_nodes_tot += res["nodes"]
                    sd = res["sac"]
                    has_played = "played_sac" in sd
                    is_played = (sd.get("played_sac") == "true") if has_played else (int(sd.get("sac_material", "0")) >= 100)
                    sm = int(sd.get("played_mat", sd.get("sac_material", "0")))
                    if is_played and sm >= 100 and bm not in ("(none)", "0000") and sd.get("reason", "") not in ("rejected_losing_sacrifice", "rejected_aimless_blunder"):
                        ptype = sd.get("played_type", "none")
                        if ptype == "queen":
                            q_s += 1
                        elif ptype == "rook":
                            r_s += 1
                        elif ptype in ("minor", "exchange"):
                            m_s += 1
                        elif ptype == "pawn":
                            p_s += 1
                        else:
                            q_s += int(sd.get("q_sac", "0"))
                            r_s += int(sd.get("r_sac", "0"))
                            m_s += int(sd.get("m_sac", "0"))
                            p_s += int(sd.get("p_sac", "0"))
                        if (int(sd.get("q_sac", "0")) + int(sd.get("r_sac", "0")) + int(sd.get("m_sac", "0")) + int(sd.get("p_sac", "0"))) >= 2:
                            multi_s += 1
                        ds = sd.get("defense_status", "none")
                        if ds == "accepted":
                            acc_s += 1
                        elif ds == "declined":
                            dec_s += 1
                        game_sacs.append({
                            "stage_id": args.stage_id,
                            "game_num": game_num,
                            "opponent": opp_label,
                            "opening": op_name,
                            "color": "White" if sac_is_white else "Black",
                            "move_num": board.fullmove_number,
                            "move": bm,
                            "san": board.san(chess.Move.from_uci(bm)),
                            "sac_type": ptype,
                            "sac_material": sm,
                            "sac_score": int(sd.get("sac_score", "0")),
                            "sac_chain": sd.get("sac_chain", "none"),
                            "engine_risk_cat": sd.get("risk_cat", "unknown"),
                            "engine_brilliant_cand": sd.get("brilliant_cand", "false") == "true",
                            "obj_score": sd.get("obj_score", "unknown"),
                            "defense_status": ds,
                            "override": sd.get("override", "false") == "true",
                            "fen_before": board.fen(),
                            "reason": sd.get("reason", ""),
                        })

                if bm in ("(none)", "0000"):
                    if last_score[0] == "mate":
                        result = "0-1" if is_w else "1-0"
                        term = "checkmate"
                    else:
                        result = "1/2-1/2"
                        term = "stalemate"
                    break

                mv_obj = chess.Move.from_uci(bm)
                board.push(mv_obj)
                played_moves.append(bm)
                last_score = (res["st"], res["sv"])

                if res["st"] == "mate" and res["sv"] is not None:
                    if 0 < res["sv"] <= 2:
                        result = "1-0" if is_w else "0-1"
                        term = "mate_adjudicated"
                        break
                    if -2 <= res["sv"] < 0:
                        result = "0-1" if is_w else "1-0"
                        term = "mate_adjudicated"
                        break

                if res["st"] == "cp" and res["sv"] is not None:
                    if abs(res["sv"]) >= 1000:
                        win_streak += 1
                        draw_streak = 0
                        if win_streak >= 6:
                            result = ("1-0" if is_w else "0-1") if res["sv"] > 0 else ("0-1" if is_w else "1-0")
                            term = "score_adjudicated"
                            break
                    elif abs(res["sv"]) <= 15 and ply >= 80:
                        draw_streak += 1
                        win_streak = 0
                        if draw_streak >= 14:
                            result = "1/2-1/2"
                            term = "draw_adjudicated"
                            break
                    else:
                        win_streak = draw_streak = 0
        finally:
            eng_sac.close()
            eng_opp.close()
            log_fp.close()

        # Post-game independent SF19 verification for EVERY played sacrifice
        if game_sacs:
            ver = UCIMatchEngine("SF19-Verifier", sf19_exe, {"Threads": "2", "Hash": "64"}, None)
            try:
                for ev in game_sacs:
                    v = ver.verify_multipv2_and_after(ev["fen_before"], ev["move"], depth=args.verify_depth)
                    ev.update({
                        "sf19_before_cp": v["before_cp"],
                        "sf19_alt_cp": v["alt_cp"],
                        "sf19_after_cp": v["after_cp"],
                        "sf19_eval_drop": v["eval_drop"],
                        "sf19_opp_best": v["opp_best"],
                    })
                    drop = v["eval_drop"]
                    aft = v["after_cp"]
                    alt = v["alt_cp"]
                    mat = ev["sac_material"]
                    if drop <= 25 and v["before_cp"] < -150:
                        ev["sf19_cat"] = "sound_safe"
                    elif drop <= 35 and mat < 350 and aft >= -50:
                        ev["sf19_cat"] = "sound_safe"
                    elif drop <= 60 and aft >= -80:
                        ev["sf19_cat"] = "sound_risky"
                    elif drop <= 130 and aft >= -150:
                        ev["sf19_cat"] = "speculative"
                    else:
                        ev["sf19_cat"] = "unsound"

                    ev["sf19_brilliant_cand"] = (
                        mat >= 250 and drop <= 30 and aft >= -40 and (alt <= 420 or aft >= 15000)
                    )
            finally:
                ver.close()

        all_sacs.extend(game_sacs)
        sys_now = sample_sys()
        outcome = (
            "win" if (result == "1-0" and sac_is_white) or (result == "0-1" and not sac_is_white)
            else "loss" if (result == "0-1" and sac_is_white) or (result == "1-0" and not sac_is_white)
            else "draw"
        )

        rec = {
            "game_num": game_num,
            "event": f"SacrificeFish Evolution ({args.stage_id})",
            "opening": op_name,
            "white": w_name,
            "black": b_name,
            "sac_color": "White" if sac_is_white else "Black",
            "result": result,
            "sac_outcome": outcome,
            "termination": term,
            "tc": tc_str,
            "moves_count": (len(op_moves) + len(played_moves) + 1) // 2,
            "all_moves": op_moves + played_moves,
            "played_sacs": len(game_sacs),
            "q_sacs": q_s,
            "r_sacs": r_s,
            "m_sacs": m_s,
            "p_sacs": p_s,
            "multi_sacs": multi_s,
            "accepted": acc_s,
            "declined": dec_s,
            "sound_safe": sum(1 for e in game_sacs if e.get("sf19_cat") == "sound_safe"),
            "sound_risky": sum(1 for e in game_sacs if e.get("sf19_cat") == "sound_risky"),
            "speculative": sum(1 for e in game_sacs if e.get("sf19_cat") == "speculative"),
            "unsound": sum(1 for e in game_sacs if e.get("sf19_cat") == "unsound"),
            "brilliant_cands": sum(1 for e in game_sacs if e.get("sf19_brilliant_cand")),
            "sac_avg_nps": sum(sac_nps) // max(1, len(sac_nps)),
            "sac_max_nps": max(sac_nps, default=0),
            "sac_avg_depth": round(sum(sac_depths) / max(1, len(sac_depths)), 2),
            "sac_total_nodes": sac_nodes_tot,
            "ram_pct": sys_now["ram_pct"],
            "temp_c": sys_now["temp_c"],
        }
        games.append(rec)

        print(
            f"  => {result} ({outcome}, {term}) | Moves={rec['moves_count']} | Sacs={rec['played_sacs']} "
            f"(safe:{rec['sound_safe']} risky:{rec['sound_risky']} spec:{rec['speculative']} uns:{rec['unsound']} bril:{rec['brilliant_cands']}) "
            f"| NPS={rec['sac_avg_nps']:,}"
        )

        # Save crash-resumable state + clean unannotated SAN PGN + CSV after EVERY game
        summary = compute_stage_summary(games, all_sacs)
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump({"stage_id": args.stage_id, "engine": args.engine_name, "opponent": opp_label, "tc": tc_str, "threads": args.threads, "hash_mb": args.hash_mb, "summary": summary, "games": games, "all_sacrifices": all_sacs}, f, indent=2)

        with open(clean_pgn_path, "w", encoding="utf-8") as f:
            for g in games:
                f.write(to_clean_san_pgn(g, date_str))

        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            fn = [k for k in games[0].keys() if k != "all_moves"]
            w = csv.DictWriter(f, fieldnames=fn)
            w.writeheader()
            for g in games:
                w.writerow({k: v for k, v in g.items() if k != "all_moves"})

    print(f"\n=== Stage {args.stage_id} Complete ===")
    print(json.dumps(compute_stage_summary(games, all_sacs), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
