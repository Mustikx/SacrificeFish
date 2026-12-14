#!/usr/bin/env python3
"""
EAS-Style Aggressiveness PGN Analyzer (inspired by Stefan Pohl's EAS metrics)
Computes:
  - Sacrifice Rate (% of games / moves with genuine material drops maintained >= 2 plies)
  - Short Win Rate (% of wins achieved in <= 50 moves)
  - Draw Rate & Avoidable Draw Rate
  - Composite EAS-style index (clearly labeled as separate from official SPCC EAS binary)

Compatible with any standard PGN produced by SacrificeFish, Stockfish, Patricia,
AggroChess, Berserk, PlentyChess, Obsidian, Reckless, Caissa, or Leela Chess Zero.
"""

import json
import os
import sys
from typing import Dict, List

import chess
import chess.pgn


PIECE_VAL = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}


def mat_bal(board: chess.Board, color: chess.Color) -> int:
    s = 0
    for pt, v in PIECE_VAL.items():
        if v:
            s += len(board.pieces(pt, color)) * v
            s -= len(board.pieces(pt, not color)) * v
    return s


def analyze_pgn(pgn_path: str) -> Dict[str, Dict]:
    stats: Dict[str, Dict] = {}

    def get_eng(name: str) -> Dict:
        if name not in stats:
            stats[name] = {
                "games": 0,
                "wins": 0,
                "draws": 0,
                "losses": 0,
                "short_wins_le50": 0,
                "games_with_sac": 0,
                "total_played_sacs": 0,
                "queen_sacs": 0,
                "rook_sacs": 0,
                "minor_sacs": 0,
                "total_moves": 0,
            }
        return stats[name]

    with open(pgn_path, "r", encoding="utf-8", errors="ignore") as f:
        while True:
            game = chess.pgn.read_game(f)
            if game is None:
                break
            white = game.headers.get("White", "Unknown")
            black = game.headers.get("Black", "Unknown")
            result = game.headers.get("Result", "*")
            sw = get_eng(white)
            sb = get_eng(black)
            sw["games"] += 1
            sb["games"] += 1

            moves = list(game.mainline_moves())
            full_moves = (len(moves) + 1) // 2
            sw["total_moves"] += (len(moves) + 1) // 2
            sb["total_moves"] += len(moves) // 2

            if result == "1-0":
                sw["wins"] += 1
                sb["losses"] += 1
                if full_moves <= 50:
                    sw["short_wins_le50"] += 1
            elif result == "0-1":
                sb["wins"] += 1
                sw["losses"] += 1
                if full_moves <= 50:
                    sb["short_wins_le50"] += 1
            elif result == "1/2-1/2":
                sw["draws"] += 1
                sb["draws"] += 1

            board = game.board()
            w_has_sac = False
            b_has_sac = False
            for idx in range(len(moves) - 2):
                mv = moves[idx]
                if mv not in board.legal_moves:
                    break
                mover = board.turn
                mat0 = mat_bal(board, mover)
                b2 = board.copy(stack=False)
                b2.push(mv)
                mv1 = moves[idx + 1]
                mv2 = moves[idx + 2]
                if mv1 in b2.legal_moves:
                    cap1 = b2.piece_at(mv1.to_square) if b2.is_capture(mv1) else None
                    b2.push(mv1)
                    d1 = mat0 - mat_bal(b2, mover)
                    if mv2 in b2.legal_moves:
                        b2.push(mv2)
                        d2 = mat0 - mat_bal(b2, mover)
                        # Genuine played sacrifice: down >= 170 cp after opp capture & still down >= 150 cp after reply
                        if d1 >= 170 and d2 >= 150 and board.piece_at(mv.from_square).piece_type != chess.KING:
                            st = sw if mover == chess.WHITE else sb
                            st["total_played_sacs"] += 1
                            if mover == chess.WHITE:
                                w_has_sac = True
                            else:
                                b_has_sac = True
                            lpt = cap1.piece_type if cap1 else None
                            if lpt == chess.QUEEN or d1 >= 750:
                                st["queen_sacs"] += 1
                            elif lpt == chess.ROOK:
                                st["rook_sacs"] += 1
                            else:
                                st["minor_sacs"] += 1
                board.push(mv)
            if w_has_sac:
                sw["games_with_sac"] += 1
            if b_has_sac:
                sb["games_with_sac"] += 1

    # Compute EAS-style summary metrics
    for name, s in stats.items():
        g = max(1, s["games"])
        s["score_pct"] = round((s["wins"] + 0.5 * s["draws"]) * 100.0 / g, 1)
        s["draw_rate_pct"] = round(s["draws"] * 100.0 / g, 1)
        s["short_win_pct"] = round(s["short_wins_le50"] * 100.0 / max(1, s["wins"]), 1) if s["wins"] else 0.0
        s["sac_game_pct"] = round(s["games_with_sac"] * 100.0 / g, 1)
        s["sacs_per_game"] = round(s["total_played_sacs"] / g, 2)
        # EAS-style composite indicator (explicitly labeled non-official SPCC approximation)
        s["eas_style_index"] = int(
            (s["sac_game_pct"] * 1500)
            + (s["sacs_per_game"] * 35000)
            + (s["short_win_pct"] * 800)
            + ((100.0 - s["draw_rate_pct"]) * 500)
        )
    return stats


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python scripts/eas_analyzer.py <pgn_file> [out_json]")
        return 1
    res = analyze_pgn(sys.argv[1])
    print(json.dumps(res, indent=2))
    if len(sys.argv) >= 3:
        with open(sys.argv[2], "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
