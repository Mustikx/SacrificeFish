#!/usr/bin/env python3
"""Shared helpers for the SacrificeFish 2.0 validation pipeline.

- A minimal, dependency-free UCI client (captures every output line, incl. `info string`).
- A reference oracle (unmodified Stockfish 19 at a fixed node budget, 1 thread, fresh hash per
  query -> deterministic) with an append-only JSONL cache so long runs can resume.
- Material/sacrifice helpers based on python-chess.

All scores are normalized centipawns from the side-to-move perspective; mate scores are mapped to
+-(10000 - plies) so they compare correctly with ordinary scores.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from typing import Dict, List, Optional, Tuple

import chess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SF19 = os.path.join(ROOT, "opponents", "sf19", "stockfish", "stockfish-windows-x86-64-universal.exe")
PIECE_VAL = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330, chess.ROOK: 500,
             chess.QUEEN: 900, chess.KING: 0}
MATE_BASE = 10000


class UCI:
    def __init__(self, exe: str, options: Optional[Dict[str, str]] = None):
        self.exe = exe
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, bufsize=1,
                                  cwd=os.path.dirname(exe) or None)
        self.lines: List[str] = []
        self._lock = threading.Lock()
        self._cv = threading.Condition(self._lock)
        self._t = threading.Thread(target=self._reader, daemon=True)
        self._t.start()
        self.send("uci")
        self.id_name = ""
        for ln in self.wait_for("uciok", 30):
            if ln.startswith("id name "):
                self.id_name = ln[8:]
        for k, v in (options or {}).items():
            self.send(f"setoption name {k} value {v}")
        self.ready()

    def _reader(self):
        for ln in self.p.stdout:
            with self._cv:
                self.lines.append(ln.rstrip("\r\n"))
                self._cv.notify_all()

    def send(self, cmd: str):
        self.p.stdin.write(cmd + "\n")
        self.p.stdin.flush()

    def wait_for(self, prefix: str, timeout: float) -> List[str]:
        """Return all lines up to and including the first line starting with prefix."""
        end = time.time() + timeout
        with self._cv:
            while True:
                for i, ln in enumerate(self.lines):
                    if ln.startswith(prefix):
                        out = self.lines[: i + 1]
                        self.lines = self.lines[i + 1:]
                        return out
                rem = end - time.time()
                if rem <= 0 or self.p.poll() is not None:
                    raise TimeoutError(f"{os.path.basename(self.exe)}: no '{prefix}' in {timeout}s")
                self._cv.wait(rem)

    def ready(self):
        self.send("isready")
        self.wait_for("readyok", 60)

    def go(self, fen: str, go_args: str, moves: Optional[List[str]] = None, timeout: float = 300,
           newgame: bool = True) -> Dict:
        if newgame:
            self.send("ucinewgame")
            self.ready()
        pos = "position startpos" if fen == "startpos" else f"position fen {fen}"
        if moves:
            pos += " moves " + " ".join(moves)
        self.send(pos)
        t0 = time.time()
        self.send("go " + go_args)
        out = self.wait_for("bestmove", timeout)
        return parse_search(out, time.time() - t0)

    def quit(self):
        try:
            self.send("quit")
            self.p.wait(5)
        except Exception:
            self.p.kill()


_SCORE = re.compile(r" score (cp|mate) (-?\d+)")


def parse_search(lines: List[str], elapsed: float) -> Dict:
    res = {"bestmove": lines[-1].split()[1] if len(lines[-1].split()) > 1 else "(none)",
           "cp": None, "mate": None, "pv": [], "depth": 0, "nodes": 0, "nps": 0,
           "sac": {}, "elapsed": elapsed}
    for ln in lines:
        if ln.startswith("info string sacrifice "):
            res["sac"] = parse_kv(ln[len("info string sacrifice "):])
        elif ln.startswith("info depth ") and " pv " in ln and (
                " multipv 1 " in ln or " multipv " not in ln) and " bound" not in ln:
            m = _SCORE.search(ln)
            if m:
                if m.group(1) == "cp":
                    res["cp"], res["mate"] = int(m.group(2)), None
                else:
                    res["mate"], res["cp"] = int(m.group(2)), None
            res["pv"] = ln.split(" pv ", 1)[1].split()
            for key in ("depth", "nodes", "nps"):
                mm = re.search(rf" {key} (\d+)", " " + ln)
                if mm:
                    res[key] = int(mm.group(1))
    return res


def parse_kv(s: str) -> Dict[str, str]:
    toks = s.split()
    out = {}
    i = 0
    while i + 1 < len(toks):
        if toks[i] == "obj_score" and i + 2 < len(toks):  # two-token value: 'cp X' / 'mate N'
            out["obj_score"] = toks[i + 1] + " " + toks[i + 2]
            i += 3
            continue
        out[toks[i]] = toks[i + 1]
        i += 2
    return out


def norm_score(res: Dict) -> int:
    if res.get("mate") is not None:
        m = res["mate"]
        plies = abs(m) * 2 - (1 if m > 0 else 0)
        return (MATE_BASE - plies) if m > 0 else -(MATE_BASE - plies)
    return res["cp"] if res.get("cp") is not None else 0


def result_class(cp: int) -> int:
    return 1 if cp >= 150 else (-1 if cp <= -150 else 0)


def material(board: chess.Board, color: bool) -> int:
    return sum(PIECE_VAL[p.piece_type] for p in board.piece_map().values() if p.color == color)


def balance(board: chess.Board, color: bool) -> int:
    return material(board, color) - material(board, not color)


def sac_profile(fen: str, line: List[str]) -> Dict:
    """Material trajectory of `line` (first move = candidate) from the mover's perspective.

    A move is a sacrifice when, after the opponent's (best) reply, the mover is down at least a
    pawn compared with before the move. `deficit4` tells whether the material comes back soon.
    """
    b = chess.Board(fen)
    us = b.turn
    before = balance(b, us)
    traj = []
    for mv in line[:6]:
        try:
            b.push_uci(mv)
        except ValueError:
            break
        traj.append(balance(b, us))
    d2 = before - traj[1] if len(traj) >= 2 else (before - traj[0] if traj else 0)
    d4 = before - traj[3] if len(traj) >= 4 else d2
    d6 = before - traj[5] if len(traj) >= 6 else d4
    return {"deficit2": d2, "deficit4": d4, "deficit6": d6,
            "is_sac": d2 >= 100, "permanent": d2 >= 100 and d4 >= 100 and d6 >= 100}


def sac_type(deficit: int) -> str:
    if deficit >= 750:
        return "queen"
    if deficit >= 400:
        return "rook"
    if 150 <= deficit < 200:   # rook for minor piece = 170-180
        return "exchange"
    if deficit >= 200:         # includes a minor piece for one pawn (220)
        return "minor"
    if deficit >= 100:
        return "pawn"
    return "none"


def pos_key(fen: str) -> str:
    b = chess.Board(fen)
    ep = chess.square_name(b.ep_square) if b.ep_square is not None and b.has_legal_en_passant() else "-"
    return f"{b.board_fen()} {'w' if b.turn else 'b'} {b.castling_xfen()} {ep}"


def mirror_key(fen: str) -> str:
    return pos_key(chess.Board(fen).mirror().fen())


class Oracle:
    """Unmodified Stockfish 19 reference with a persistent JSONL cache."""

    def __init__(self, cache_path: str, nodes: int = 800_000, exe: str = SF19):
        self.nodes = nodes
        self.exe = exe
        self.cache_path = cache_path
        self.cache: Dict[str, Dict] = {}
        # Every worker appends to its own file; all files in the directory are read back.
        cdir = os.path.dirname(cache_path) or "."
        os.makedirs(cdir, exist_ok=True)
        for fn in sorted(os.listdir(cdir)):
            if fn.endswith(".jsonl"):
                with open(os.path.join(cdir, fn), encoding="utf-8") as f:
                    for ln in f:
                        try:
                            r = json.loads(ln)
                            self.cache[r["k"]] = r
                        except Exception:
                            pass
        self.eng: Optional[UCI] = None

    def _engine(self) -> UCI:
        if self.eng is None:
            self.eng = UCI(self.exe, {"Threads": "1", "Hash": "64"})
        return self.eng

    @staticmethod
    def key(fen: str, move: str, nodes: int) -> str:
        return f"{pos_key(fen)}|{move}|{nodes}"

    def query(self, fen: str, move: str = "best") -> Dict:
        k = self.key(fen, move, self.nodes)
        if k in self.cache:
            return self.cache[k]
        args = f"nodes {self.nodes}" + ("" if move == "best" else f" searchmoves {move}")
        r = self._engine().go(fen, args, timeout=600)
        rec = {"k": k, "fen": fen, "move": r["bestmove"] if move == "best" else move,
               "score": norm_score(r), "pv": r["pv"][:12], "depth": r["depth"]}
        if move != "best" and r["pv"] and r["pv"][0] != move:
            rec["pv"] = [move]
        self.cache[k] = rec
        with open(self.cache_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        return rec

    def move_eval(self, fen: str, move: str) -> Dict:
        """Reference evaluation of `move`, reusing the best-move record when it is the same."""
        best = self.query(fen, "best")
        if best["move"] == move:
            return best
        return self.query(fen, move)

    def close(self):
        if self.eng:
            self.eng.quit()
            self.eng = None
