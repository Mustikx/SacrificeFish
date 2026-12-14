#!/usr/bin/env python3
"""API tests for the analysis page: real server, real engine, chess-rule edge cases."""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import chess

BASE = "http://127.0.0.1:8779"
ROOT = Path(__file__).resolve().parent.parent
passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    passed, failed = passed + bool(cond), failed + (not cond)
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {'' if cond else detail}")


def call(path, payload=None, headers=None):
    req = urllib.request.Request(
        BASE + path, data=None if payload is None else json.dumps(payload).encode(),
        headers=dict({"Content-Type": "application/json"}, **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            body = r.read().decode("utf-8")
            status = r.status
    except urllib.error.HTTPError as e:
        body, status = e.read().decode("utf-8"), e.code
    return status, json.loads(body) if body.startswith("{") else body


def analyze(fen, **kw):
    return call("/api/analyze", dict({"fen": fen, "movetime": 300, "multipv": 2}, **kw))[1]


def main():
    srv = subprocess.Popen([sys.executable, str(ROOT / "gui" / "server.py"), "--port", "8779",
                            "--no-browser"], cwd=ROOT, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                call("/api/state")
                break
            except OSError:
                time.sleep(0.2)
        status, page = call("/analysis")
        check("analysis page served", status == 200 and "Feda adayları" in page)
        check("foreign Host header refused", call("/api/state", headers={"Host": "evil.example"})[0] == 403)
        check("foreign Origin refused",
              call("/api/import_pgn", {"pgn": "1. e4"}, {"Origin": "http://evil.example"})[0] == 403)

        def legal(fen, res):
            return res.get("ok") and chess.Move.from_uci(res["best"]) in chess.Board(fen).legal_moves

        for name, fen in (
                ("castling position", "r3k2r/pppq1ppp/2n2n2/3pp3/3PP3/2N2N2/PPPQ1PPP/R3K2R w KQkq - 0 8"),
                ("en passant position", "rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3"),
                ("promotion position", "8/P7/1k6/8/8/8/6K1/8 w - - 0 1"),
                ("check evasion", "4k3/8/8/8/8/8/4r3/4K3 w - - 0 1")):
            res = analyze(fen)
            check(f"legal best move: {name}", legal(fen, res), str(res)[:200])
        res = analyze("8/P7/1k6/8/8/8/6K1/8 w - - 0 1")
        check("promotion played", res.get("best", "")[:4] == "a7a8" and len(res["best"]) == 5, res.get("best"))
        check("checkmate rejected as finished",
              not analyze("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3").get("ok"))
        check("stalemate rejected as finished", not analyze("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1").get("ok"))
        check("bare kings rejected as drawn", not analyze("8/8/4k3/8/8/4K3/8/8 w - - 0 1").get("ok"))
        check("invalid FEN rejected", not analyze("not a fen").get("ok"))
        check("illegal position rejected", not analyze("8/8/8/8/8/8/8/8 w - - 0 1").get("ok"))

        res = analyze("r4bnr/pQ3ppp/3pk3/2p5/4PB2/2N5/P1q2PPP/3RK2R w K - 2 16", movetime=1500,
                      options={"VerifyCandidates": 99, "Hash": 9999})
        check("candidate panel reports the rook sacrifice",
              any(c["move"] == "d1d6" and c["sac"] == "true" for c in res.get("candidates", [])),
              str(res.get("candidates")))
        check("multi PV lines returned", len(res.get("lines", [])) == 2)
        check("live stats returned", res["lines"][0].get("depth", 0) > 0 and res["lines"][0].get("nps", 0) > 0)

        pgn = "1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. Qxf7# 1-0"
        status, imp = call("/api/import_pgn", {"pgn": pgn})
        check("PGN import", imp.get("ok") and len(imp["moves"]) == 7 and imp["result"] == "1-0")
        check("PGN with illegal move rejected", not call("/api/import_pgn", {"pgn": "1. e4 e5 2. Ke3"})[1].get("ok"))
        status, rep = call("/api/report", {"pgn": pgn, "movetime": 100})
        check("game report has one row per move", rep.get("ok") and len(rep["rows"]) == 7, str(rep)[:200])
        check("game report has before/after evaluation",
              rep.get("ok") and all(r["before"] != "-" for r in rep["rows"]))
        status, t = call("/api/tournaments")
        check("tournament list", t.get("ok") and isinstance(t["matches"], list) and len(t["matches"]) > 0)
    finally:
        srv.terminate()
        srv.wait(10)
    print(f"ANALYSIS GUI SUMMARY: {passed} PASSED, {failed} FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
