#!/usr/bin/env python3
"""
Hızlı GUI API duman testi (~15 sn).
Uzun test veya turnuva başlatmaz.
"""
import json
import subprocess
import sys
import time
import urllib.request

BASE = "http://127.0.0.1:8777"


def get(path: str):
    with urllib.request.urlopen(BASE + path, timeout=10) as r:
        return r.status, r.read().decode("utf-8"), r.headers


def post(path: str, payload: dict):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        BASE + path,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def main() -> int:
    srv = subprocess.Popen(
        [sys.executable, "gui/server.py", "--port", "8777", "--no-browser"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        # Sunucunun açılmasını bekle
        for _ in range(30):
            try:
                st, html, _ = get("/")
                if st == 200:
                    break
            except Exception:
                time.sleep(0.15)
        else:
            raise RuntimeError("Sunucu açılmadı!")

        assert "SacrificeFish" in html and "Canlı Göstergeler" in html and "<svg" in html
        print("[PASS] GET / -> 200, Türkçe arayüz ve satır içi SVG doğrulandı")

        st, body, _ = get("/api/engines")
        engines = json.loads(body)
        sac_ids = [e["id"] for e in engines["sac_engines"]]
        opp_ids = [e["id"] for e in engines["opp_engines"]]
        assert "sf_120" in sac_ids, sac_ids
        for req_id in ("sf16", "sf17", "sf18", "sf19"):
            assert req_id in opp_ids, opp_ids
        print(f"[PASS] GET /api/engines -> sac={sac_ids}, opp={opp_ids}")

        st, rres = post("/api/random_opponent", {})
        assert rres["ok"] and rres["opponent"]["id"] in opp_ids
        print(f"[PASS] POST /api/random_opponent -> {rres['opponent']['name']}")

        # 1) Motor vs Motor (rastgele rakip, 1800 Elo, 2 iş parçacığı, 250ms)
        st, sres = post(
            "/api/start",
            {
                "mode": "engine_vs_engine",
                "sac_engine": "sf_120",
                "sac_side": "white",
                "opponent": "random",
                "strength": "1800",
                "sac_mode": "MaximumSacrifice",
                "threads": 2,
                "movetime_ms": 250,
            },
        )
        assert sres["ok"], sres
        resolved = sres["state"]["config"]["resolved_opponent"]
        assert resolved in opp_ids

        seen_nps = 0
        seen_depth = 0
        moves_len = 0
        for _ in range(60):
            time.sleep(0.2)
            _, st_txt, _ = get("/api/state")
            cur = json.loads(st_txt)
            seen_nps = max(seen_nps, cur["live"]["nps"])
            seen_depth = max(seen_depth, cur["live"]["depth"])
            moves_len = len(cur["moves"])
            if moves_len >= 2 and seen_nps > 0 and seen_depth > 0:
                break
        assert moves_len >= 2, f"Yeterli hamle yok: {moves_len}"
        assert seen_nps > 0 and seen_depth > 0, (seen_nps, seen_depth)
        print(f"[PASS] Motor vs Motor ({resolved} 1800) -> moves={moves_len}, nps={seen_nps:,}, depth={seen_depth}")

        _, stop_res = post("/api/stop", {})
        assert stop_res["ok"] and stop_res["state"]["status"] == "stopped"
        print("[PASS] POST /api/stop -> status=stopped")

        # 2) İnsan vs Motor
        _, hstart = post(
            "/api/start",
            {
                "mode": "human_vs_engine",
                "human_color": "white",
                "opponent": "sf_120",
                "strength": "max",
                "sac_mode": "MaximumSacrifice",
                "threads": 2,
                "movetime_ms": 250,
            },
        )
        assert hstart["ok"], hstart
        _, hmv = post("/api/human_move", {"uci": "e2e4"})
        assert hmv["ok"], hmv

        replied = False
        for _ in range(60):
            time.sleep(0.2)
            _, st_txt, _ = get("/api/state")
            cur = json.loads(st_txt)
            if len(cur["moves"]) >= 2:
                replied = True
                break
        assert replied, "Motor insan hamlesine yanıt vermedi!"
        print(f"[PASS] İnsan vs Motor -> e2e4 oynandı, motor yanıtladı: {cur['moves'][1]['san']}")

        st, pgn, hdrs = get("/api/pgn")
        assert st == 200 and pgn.startswith("[Event") and "1. e4 " in pgn
        print("[PASS] GET /api/pgn -> temiz SAN PGN doğrulandı")

        _, rstart = post("/api/restart", {})
        assert rstart["ok"] and rstart["state"]["status"] == "running"
        post("/api/stop", {})
        print("[PASS] POST /api/restart & stop -> tamamlandı")
        return 0
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=3)
        except subprocess.TimeoutExpired:
            srv.kill()


if __name__ == "__main__":
    raise SystemExit(main())
