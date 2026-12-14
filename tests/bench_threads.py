#!/usr/bin/env python3
"""
SacrificeFish 1.0.1 Thread-Scaling Benchmark (1, 2, 4, 8 threads)
Measures real NPS, total nodes, standard nodes, and sacrifice nodes.
"""

import os
import re
import subprocess
import sys
import time
from typing import Dict


def run_bench_position(exe: str, mode: str, threads: int, hash_mb: int = 256, depth: int = 12) -> Dict:
    fen = "r2q1rk1/ppp2ppp/2n1bn2/2bpp3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 8"
    p = subprocess.Popen(
        [exe],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    assert p.stdin is not None and p.stdout is not None
    p.stdin.write("uci\n")
    p.stdin.flush()
    while True:
        ln = p.stdout.readline()
        if not ln or ln.strip() == "uciok":
            break

    p.stdin.write(f"setoption name Threads value {threads}\n")
    p.stdin.write(f"setoption name Hash value {hash_mb}\n")
    p.stdin.write(f"setoption name SacrificeMode value {mode}\n")
    p.stdin.write("setoption name SacrificeIntensity value 100\n")
    p.stdin.write("isready\n")
    p.stdin.flush()
    while True:
        ln = p.stdout.readline()
        if not ln or ln.strip() == "readyok":
            break

    t0 = time.perf_counter()
    p.stdin.write(f"position fen {fen}\n")
    p.stdin.write(f"go depth {depth}\n")
    p.stdin.flush()

    nodes = nps = std_nodes = sac_nodes = sac_depth = 0
    bestmove = ""
    while True:
        ln = p.stdout.readline()
        if not ln:
            break
        ln = ln.strip()
        if ln.startswith("info depth ") and " nodes " in ln:
            m_n = re.search(r"\bnodes (\d+)", ln)
            m_p = re.search(r"\bnps (\d+)", ln)
            if m_n:
                nodes = int(m_n.group(1))
            if m_p:
                nps = int(m_p.group(1))
        elif ln.startswith("info string sacrifice "):
            m_std = re.search(r"\bstd_nodes (\d+)", ln)
            m_sac = re.search(r"\bsac_nodes (\d+)", ln)
            m_tot = re.search(r"\btotal_nodes (\d+)", ln)
            m_sd = re.search(r"\bsac_depth (\d+)", ln)
            if m_std:
                std_nodes = int(m_std.group(1))
            if m_sac:
                sac_nodes = int(m_sac.group(1))
            if m_tot:
                nodes = int(m_tot.group(1))
            if m_sd:
                sac_depth = int(m_sd.group(1))
        elif ln.startswith("bestmove "):
            bestmove = ln.split()[1]
            break

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    p.stdin.write("quit\n")
    p.stdin.flush()
    p.wait(timeout=5)
    calc_nps = int(nodes * 1000 / max(1, elapsed_ms))
    return {
        "mode": mode,
        "threads": threads,
        "depth": depth,
        "elapsed_ms": elapsed_ms,
        "nodes": nodes,
        "std_nodes": std_nodes if mode != "Normal" else nodes,
        "sac_nodes": sac_nodes,
        "sac_depth": sac_depth,
        "nps": max(nps, calc_nps),
        "bestmove": bestmove,
    }


def main() -> int:
    exe = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "SacrificeFish-1.0.1.exe"
    )
    print(f"=== SacrificeFish 1.0.1 Thread-Scaling Benchmark ===")
    print(f"Binary: {exe}\n")
    print(f"{'Mode':<18} {'Thr':>3} {'Time(ms)':>9} {'TotalNodes':>12} {'StdNodes':>12} {'SacNodes':>11} {'SacD':>4} {'NPS':>11} {'Move':>6}")
    print("-" * 96)
    for mode in ["Normal", "MaximumSacrifice"]:
        for thr in [1, 2, 4, 8]:
            d = 12 if thr >= 2 else 11
            r = run_bench_position(exe, mode, thr, hash_mb=256, depth=d)
            print(
                f"{r['mode']:<18} {r['threads']:>3} {r['elapsed_ms']:>9,} "
                f"{r['nodes']:>12,} {r['std_nodes']:>12,} {r['sac_nodes']:>11,} "
                f"{r['sac_depth']:>4} {r['nps']:>11,} {r['bestmove']:>6}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
