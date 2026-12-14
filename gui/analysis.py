"""Analysis, sacrifice-candidate report, PGN/FEN import and tournament results for the local GUI.

Uses its own short-lived engine process, so it never disturbs a running game. Only whitelisted,
range-checked UCI options can be set from the browser.
"""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Dict, List

import chess
import chess.pgn

ROOT_DIR = Path(__file__).resolve().parent.parent
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

# name -> (min, max)
NUMERIC_OPTIONS = {
    "SacrificeIntensity": (0, 100), "VerifyCandidates": (1, 16), "VerifyDepthBonus": (0, 8),
    "VerifyNodePercent": (5, 400), "MainSearchPercent": (30, 100), "SoundLossTolerance": (0, 100),
    "RiskyLossTolerance": (0, 200), "WdlTolerance": (0, 300), "ForcingPriority": (0, 400),
    "CompensationWeight": (0, 400), "MaterialLimit": (100, 900),
}
STRATEGIES = ("Hybrid", "Static", "Dynamic", "Forcing", "Compensation", "Adaptive", "WdlRisk")
MODES = ("Analysis", "MaximumSacrifice", "Balanced", "Spectacular", "Experimental", "Normal")
MAX_REPORT_PLIES = 200
_BUSY = threading.Lock()


class Engine:
    def __init__(self, exe: str, options: Dict[str, str]):
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, bufsize=1,
                                  creationflags=CREATE_NO_WINDOW)
        self._watchdog = None
        self.send("uci")
        self.read_until("uciok")
        for k, v in options.items():
            self.send(f"setoption name {k} value {v}")
        self.send("isready")
        self.read_until("readyok")

    def send(self, line: str) -> None:
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()

    def read_until(self, prefix: str, timeout: float = 90.0) -> List[str]:
        out: List[str] = []
        timer = threading.Timer(timeout, self.p.kill)  # never hang the request thread
        timer.start()
        try:
            for line in self.p.stdout:
                out.append(line.rstrip("\r\n"))
                if line.startswith(prefix):
                    return out
            raise RuntimeError("motor yanıt vermeden kapandı")
        finally:
            timer.cancel()

    def close(self) -> None:
        try:
            self.send("quit")
            self.p.wait(3)
        except Exception:
            self.p.kill()


def _options(body: Dict[str, Any], mode: str, multipv: int) -> Dict[str, str]:
    opts = {"Threads": "2", "Hash": "64", "MultiPV": str(multipv), "SacrificeMode": mode}
    if body.get("strategy") in STRATEGIES:
        opts["SacrificeStrategy"] = body["strategy"]
    for name, (lo, hi) in NUMERIC_OPTIONS.items():
        value = (body.get("options") or {}).get(name)
        if value not in (None, ""):
            opts[name] = str(max(lo, min(hi, int(value))))
    return opts


def _white_score(line: str, white_to_move: bool) -> Dict[str, Any]:
    m = re.search(r" score (cp|mate) (-?\d+)", line)
    if not m:
        return {"type": None, "value": None, "label": "-"}
    kind, value = m.group(1), int(m.group(2)) * (1 if white_to_move else -1)
    label = f"#{value}" if kind == "mate" else f"{value / 100:+.2f}"
    return {"type": kind, "value": value, "label": label}


def _san_line(board: chess.Board, moves: List[str]) -> str:
    b, parts = board.copy(), []
    for uci in moves[:12]:
        try:
            mv = chess.Move.from_uci(uci)
            if mv not in b.legal_moves:
                break
            parts.append(b.san(mv))
            b.push(mv)
        except ValueError:
            break
    return " ".join(parts)


def _parse_candidate(board: chess.Board, line: str) -> Dict[str, Any]:
    toks = line.split("info string candidate ", 1)[1].split()
    out: Dict[str, Any] = {"move": toks[0], "san": _san_line(board, toks[:1])}
    i = 1
    while i + 1 < len(toks):
        if toks[i] == "score" and i + 2 < len(toks):
            out["score"] = f"{toks[i + 1]} {toks[i + 2]}"
            i += 3
            continue
        out[toks[i]] = toks[i + 1]
        i += 2
    return out


def search(engine: Engine, board: chess.Board, movetime: int) -> Dict[str, Any]:
    engine.send(f"position fen {board.fen()}")
    engine.send(f"go movetime {movetime}")
    lines = engine.read_until("bestmove")
    pvs: Dict[int, Dict[str, Any]] = {}
    candidates, info = [], ""
    for line in lines:
        if line.startswith("info string candidate "):
            candidates.append(_parse_candidate(board, line))
        elif line.startswith("info string sacrifice "):
            info = line[len("info string sacrifice "):]
        elif line.startswith("info depth ") and " pv " in line and " score " in line:
            rank = int((re.search(r" multipv (\d+)", line) or [0, 1])[1])
            pv = line.split(" pv ", 1)[1].split()
            stat = {k: int(m.group(1)) for k in ("depth", "nodes", "nps")
                    if (m := re.search(rf" {k} (\d+)", line))}
            pvs[rank] = dict(stat, rank=rank, pv=_san_line(board, pv), first=pv[0],
                             score=_white_score(line, board.turn))
    best = lines[-1].split()[1]
    return {"best": best, "best_san": _san_line(board, [best]),
            "lines": [pvs[k] for k in sorted(pvs)], "candidates": candidates, "sacrifice": info}


def analyze(body: Dict[str, Any], exe: str) -> Dict[str, Any]:
    board = chess.Board(str(body.get("fen") or chess.STARTING_FEN))
    if not board.is_valid():
        return {"ok": False, "error": "Geçersiz FEN"}
    if board.is_game_over():
        return {"ok": False, "error": f"Oyun bitmiş konum: {board.result()}"}
    mode = body.get("mode") if body.get("mode") in MODES else "Analysis"
    movetime = max(200, min(20000, int(body.get("movetime", 2000))))
    multipv = max(1, min(5, int(body.get("multipv", 3))))
    opts = _options(body, mode, multipv)
    opts["SacrificeReport"] = "true"
    engine = Engine(exe, opts)
    try:
        return dict(search(engine, board, movetime), ok=True, fen=board.fen(), mode=mode)
    finally:
        engine.close()


def import_pgn(text: str) -> Dict[str, Any]:
    game = chess.pgn.read_game(io.StringIO(text[:200_000]))
    if game is None or game.errors:
        return {"ok": False, "error": "PGN okunamadı veya yasadışı hamle içeriyor"}
    board = game.board()
    moves = []
    for mv in game.mainline_moves():
        moves.append({"ply": len(moves) + 1, "uci": mv.uci(), "san": board.san(mv),
                      "fen_before": board.fen()})
        board.push(mv)
    headers = {k: game.headers.get(k, "") for k in ("White", "Black", "Result", "Event")}
    return {"ok": True, "moves": moves, "final_fen": board.fen(), "headers": headers,
            "result": board.result(claim_draw=True) if board.is_game_over(claim_draw=True)
            else headers["Result"]}


def game_report(body: Dict[str, Any], exe: str) -> Dict[str, Any]:
    """Per-move before/after evaluation with sacrifice class and Brilliant candidates."""
    parsed = import_pgn(str(body.get("pgn", "")))
    if not parsed["ok"]:
        return parsed
    movetime = max(100, min(3000, int(body.get("movetime", 300))))
    engine = Engine(exe, dict(_options(body, "Analysis", 1), SacrificeReport="true"))
    rows, stats = [], {"sacrifices": 0, "brilliant": 0, "unsound": 0, "by_class": {}}
    try:
        engine.send("ucinewgame")
        moves = parsed["moves"][:MAX_REPORT_PLIES]
        boards = [chess.Board(m["fen_before"]) for m in moves] + [chess.Board(parsed["final_fen"])]
        evals = [None if b.is_game_over() else search(engine, b, movetime) for b in boards]
        for i, m in enumerate(moves):
            board, before, after = boards[i], evals[i], evals[i + 1]
            row = {"ply": m["ply"], "san": m["san"], "best": before["best_san"],
                   "before": before["lines"][0]["score"]["label"] if before["lines"] else "-",
                   "after": after["lines"][0]["score"]["label"] if after and after["lines"] else "-"}
            # Material actually offered by the played move, judged on the reply line.
            engine.send(f"position fen {board.fen()}")
            engine.send(f"go movetime {movetime} searchmoves {m['uci']}")
            for line in engine.read_until("bestmove"):
                if line.startswith("info string candidate "):
                    c = _parse_candidate(board, line)
                    if c["move"] == m["uci"]:
                        row["candidate"] = c
                elif line.startswith("info string sacrifice "):
                    kv = line.split()
                    info = dict(zip(kv[3::2], kv[4::2]))
                    if info.get("played_sac") == "true":
                        row.setdefault("candidate", {"sac": "true", "type": info.get("played_type"),
                                                     "class": info.get("sac_class"),
                                                     "brilliant": info.get("brilliant_cand")})
            c = row.get("candidate")
            if c and c.get("sac") == "true":
                stats["sacrifices"] += 1
                cls = c.get("class", "none")
                stats["by_class"][cls] = stats["by_class"].get(cls, 0) + 1
                stats["unsound"] += cls == "unsound"
                stats["brilliant"] += c.get("brilliant") == "true"
            rows.append(row)
    finally:
        engine.close()
    return {"ok": True, "rows": rows, "stats": stats, "headers": parsed["headers"],
            "note": "Brilliant adayı bağımsız bir ölçüttür; Chess.com sınıflandırması değildir."}


def tournaments() -> Dict[str, Any]:
    out = []
    for path in sorted((ROOT_DIR / "results").glob("matches*/*.json")):
        try:
            s = json.loads(path.read_text(encoding="utf-8"))
            out.append({"file": path.name, "a": s["a"], "b": s["b"], "tc": s["tc"],
                        "games": s["games"], "wdl": f"{s['wins']}-{s['draws']}-{s['losses']}",
                        "elo": s.get("elo"), "sacs": s.get("sac_played"),
                        "nps": s.get("avg_nps")})
        except (OSError, ValueError, KeyError):
            continue
    return {"ok": True, "matches": out}


def handle_post(path: str, body: Dict[str, Any], exe: str) -> Dict[str, Any]:
    if path == "/api/import_pgn":
        return import_pgn(str(body.get("pgn", "")))
    if not _BUSY.acquire(blocking=False):
        return {"ok": False, "error": "Başka bir analiz sürüyor"}
    try:
        t0 = time.time()
        res = analyze(body, exe) if path == "/api/analyze" else game_report(body, exe)
        res["seconds"] = round(time.time() - t0, 1)
        return res
    except (ValueError, RuntimeError, OSError) as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        _BUSY.release()
