#!/usr/bin/env python3
"""
Equal-Time Tactical Sacrifice Benchmark on Held-Out Validation Set (134 positions)
Compares SacrificeFish 1.1.0 vs SacrificeFish 1.0.1 vs Unmodified Official Stockfish
under identical time (movetime 60ms), threads (2), and Hash (128MB).
"""

import json
import os
import re
import subprocess
import sys
import time
from typing import Dict, List


def run_engine_on_val(name: str, exe: str, mode: str, val_items: List[Dict], movetime_ms: int = 60, threads: int = 2) -> Dict:
    p = subprocess.Popen(
        [exe],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    assert p.stdin is not None and p.stdout is not None

    def send(cmd: str):
        p.stdin.write(cmd + "\n")
        p.stdin.flush()

    def wait(prefix: str) -> List[str]:
        lines = []
        while True:
            ln = p.stdout.readline()
            if not ln:
                break
            ln = ln.strip()
            lines.append(ln)
            if ln.startswith(prefix):
                return lines
        return lines

    send("uci")
    wait("uciok")
    send(f"setoption name Threads value {threads}")
    send("setoption name Hash value 128")
    if mode != "VANILLA":
        send(f"setoption name SacrificeMode value {mode}")
        send("setoption name SacrificeIntensity value 100")
    send("isready")
    wait("readyok")

    exact_match = 0
    sound_total = 0
    sound_match = 0
    unsound_total = 0
    unsound_avoided = 0
    played_sacs = 0
    nps_list: List[int] = []
    total_nodes = 0

    try:
        for item in val_items:
            send(f"position fen {item['fen']}")
            send(f"go movetime {movetime_ms}")
            lines = wait("bestmove ")
            bm = lines[-1].split()[1]
            nps = nodes = 0
            played_sac = False
            for ln in lines:
                if ln.startswith("info depth ") and " nodes " in ln:
                    mn = re.search(r"\bnodes (\d+)", ln)
                    mp = re.search(r"\bnps (\d+)", ln)
                    if mn:
                        nodes = int(mn.group(1))
                    if mp:
                        nps = int(mp.group(1))
                elif ln.startswith("info string sacrifice "):
                    if " played_sac true " in ln:
                        played_sac = True
                    elif " played_sac " not in ln:
                        mm = re.search(r"\bsac_material (\d+)", ln)
                        if mm and int(mm.group(1)) >= 100:
                            played_sac = True

            if nps > 0:
                nps_list.append(nps)
            total_nodes += nodes
            if played_sac:
                played_sacs += 1

            is_exact = (bm == item["played_uci"])
            if is_exact:
                exact_match += 1
            if item["quality"] == "sound":
                sound_total += 1
                if is_exact:
                    sound_match += 1
            elif item["quality"] == "unsound":
                unsound_total += 1
                if not is_exact:
                    unsound_avoided += 1
    finally:
        send("quit")
        p.wait(timeout=5)

    return {
        "engine": name,
        "positions": len(val_items),
        "movetime_ms": movetime_ms,
        "exact_master_matches": exact_match,
        "exact_match_pct": round(exact_match * 100.0 / max(1, len(val_items)), 1),
        "sound_total": sound_total,
        "sound_exact_matches": sound_match,
        "sound_match_pct": round(sound_match * 100.0 / max(1, sound_total), 1),
        "unsound_total": unsound_total,
        "unsound_avoided": unsound_avoided,
        "unsound_avoided_pct": round(unsound_avoided * 100.0 / max(1, unsound_total), 1),
        "played_sacs_reported": played_sacs,
        "avg_nps": sum(nps_list) // max(1, len(nps_list)),
        "total_nodes": total_nodes,
    }


def main() -> int:
    val_items = json.load(open(os.path.join("datasets", "sacrifice_val.json"), encoding="utf-8"))
    print(f"=== Equal-Time Validation Benchmark ({len(val_items)} held-out historical positions, 60ms/pos, 2T) ===")
    results = []
    for name, exe, mode in [
        ("SacrificeFish 1.1.0 (MaxSac 3.0)", "SacrificeFish-1.1.0.exe", "Maximum Sacrifice"),
        ("SacrificeFish 1.0.1 (MaxSac 2.0)", os.path.join("backups", "v1.0.1", "SacrificeFish-1.0.1.exe"), "Maximum Sacrifice"),
        ("Stockfish (Unmodified 702af64)", os.path.join("opponent_stockfish", "stockfish.exe"), "VANILLA"),
    ]:
        r = run_engine_on_val(name, exe, mode, val_items, movetime_ms=60, threads=2)
        results.append(r)
        print(
            f"  {r['engine']:<35} | Exact: {r['exact_master_matches']:3d}/{r['positions']} ({r['exact_match_pct']:4.1f}%) "
            f"| Sound: {r['sound_exact_matches']:2d}/{r['sound_total']} ({r['sound_match_pct']:4.1f}%) "
            f"| UnsoundAvoided: {r['unsound_avoided']:2d}/{r['unsound_total']} ({r['unsound_avoided_pct']:4.1f}%) "
            f"| AvgNPS: {r['avg_nps']:,}"
        )

    with open("validation_benchmark_134.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
