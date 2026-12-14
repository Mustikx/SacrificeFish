#!/usr/bin/env python3
"""Compact, fair UCI match runner for SacrificeFish 2.0 (python-chess for the rules).

Both engines get identical Threads/Hash/TC, Ponder off, no Syzygy. Each opening is played twice
with colours reversed. Records W/D/L, score, Elo estimate with 95% CI, sacrifice statistics from
SacrificeFish's `info string sacrifice` lines, average NPS and depth.

Usage:
  python scripts/match_v2.py --a results/sf2dev.exe --a-mode Balanced --b opponents/sf19/... \
      --games 10 --tc 5+0.05 --out results/matches/balanced_vs_sf19.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

import chess
import chess.pgn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sfv2_common import UCI, parse_search  # noqa: E402

OPENINGS = [  # balanced, well-known 4-6 ply starts (public domain move sequences)
    ("Italian", "e2e4 e7e5 g1f3 b8c6 f1c4 f8c5"),
    ("Sicilian Najdorf", "e2e4 c7c5 g1f3 d7d6 d2d4 c5d4"),
    ("French", "e2e4 e7e6 d2d4 d7d5 b1c3 g8f6"),
    ("Caro-Kann", "e2e4 c7c6 d2d4 d7d5 e4e5 c8f5"),
    ("QGD", "d2d4 d7d5 c2c4 e7e6 b1c3 g8f6"),
    ("Slav", "d2d4 d7d5 c2c4 c7c6 g1f3 g8f6"),
    ("KID", "d2d4 g8f6 c2c4 g7g6 b1c3 f8g7"),
    ("Nimzo", "d2d4 g8f6 c2c4 e7e6 b1c3 f8b4"),
    ("English", "c2c4 e7e5 b1c3 g8f6 g1f3 b8c6"),
    ("Ruy Lopez", "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6"),
    ("Scandinavian", "e2e4 d7d5 e4d5 d8d5 b1c3 d5a5"),
    ("London", "d2d4 d7d5 g1f3 g8f6 c1f4 e7e6"),
] + [(n, m) for n, m in (
    ("Petroff", "e2e4 e7e5 g1f3 g8f6 f3e5 d7d6"), ("Scotch", "e2e4 e7e5 g1f3 b8c6 d2d4 e5d4"),
    ("Vienna", "e2e4 e7e5 b1c3 g8f6 f2f4 d7d5"), ("KGA", "e2e4 e7e5 f2f4 e5f4 g1f3 g7g5"),
    ("Dragon", "e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 g7g6"),
    ("Sveshnikov", "e2e4 c7c5 g1f3 b8c6 d2d4 c5d4 f3d4 g8f6 b1c3 e7e5"),
    ("Alapin", "e2e4 c7c5 c2c3 d7d5 e4d5 d8d5"), ("Pirc", "e2e4 d7d6 d2d4 g8f6 b1c3 g7g6"),
    ("Alekhine", "e2e4 g8f6 e4e5 f6d5 d2d4 d7d6"), ("Modern", "e2e4 g7g6 d2d4 f8g7 b1c3 d7d6"),
    ("Grunfeld", "d2d4 g8f6 c2c4 g7g6 b1c3 d7d5"), ("Benoni", "d2d4 g8f6 c2c4 c7c5 d4d5 e7e6"),
    ("Benko", "d2d4 g8f6 c2c4 c7c5 d4d5 b7b5"), ("Dutch", "d2d4 f7f5 g2g3 g8f6 f1g2 g7g6"),
    ("Catalan", "d2d4 g8f6 c2c4 e7e6 g2g3 d7d5"), ("QID", "d2d4 g8f6 c2c4 e7e6 g1f3 b7b6"),
    ("Bogo", "d2d4 g8f6 c2c4 e7e6 g1f3 f8b4"), ("QGA", "d2d4 d7d5 c2c4 d5c4 g1f3 g8f6"),
    ("Semi-Slav", "d2d4 d7d5 c2c4 c7c6 b1c3 e7e6"), ("Reti", "g1f3 d7d5 c2c4 e7e6 g2g3 g8f6"),
    ("Bird", "f2f4 d7d5 g1f3 g8f6 e2e3 g7g6"), ("Larsen", "b2b3 e7e5 c1b2 b8c6 e2e3 d7d5"),
)]


def sprt_llr(w: int, d: int, l: int, elo0: float = -10.0, elo1: float = 30.0) -> float:
    """Trinomial SPRT log-likelihood ratio (normal approximation)."""
    n = w + d + l
    if n < 2:
        return 0.0
    s = (w + 0.5 * d) / n
    var = max((w * (1 - s) ** 2 + d * (0.5 - s) ** 2 + l * s ** 2) / n, 1e-3)
    s0, s1 = (1 / (1 + 10 ** (-e / 400)) for e in (elo0, elo1))
    return round(n * (s1 - s0) * (2 * s - s0 - s1) / (2 * var), 2)


def elo(score: float, n: int):
    if n == 0:
        return 0.0, 0.0, 0.0
    p = min(max(score / n, 1e-3), 1 - 1e-3)
    e = -400 * math.log10(1 / p - 1)
    return e, p


def elo_ci(w: int, d: int, l: int):
    n = w + d + l
    if n == 0:
        return None
    s = (w + 0.5 * d) / n
    var = (w * (1 - s) ** 2 + d * (0.5 - s) ** 2 + l * (0 - s) ** 2) / n
    se = math.sqrt(var / n) if n > 1 else 0.5
    to_elo = lambda p: -400 * math.log10(1 / min(max(p, 1e-3), 1 - 1e-3) - 1)  # noqa: E731
    return {"elo": round(to_elo(s), 1), "lo95": round(to_elo(s - 1.96 * se), 1),
            "hi95": round(to_elo(s + 1.96 * se), 1), "score_pct": round(100 * s, 1)}


def play_game(a: UCI, b: UCI, a_white: bool, opening: str, base: float, inc: float):
    board = chess.Board()
    for mv in opening.split():
        board.push_uci(mv)
    clocks = {True: base, False: base}
    eng = {a_white: a, not a_white: b}
    for e in (a, b):
        e.send("ucinewgame")
        e.ready()
    stats = {"a_moves": 0, "a_nps": [], "a_depth": [], "sac_played": 0, "sac_override": 0,
             "brilliant": 0, "sac_unsound_flag": 0, "sac_classes": {}}
    result, reason = None, ""
    while result is None:
        if board.is_game_over(claim_draw=True):
            result = board.result(claim_draw=True)
            reason = "rules"
            break
        side = board.turn
        e = eng[side]
        moves = " ".join(m.uci() for m in board.move_stack)
        e.send(f"position startpos moves {moves}")
        t0 = time.time()
        e.send(f"go wtime {int(clocks[True]*1000)} btime {int(clocks[False]*1000)} "
               f"winc {int(inc*1000)} binc {int(inc*1000)}")
        try:
            out = e.wait_for("bestmove", clocks[side] + 10)
        except TimeoutError:
            result, reason = ("0-1" if side else "1-0"), "timeout"
            break
        used = time.time() - t0
        clocks[side] -= used
        if clocks[side] < -0.05:
            result, reason = ("0-1" if side else "1-0"), "time forfeit"
            break
        clocks[side] += inc
        r = parse_search(out, used)
        try:
            mv = chess.Move.from_uci(r["bestmove"])
            assert mv in board.legal_moves
        except Exception:
            result, reason = ("0-1" if side else "1-0"), f"illegal move {r['bestmove']}"
            break
        if e is a:
            stats["a_moves"] += 1
            if r["nps"]:
                stats["a_nps"].append(r["nps"])
            if r["depth"]:
                stats["a_depth"].append(r["depth"])
            s = r["sac"]
            if s.get("played_sac") == "true":
                stats["sac_played"] += 1
                c = s.get("sac_class", "?")
                stats["sac_classes"][c] = stats["sac_classes"].get(c, 0) + 1
                if c in ("unsound", "speculative"):
                    stats["sac_unsound_flag"] += 1
            if s.get("override") == "true":
                stats["sac_override"] += 1
            if s.get("brilliant_cand") == "true" and s.get("played_sac") == "true":
                stats["brilliant"] += 1
        board.push(mv)
        if len(board.move_stack) > 400:
            result, reason = "1/2-1/2", "move cap"
    return result, reason, board, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--a-mode", default="Balanced")
    ap.add_argument("--a-name", default=None)
    ap.add_argument("--b", required=True)
    ap.add_argument("--b-name", default=None)
    ap.add_argument("--b-mode", default=None, help="SacrificeMode for engine B if it is SacrificeFish")
    ap.add_argument("--games", type=int, default=10)
    ap.add_argument("--tc", default="5+0.05")
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--hash", type=int, default=64)
    ap.add_argument("--out", required=True)
    ap.add_argument("--a-opt", action="append", default=[], help="name=value for engine A")
    ap.add_argument("--b-opt", action="append", default=[], help="name=value for engine B")
    ap.add_argument("--max-minutes", type=float, default=0, help="stop early; rerun to resume")
    args = ap.parse_args()
    base, inc = (float(x) for x in args.tc.split("+"))
    common = {"Threads": str(args.threads), "Hash": str(args.hash), "Ponder": "false"}
    aopts = dict(common)
    if args.a_mode != "none":
        aopts["SacrificeMode"] = args.a_mode
    aopts.update(o.split("=", 1) for o in args.a_opt)
    a = UCI(os.path.abspath(args.a), aopts)
    bopts = dict(common)
    bopts.update(o.split("=", 1) for o in args.b_opt)
    if args.b_mode:
        bopts["SacrificeMode"] = args.b_mode
    b = UCI(os.path.abspath(args.b), bopts)
    a_name = args.a_name or f"{a.id_name} [{args.a_mode}]"
    b_name = args.b_name or b.id_name
    w = d = l = 0
    games, pgns = [], []
    agg = {"sac_played": 0, "sac_override": 0, "brilliant": 0, "sac_unsound_flag": 0, "nps": [],
           "depth": [], "sac_classes": {}}
    t0 = time.time()
    # Checkpoint: one JSON line per finished game; rerunning the same command resumes.
    ckpt = os.path.splitext(args.out)[0] + ".ckpt.jsonl"
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    done = []
    if os.path.exists(ckpt):
        done = [json.loads(x) for x in open(ckpt, encoding="utf-8") if x.strip()]
    for rec in done:
        sc = rec["game"]["a_score"]
        w, d, l = w + (sc == 1.0), d + (sc == 0.5), l + (sc == 0.0)
        games.append(rec["game"])
        pgns.append(rec["pgn"])
        for k in ("sac_played", "sac_override", "brilliant", "sac_unsound_flag"):
            agg[k] += rec["st"][k]
        agg["nps"] += rec["st"]["a_nps"]
        agg["depth"] += rec["st"]["a_depth"]
        for c, n in rec["st"]["sac_classes"].items():
            agg["sac_classes"][c] = agg["sac_classes"].get(c, 0) + n
    for g in range(len(done), args.games):
        if args.max_minutes and time.time() - t0 > args.max_minutes * 60:
            break
        name, op = OPENINGS[(g // 2) % len(OPENINGS)]
        a_white = g % 2 == 0
        res, reason, board, st = play_game(a, b, a_white, op, base, inc)
        a_score = {"1-0": 1.0, "0-1": 0.0}.get(res, 0.5)
        if not a_white:
            a_score = 1.0 - a_score if res != "1/2-1/2" else 0.5
        if a_score == 1.0:
            w += 1
        elif a_score == 0.0:
            l += 1
        else:
            d += 1
        for k in ("sac_played", "sac_override", "brilliant", "sac_unsound_flag"):
            agg[k] += st[k]
        agg["nps"] += st["a_nps"]
        agg["depth"] += st["a_depth"]
        for c, n in st["sac_classes"].items():
            agg["sac_classes"][c] = agg["sac_classes"].get(c, 0) + n
        game = chess.pgn.Game.from_board(board)
        game.headers.update({"Event": "SacrificeFish 2.0 beta validation", "Round": str(g + 1),
                             "White": a_name if a_white else b_name,
                             "Black": b_name if a_white else a_name, "Result": res,
                             "Opening": name, "TimeControl": args.tc, "Termination": reason})
        pgns.append(str(game))
        games.append({"round": g + 1, "opening": name, "a_white": a_white, "result": res,
                      "reason": reason, "plies": len(board.move_stack), "a_score": a_score})
        with open(ckpt, "a", encoding="utf-8") as f:
            f.write(json.dumps({"game": games[-1], "pgn": pgns[-1], "st": st}) + "\n")
        print(f"game {g+1}/{args.games} {name} A={'W' if a_white else 'B'} {res} ({reason}) "
              f"[{w}-{d}-{l}]", flush=True)
    a.quit()
    b.quit()
    summary = {
        "a": a_name, "b": b_name, "tc": args.tc, "threads": args.threads, "hash_mb": args.hash,
        "ponder": False, "syzygy": False, "games": len(games), "wins": w, "draws": d, "losses": l,
        "elo": elo_ci(w, d, l), "a_options": args.a_opt, "b_options": args.b_opt,
        "sprt_llr_elo_-10_30": sprt_llr(w, d, l),
        "sac_played": agg["sac_played"], "sac_override": agg["sac_override"],
        "sac_flagged_unsound_or_speculative": agg["sac_unsound_flag"],
        "sac_classes": agg["sac_classes"], "brilliant_candidates": agg["brilliant"],
        "avg_nps": int(sum(agg["nps"]) / len(agg["nps"])) if agg["nps"] else 0,
        "avg_depth": round(sum(agg["depth"]) / len(agg["depth"]), 1) if agg["depth"] else 0,
        "minutes": round((time.time() - t0) / 60, 1), "per_game": games,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    json.dump(summary, open(args.out, "w", encoding="utf-8"), indent=1)
    open(os.path.splitext(args.out)[0] + ".pgn", "w", encoding="utf-8").write("\n\n".join(pgns) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "per_game"}, indent=1))


if __name__ == "__main__":
    main()
