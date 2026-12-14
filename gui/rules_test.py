#!/usr/bin/env python3
"""GUI chess-rules regression test (runs the real local server on 127.0.0.1:8778).

Checks, through the HTTP API used by the browser: illegal move rejection, wrong-format moves,
kingside castling, promotion (queen and underpromotion), checkmate and stalemate detection,
custom FEN validation and that the server refuses non-loopback hosts.
"""

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8778"
FAILED = 0


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def post(path, payload):
    req = urllib.request.Request(BASE + path, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:  # API reports rule violations as HTTP 4xx + JSON body
        body = json.loads(e.read().decode("utf-8") or "{}")
        body.setdefault("ok", False)
        return body


def check(name, cond, detail=""):
    global FAILED
    print(("[PASS] " if cond else "[FAIL] ") + name + (f" -- {detail}" if detail else ""))
    if not cond:
        FAILED += 1


def start(fen, color="white"):
    return post("/api/start", {"mode": "human_vs_engine", "human_color": color,
                               "opponent": "sf_200b2", "strength": "1350", "sac_mode": "Balanced",
                               "threads": 1, "movetime_ms": 100, "fen": fen})


def main() -> int:
    bad = subprocess.run([sys.executable, "gui/server.py", "--host", "0.0.0.0", "--port", "8779",
                          "--no-browser"], capture_output=True, text=True, timeout=30)
    check("Server refuses non-loopback host", bad.returncode == 2, bad.stderr.strip()[:80])

    srv = subprocess.Popen([sys.executable, "gui/server.py", "--port", "8778", "--no-browser"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                get("/api/engines")
                break
            except Exception:
                time.sleep(0.2)

        r = start("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
        check("Start from standard FEN", r.get("ok"), str(r)[:80])
        r = post("/api/human_move", {"uci": "e2e5"})
        check("Illegal move e2e5 rejected", not r.get("ok"), r.get("error", ""))
        r = post("/api/human_move", {"uci": "zz99"})
        check("Malformed move rejected", not r.get("ok"), r.get("error", ""))
        post("/api/stop", {})

        r = post("/api/start", {"mode": "human_vs_engine", "human_color": "white",
                                "opponent": "sf_200b2", "fen": "this is not a fen"})
        check("Invalid FEN rejected", not r.get("ok"), r.get("error", "")[:60])

        r = start("r3k2r/pppq1ppp/2npbn2/2b1p3/2B1P3/2NPBN2/PPPQ1PPP/R3K2R w KQkq - 0 1")
        r = post("/api/human_move", {"uci": "e1g1"})
        st = get("/api/state")
        check("Kingside castling e1g1 accepted", r.get("ok") and st["fen"].split()[0].endswith("R4RK1"),
              st["fen"])
        post("/api/stop", {})

        r = start("4k3/1P6/8/8/8/8/8/4K3 w - - 0 1")
        r = post("/api/human_move", {"uci": "b7b8"})
        check("Pawn move to last rank without piece rejected", not r.get("ok"), r.get("error", ""))
        r = post("/api/human_move", {"uci": "b7b8q"})
        st = get("/api/state")
        check("Promotion b7b8q gives a queen", r.get("ok") and "Q" in st["fen"].split()[0], st["fen"])
        post("/api/stop", {})

        start("4k3/1P6/8/8/8/8/8/4K3 w - - 0 1")
        r = post("/api/human_move", {"uci": "b7b8n"})
        st = get("/api/state")
        check("Underpromotion b7b8n gives a knight", r.get("ok") and "N" in st["fen"].split()[0], st["fen"])
        post("/api/stop", {})

        start("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1")
        r = post("/api/human_move", {"uci": "a1a8"})
        st = get("/api/state")
        check("Back-rank checkmate detected", st["status"] == "finished" and st["result"] == "1-0",
              f"{st['status']} {st['result']} {st['termination']}")

        start("7k/8/6K1/8/8/8/8/5Q2 w - - 0 1")
        r = post("/api/human_move", {"uci": "f1f7"})
        st = get("/api/state")
        check("Stalemate detected as draw", st["status"] == "finished" and st["result"] == "1/2-1/2",
              f"{st['status']} {st['result']} {st['termination']}")
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=3)
        except subprocess.TimeoutExpired:
            srv.kill()
    print(f"GUI rules: {'ALL PASSED' if FAILED == 0 else f'{FAILED} FAILED'}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
