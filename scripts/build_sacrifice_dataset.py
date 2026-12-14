#!/usr/bin/env python3
"""
Build a 500+ verified historical sacrifice dataset from Tal, Morphy, Anderssen,
Alekhine, Fischer, Kasparov, Shirov, and Nezhmetdinov games.
Independently verifies every sacrifice using unmodified official Stockfish,
separating sound vs speculative/unsound sacrifices, and splits into train/dev/val.
"""

import csv
import glob
import io
import json
import os
import re
import subprocess
import sys
import time
from typing import Dict, List, Optional, Set, Tuple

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

# Iconic Rashid Nezhmetdinov games (public historical master games)
NEZHMETDINOV_PGNS = [
    """[Event "USSR Ch sf"]
[White "Nezhmetdinov, Rashid"]
[Black "Chernikov, Oleg"]
[Date "1962.??.??"]
[Result "1-0"]

1. e4 c5 2. Nf3 Nc6 3. d4 cxd4 4. Nxd4 g6 5. Nc3 Bg7 6. Be3 Nf6 7. Bc4 O-O
8. Bb3 Ng4 9. Qxg4 Nxd4 10. Qh4 Qa5 11. O-O Bf6 12. Qxf6 Ne2+ 13. Nxe2 exf6
14. Nc3 Re8 15. Nd5 Re6 16. Bd4 Kg7 17. Rad1 d6 18. Rd3 Bd7 19. Rf3 Bb5
20. Bc3 Qd8 21. Nxf6 Be2 22. Nxh7+ Kg8 23. Rh3 Re5 24. f4 Bxf1 25. Kxf1 Rc8
26. Bd4 b5 27. Ng5 Rc7 28. Bxf7+ Rxf7 29. Rh8+ Kxh8 30. Nxf7+ Kh7 31. Nxd8 Rxe4
32. Nc6 Rxf4+ 33. Ke2 1-0
""",
    """[Event "USSR Ch"]
[White "Polugaevsky, Lev"]
[Black "Nezhmetdinov, Rashid"]
[Date "1958.??.??"]
[Result "0-1"]

1. d4 Nf6 2. c4 d6 3. Nc3 e5 4. e4 exd4 5. Qxd4 Nc6 6. Qd2 g6 7. b3 Bg7
8. Bb2 O-O 9. Bd3 Ng4 10. Nge2 Qh4 11. Ng3 Nge5 12. O-O f5 13. f3 Bh6
14. Qd1 f4 15. Nge2 g5 16. Nd5 g4 17. g3 fxg3 18. hxg3 Qh3 19. f4 Be6
20. Bc2 Rf7 21. Kf2 Qh2+ 22. Ke3 Bxd5 23. cxd5 Nb4 24. Rh1 Rxf4 25. Rxh2 Rf3+
26. Kd4 Bg7 27. a4 c5+ 28. dxc6 bxc6 29. Bd3 Nexd3+ 30. Kc4 d5+ 31. exd5 cxd5+
32. Kb5 Rb8+ 33. Ka5 Nc6+ 0-1
""",
]


def material_balance(board: chess.Board, color: chess.Color) -> int:
    total = 0
    for pt, val in PIECE_VAL.items():
        if val:
            total += len(board.pieces(pt, color)) * val
            total -= len(board.pieces(pt, not color)) * val
    return total


def classify_sac_type(deficit: int, lost_pt: Optional[int]) -> str:
    if lost_pt == chess.QUEEN or deficit >= 750:
        return "queen"
    if lost_pt == chess.ROOK and deficit >= 350:
        return "rook"
    if lost_pt == chess.ROOK and deficit >= 150:
        return "exchange"
    if lost_pt in (chess.KNIGHT, chess.BISHOP) or deficit >= 250:
        return "minor"
    return "pawn"


def extract_candidates_from_pgn_stream(stream, master_name: str, max_per_master: int, seen_fens: Set[str]) -> List[Dict]:
    out: List[Dict] = []
    games_read = 0
    while len(out) < max_per_master and games_read < 600:
        game = chess.pgn.read_game(stream)
        if game is None:
            break
        games_read += 1
        white = game.headers.get("White", "")
        black = game.headers.get("Black", "")
        target_colors: List[chess.Color] = []
        if master_name.lower() in white.lower():
            target_colors.append(chess.WHITE)
        if master_name.lower() in black.lower():
            target_colors.append(chess.BLACK)
        if not target_colors:
            target_colors = [chess.WHITE, chess.BLACK]

        board = game.board()
        moves = list(game.mainline_moves())
        if len(moves) < 12:
            continue

        for idx in range(len(moves) - 3):
            mv = moves[idx]
            if mv not in board.legal_moves:
                break
            if idx < 6:
                board.push(mv)
                continue
            mover = board.turn
            if mover in target_colors:
                fen_before = board.fen()
                if fen_before not in seen_fens:
                    mat0 = material_balance(board, mover)
                    is_cap0 = board.is_capture(mv)
                    gives_chk0 = board.gives_check(mv)
                    san0 = board.san(mv)

                    # Simulate up to 4 plies (covers direct sacrifices + zwischenzugs)
                    b2 = board.copy(stack=False)
                    b2.push(mv)
                    mv1 = moves[idx + 1]
                    if mv1 in b2.legal_moves:
                        cap_pc1 = b2.piece_at(mv1.to_square) if b2.is_capture(mv1) else None
                        b2.push(mv1)
                        mat_after1 = material_balance(b2, mover)
                        mv2 = moves[idx + 2]
                        if mv2 in b2.legal_moves:
                            b2.push(mv2)
                            mat_after2 = material_balance(b2, mover)
                            deficit1 = mat0 - mat_after1
                            deficit2 = mat0 - mat_after2
                            # Check also ply 3 (after opponent's second reply) for zwischenzug sacs
                            deficit3 = deficit2
                            lost_pt = cap_pc1.piece_type if cap_pc1 else None
                            if idx + 3 < len(moves) and moves[idx + 3] in b2.legal_moves:
                                mv3 = moves[idx + 3]
                                cap_pc3 = b2.piece_at(mv3.to_square) if b2.is_capture(mv3) else None
                                b2.push(mv3)
                                d3 = mat0 - material_balance(b2, mover)
                                if d3 > deficit1 and cap_pc3 is not None:
                                    deficit3 = d3
                                    lost_pt = cap_pc3.piece_type

                            peak_def = max(deficit1, deficit3)
                            # Genuine sacrifice: material deficit >= 150 cp (exchange/minor/rook/queen)
                            # and still down >= 100 cp after our reply (not an equal 1-ply trade!)
                            if (deficit1 >= 150 and deficit2 >= 100) or (deficit3 >= 250 and is_cap0):
                                seen_fens.add(fen_before)
                                sac_type = classify_sac_type(peak_def, lost_pt)
                                is_quiet = (not is_cap0) and (not gives_chk0)
                                out.append({
                                    "master": master_name,
                                    "event": game.headers.get("Event", ""),
                                    "white": white,
                                    "black": black,
                                    "result": game.headers.get("Result", "*"),
                                    "move_num": (idx // 2) + 1,
                                    "side": "White" if mover == chess.WHITE else "Black",
                                    "fen": fen_before,
                                    "played_uci": mv.uci(),
                                    "played_san": san0,
                                    "opp_reply_uci": mv1.uci(),
                                    "sac_type": sac_type,
                                    "is_quiet": is_quiet,
                                    "deficit_ply1": peak_def,
                                    "deficit_ply2": deficit2,
                                })
                                if len(out) >= max_per_master:
                                    break
            board.push(mv)
    return out


class StockfishVerifier:
    def __init__(self, exe_path: str, threads: int = 4, hash_mb: int = 256):
        self.proc = subprocess.Popen(
            [exe_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self._send("uci")
        self._wait("uciok")
        self._send(f"setoption name Threads value {threads}")
        self._send(f"setoption name Hash value {hash_mb}")
        self._send("isready")
        self._wait("readyok")

    def _send(self, cmd: str) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(cmd + "\n")
        self.proc.stdin.flush()

    def _wait(self, prefix: str) -> List[str]:
        assert self.proc.stdout is not None
        lines = []
        while True:
            ln = self.proc.stdout.readline()
            if not ln:
                break
            ln = ln.strip()
            lines.append(ln)
            if ln.startswith(prefix):
                return lines
        return lines

    def eval_after_move(self, fen: str, move_uci: str, depth: int = 10) -> Tuple[int, str, str]:
        self._send(f"position fen {fen} moves {move_uci}")
        self._send(f"go depth {depth}")
        lines = self._wait("bestmove ")
        best_opp = lines[-1].split()[1] if lines else ""
        st, sv = None, None
        for ln in lines:
            if ln.startswith("info depth ") and " score " in ln:
                m = re.search(r"\bscore (cp|mate) (-?\d+)", ln)
                if m:
                    st, sv = m.group(1), int(m.group(2))
        # Invert from opponent POV to sacrifice-mover POV
        if st == "mate" and sv is not None:
            mover_cp = -20000 if sv > 0 else 20000
            return mover_cp, f"mate {-sv}", best_opp
        if st == "cp" and sv is not None:
            return -sv, f"cp {-sv}", best_opp
        return 0, "cp 0", best_opp

    def close(self) -> None:
        try:
            self._send("quit")
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def main() -> int:
    sf_exe = os.path.join("opponent_stockfish", "stockfish.exe")
    raw_dir = os.path.join("datasets", "raw")
    seen: Set[str] = set()
    candidates: List[Dict] = []

    pgn_files = sorted(glob.glob(os.path.join(raw_dir, "*.pgn")))
    per_master = 95
    for pf in pgn_files:
        master = os.path.splitext(os.path.basename(pf))[0]
        with open(pf, "r", encoding="latin-1", errors="ignore") as f:
            found = extract_candidates_from_pgn_stream(f, master, per_master, seen)
            print(f"Extracted {len(found):3d} sacrifice candidates from {master}")
            candidates.extend(found)

    # Add iconic Nezhmetdinov games
    nezh_stream = io.StringIO("\n\n".join(NEZHMETDINOV_PGNS))
    nezh_found = extract_candidates_from_pgn_stream(nezh_stream, "Nezhmetdinov", 20, seen)
    print(f"Extracted {len(nezh_found):3d} sacrifice candidates from Nezhmetdinov")
    candidates.extend(nezh_found)

    print(f"\nTotal raw candidates extracted: {len(candidates)}")
    print("Verifying every candidate independently with unmodified Stockfish (depth=9, 4T)...")

    verifier = StockfishVerifier(sf_exe, threads=4, hash_mb=256)
    verified: List[Dict] = []
    t0 = time.time()
    try:
        for i, c in enumerate(candidates):
            cp, sc_str, best_def = verifier.eval_after_move(c["fen"], c["played_uci"], depth=9)
            c["sf_eval_cp"] = cp
            c["sf_eval_str"] = sc_str
            c["sf_best_defense"] = best_def
            if cp >= -50:
                c["quality"] = "sound"
            elif cp >= -200:
                c["quality"] = "speculative"
            else:
                c["quality"] = "unsound"
            verified.append(c)
            if (i + 1) % 100 == 0 or (i + 1) == len(candidates):
                print(f"  Verified {i+1}/{len(candidates)} ({time.time()-t0:.1f}s)")
    finally:
        verifier.close()

    # Deterministic stratified split (60% train / 20% dev / 20% val)
    train, dev, val = [], [], []
    for idx, item in enumerate(verified):
        mod = idx % 5
        if mod in (0, 1, 2):
            item["split"] = "train"
            train.append(item)
        elif mod == 3:
            item["split"] = "dev"
            dev.append(item)
        else:
            item["split"] = "val"
            val.append(item)

    os.makedirs("datasets", exist_ok=True)
    with open("datasets/sacrifice_train.json", "w", encoding="utf-8") as f:
        json.dump(train, f, indent=2)
    with open("datasets/sacrifice_dev.json", "w", encoding="utf-8") as f:
        json.dump(dev, f, indent=2)
    with open("datasets/sacrifice_val.json", "w", encoding="utf-8") as f:
        json.dump(val, f, indent=2)

    with open("datasets/sacrifice_dataset.csv", "w", newline="", encoding="utf-8") as f:
        if verified:
            w = csv.DictWriter(f, fieldnames=list(verified[0].keys()))
            w.writeheader()
            w.writerows(verified)

    by_quality = {}
    by_type = {}
    by_master = {}
    for item in verified:
        by_quality[item["quality"]] = by_quality.get(item["quality"], 0) + 1
        by_type[item["sac_type"]] = by_type.get(item["sac_type"], 0) + 1
        by_master[item["master"]] = by_master.get(item["master"], 0) + 1

    summary = {
        "total_positions": len(verified),
        "train_count": len(train),
        "dev_count": len(dev),
        "val_count": len(val),
        "by_quality": by_quality,
        "by_type": by_type,
        "by_master": by_master,
    }
    with open("datasets/sacrifice_dataset_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("\n=== Dataset Summary ===")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
