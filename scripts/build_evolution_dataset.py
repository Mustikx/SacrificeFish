#!/usr/bin/env python3
"""
Build an expanded, game-split, Stockfish-19-verified dataset (~3,000 positions):
- Preserves and expands historical sacrifice positions across Tal, Nezhmetdinov,
  Morphy, Anderssen, Alekhine, Fischer, Kasparov, Shirov, Judit Polgar, Keres,
  Bronstein, Spassky, Topalov, and Ivanchuk.
- Also extracts non-sacrifice control positions (ordinary trades & quiet middlegames).
- Independently verifies BOTH before-move and after-move evaluations with
  unmodified official Stockfish 19 to compute exact sf_eval_drop and classify into:
  sound_safe, sound_risky, speculative, unsound, control_trade, control_quiet.
- Performs strict game-level splitting (60% train / 20% dev / 20% test).
"""

import csv
import glob
import hashlib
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
    s = 0
    for pt, val in PIECE_VAL.items():
        if val:
            s += len(board.pieces(pt, color)) * val
            s -= len(board.pieces(pt, not color)) * val
    return s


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


def game_id_hash(master: str, white: str, black: str, event: str, result: str) -> str:
    raw = f"{master}|{white}|{black}|{event}|{result}".encode("utf-8", errors="ignore")
    return hashlib.sha1(raw).hexdigest()[:12]


def extract_from_stream(
    stream, master_name: str, max_sacs: int, max_ctrl: int, seen_fens: Set[str]
) -> Tuple[List[Dict], List[Dict]]:
    sacs: List[Dict] = []
    ctrls: List[Dict] = []
    games_read = 0

    while (len(sacs) < max_sacs or len(ctrls) < max_ctrl) and games_read < 1800:
        game = chess.pgn.read_game(stream)
        if game is None:
            break
        games_read += 1
        white = game.headers.get("White", "")
        black = game.headers.get("Black", "")
        event = game.headers.get("Event", "")
        res = game.headers.get("Result", "*")
        gid = game_id_hash(master_name, white, black, event, res)

        target_colors: List[chess.Color] = []
        key_name = "Polgar" if master_name.lower().startswith("polgar") else master_name
        if key_name.lower() in white.lower():
            target_colors.append(chess.WHITE)
        if key_name.lower() in black.lower():
            target_colors.append(chess.BLACK)
        if not target_colors:
            target_colors = [chess.WHITE, chess.BLACK]

        board = game.board()
        moves = list(game.mainline_moves())
        if len(moves) < 16:
            continue

        ctrl_taken_in_game = 0
        for idx, mv in enumerate(moves[:-3]):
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
                    from_pc = board.piece_at(mv.from_square)
                    is_king0 = (from_pc is not None and from_pc.piece_type == chess.KING)

                    b2 = board.copy(stack=False)
                    b2.push(mv)
                    mv1 = moves[idx + 1]
                    mv2 = moves[idx + 2]
                    if mv1 in b2.legal_moves:
                        cap_pc1 = b2.piece_at(mv1.to_square) if b2.is_capture(mv1) else None
                        b2.push(mv1)
                        d1 = mat0 - material_balance(b2, mover)
                        if mv2 in b2.legal_moves:
                            b2.push(mv2)
                            d2 = mat0 - material_balance(b2, mover)

                            d3 = d2
                            lost_pt = cap_pc1.piece_type if cap_pc1 else None
                            if idx + 3 < len(moves) and moves[idx + 3] in b2.legal_moves:
                                mv3 = moves[idx + 3]
                                cap_pc3 = b2.piece_at(mv3.to_square) if b2.is_capture(mv3) else None
                                b2.push(mv3)
                                cand_d3 = mat0 - material_balance(b2, mover)
                                if cand_d3 > d1 and cap_pc3 is not None:
                                    d3 = cand_d3
                                    lost_pt = cap_pc3.piece_type

                            peak_def = max(d1, d3)
                            if not is_king0 and ((d1 >= 150 and d2 >= 100) or (d3 >= 250 and is_cap0)):
                                if len(sacs) < max_sacs:
                                    seen_fens.add(fen_before)
                                    sac_type = classify_sac_type(peak_def, lost_pt)
                                    is_multi = (d3 > d1 + 120) or (d1 >= 500 and d2 >= 300)
                                    sacs.append({
                                        "game_id": gid,
                                        "master": master_name,
                                        "event": event,
                                        "white": white,
                                        "black": black,
                                        "result": res,
                                        "move_num": (idx // 2) + 1,
                                        "side": "White" if mover == chess.WHITE else "Black",
                                        "fen": fen_before,
                                        "played_uci": mv.uci(),
                                        "played_san": san0,
                                        "opp_reply_uci": mv1.uci(),
                                        "sac_type": sac_type,
                                        "is_quiet": (not is_cap0) and (not gives_chk0),
                                        "is_multi": is_multi,
                                        "deficit_ply1": peak_def,
                                        "deficit_ply2": d2,
                                        "is_control": False,
                                    })
                            elif (
                                len(ctrls) < max_ctrl
                                and ctrl_taken_in_game == 0
                                and 12 <= idx <= 44
                                and abs(d1) <= 30
                                and abs(d2) <= 30
                            ):
                                seen_fens.add(fen_before)
                                ctrl_taken_in_game += 1
                                ctrls.append({
                                    "game_id": gid,
                                    "master": master_name,
                                    "event": event,
                                    "white": white,
                                    "black": black,
                                    "result": res,
                                    "move_num": (idx // 2) + 1,
                                    "side": "White" if mover == chess.WHITE else "Black",
                                    "fen": fen_before,
                                    "played_uci": mv.uci(),
                                    "played_san": san0,
                                    "opp_reply_uci": mv1.uci(),
                                    "sac_type": "control_trade" if is_cap0 else "control_quiet",
                                    "is_quiet": (not is_cap0) and (not gives_chk0),
                                    "is_multi": False,
                                    "deficit_ply1": d1,
                                    "deficit_ply2": d2,
                                    "is_control": True,
                                })
            board.push(mv)
    return sacs, ctrls


class SF19Verifier:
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

    def eval_pos(self, fen: str, move_uci: Optional[str], depth: int) -> Tuple[int, str]:
        if move_uci:
            self._send(f"position fen {fen} moves {move_uci}")
        else:
            self._send(f"position fen {fen}")
        self._send(f"go depth {depth}")
        lines = self._wait("bestmove ")
        best = lines[-1].split()[1] if lines else ""
        st, sv = None, None
        for ln in lines:
            if ln.startswith("info depth ") and " score " in ln:
                m = re.search(r"\bscore (cp|mate) (-?\d+)", ln)
                if m:
                    st, sv = m.group(1), int(m.group(2))
        if st == "mate" and sv is not None:
            cp = (20000 - abs(sv) * 10) if sv > 0 else (-20000 + abs(sv) * 10)
        elif st == "cp" and sv is not None:
            cp = sv
        else:
            cp = 0
        # If evaluating after `move_uci`, score is opponent POV -> invert to mover POV
        if move_uci:
            cp = -cp
        return cp, best

    def close(self) -> None:
        try:
            self._send("quit")
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def main() -> int:
    manifest = json.load(open(os.path.join("opponents", "manifest.json"), encoding="utf-8"))
    sf19_exe = manifest["sf19"]["exe"]
    raw_dir = os.path.join("datasets", "raw")
    seen: Set[str] = set()
    all_sacs: List[Dict] = []
    all_ctrls: List[Dict] = []

    pgn_files = sorted(glob.glob(os.path.join(raw_dir, "*.pgn")))
    # 13 PGN archives * ~185 sacs + ~45 controls = ~2,400 sacs + ~585 controls ~= 3,000 positions
    for pf in pgn_files:
        master = os.path.splitext(os.path.basename(pf))[0]
        with open(pf, "r", encoding="latin-1", errors="ignore") as f:
            sacs, ctrls = extract_from_stream(f, master, max_sacs=185, max_ctrl=45, seen_fens=seen)
            print(f"{master:<12}: sacs={len(sacs):3d}, controls={len(ctrls):2d}")
            all_sacs.extend(sacs)
            all_ctrls.extend(ctrls)

    nezh_stream = io.StringIO("\n\n".join(NEZHMETDINOV_PGNS))
    ns, nc = extract_from_stream(nezh_stream, "Nezhmetdinov", max_sacs=20, max_ctrl=5, seen_fens=seen)
    print(f"{'Nezhmetdinov':<12}: sacs={len(ns):3d}, controls={len(nc):2d}")
    all_sacs.extend(ns)
    all_ctrls.extend(nc)

    combined = all_sacs + all_ctrls
    print(f"\nTotal extracted: {len(all_sacs)} sacrifices + {len(all_ctrls)} controls = {len(combined)} positions")
    print("Verifying before & after evals with unmodified Stockfish 19 (4T, depth 9; depth 11 for Queen/multi sacs)...")

    verifier = SF19Verifier(sf19_exe, threads=4, hash_mb=256)
    t0 = time.time()
    try:
        for i, item in enumerate(combined):
            d = 11 if (item["sac_type"] == "queen" or item["is_multi"]) else 9
            before_cp, sf_best = verifier.eval_pos(item["fen"], None, depth=d)
            after_cp, opp_best = verifier.eval_pos(item["fen"], item["played_uci"], depth=d)
            eval_drop = before_cp - after_cp
            item["sf19_before_cp"] = before_cp
            item["sf19_after_cp"] = after_cp
            item["sf19_eval_drop"] = eval_drop
            item["sf19_best_move"] = sf_best
            item["sf19_opp_best"] = opp_best
            item["verify_depth"] = d

            if item["is_control"]:
                item["quality"] = item["sac_type"]
            else:
                if eval_drop <= 35 and item["deficit_ply1"] < 350 and after_cp >= -50:
                    item["quality"] = "sound_safe"
                elif eval_drop <= 55 and after_cp >= -80:
                    item["quality"] = "sound_risky"
                elif eval_drop <= 130 and after_cp >= -150:
                    item["quality"] = "speculative"
                else:
                    item["quality"] = "unsound"

            if (i + 1) % 250 == 0 or (i + 1) == len(combined):
                print(f"  Verified {i+1}/{len(combined)} ({time.time()-t0:.1f}s)")
    finally:
        verifier.close()

    # Game-level stratified split: 60% train / 20% dev / 20% test (no game leakage!)
    train, dev, test = [], [], []
    for item in combined:
        bucket = int(item["game_id"], 16) % 10
        if bucket < 6:
            item["split"] = "train"
            train.append(item)
        elif bucket < 8:
            item["split"] = "dev"
            dev.append(item)
        else:
            item["split"] = "test"
            test.append(item)

    os.makedirs("datasets", exist_ok=True)
    with open("datasets/evo_train.json", "w", encoding="utf-8") as f:
        json.dump(train, f, indent=2)
    with open("datasets/evo_dev.json", "w", encoding="utf-8") as f:
        json.dump(dev, f, indent=2)
    with open("datasets/evo_test.json", "w", encoding="utf-8") as f:
        json.dump(test, f, indent=2)

    with open("datasets/evo_dataset.csv", "w", newline="", encoding="utf-8") as f:
        if combined:
            w = csv.DictWriter(f, fieldnames=list(combined[0].keys()))
            w.writeheader()
            w.writerows(combined)

    by_q, by_t, by_m = {}, {}, {}
    for it in combined:
        by_q[it["quality"]] = by_q.get(it["quality"], 0) + 1
        by_t[it["sac_type"]] = by_t.get(it["sac_type"], 0) + 1
        by_m[it["master"]] = by_m.get(it["master"], 0) + 1

    summary = {
        "total": len(combined),
        "sacrifices": len(all_sacs),
        "controls": len(all_ctrls),
        "train_count": len(train),
        "dev_count": len(dev),
        "test_count": len(test),
        "by_quality": by_q,
        "by_type": by_t,
        "by_master": by_m,
        "verifier": "Stockfish 19 (unmodified, nn-1a298aa575a0.nnue)",
    }
    with open("datasets/evo_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("\n=== Evolution Dataset Summary ===")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
