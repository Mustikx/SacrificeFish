#!/usr/bin/env python3
"""NPS and peak RAM on an idle machine: fixed positions, fixed movetime, Hash 128."""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sfv2_common import ROOT, UCI

FENS = ["rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4",
        "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
        "r1b2rk1/pp1nqppp/2pbpn2/3p4/2PP4/2NBPN2/PPQ2PPP/R1B2RK1 w - - 0 9",
        "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1"]
P, N, B1 = "SacrificeFish-2.0.0-beta2.exe", "results/b2nopgo.exe", "SacrificeFish-2.0.0-beta1.exe"
CFG = [("b2 PGO Normal", P, "Normal"), ("b2 no-PGO Normal", N, "Normal"), ("b1 Normal", B1, "Normal"),
       ("b2 PGO Balanced", P, "Balanced"), ("b2 PGO MaxSac", P, "MaximumSacrifice"),
       ("1.2.0 Normal", "SacrificeFish-1.2.0.exe", "Normal")]


def peak_mb(pid):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-Process -Id {pid}).PeakWorkingSet64"],
                       capture_output=True, text=True)
    return round(int(r.stdout.strip() or 0) / 2**20)


out = []
for threads in (1, 2, 4):
    for name, exe, mode in CFG:
        e = UCI(os.path.join(ROOT, exe), {"Threads": str(threads), "Hash": "128", "SacrificeMode": mode})
        nodes = t = 0
        for fen in FENS:
            r = e.go(fen, "movetime 3000")
            nodes += r["nps"] * r["elapsed"]
            t += r["elapsed"]
        rec = {"config": name, "threads": threads, "nps": int(nodes / t), "peak_ram_mb": peak_mb(e.p.pid)}
        e.quit()
        out.append(rec)
        print(rec, flush=True)
        time.sleep(5)
json.dump(out, open(os.path.join(ROOT, "results", "bench_nps_b2.json"), "w"), indent=1)
