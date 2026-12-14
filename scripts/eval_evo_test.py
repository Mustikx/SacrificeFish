#!/usr/bin/env python3
"""
Equal-Time Benchmark on Held-Out datasets/evo_test.json (200 stratified positions)
Compares SacrificeFish 1.0.1, 1.1.0, 1.2.0, and Unmodified Official Stockfish 19
under identical movetime (60ms/pos), Threads=2, Hash=128MB.
"""

import json
import os
import re
import subprocess
import sys
from typing import Dict, List


def eval_engine(name: str, exe: str, mode: str, items: List[Dict], movetime_ms: int = 60, threads: int = 2) -> Dict:
    p = subprocess.Popen(
        [exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1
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

    exact = sound_tot = sound_exact = sound_sac = uns_tot = uns_av = ctrl_tot = ctrl_fp = bril_cnt = 0
    nps_list = []

    try:
        for it in items:
            send("ucinewgame")
            send("isready")
            wait("readyok")
            send(f"position fen {it['fen']}")
            send(f"go movetime {movetime_ms}")
            lines = wait("bestmove ")
            bm = lines[-1].split()[1]
            nps = 0
            sac_ln = ""
            for ln in lines:
                if ln.startswith("info depth ") and " nps " in ln:
                    m = re.search(r"\bnps (\d+)", ln)
                    if m:
                        nps = int(m.group(1))
                elif ln.startswith("info string sacrifice "):
                    sac_ln = ln
            if nps > 0:
                nps_list.append(nps)

            is_played = (" played_sac true " in sac_ln) if " played_sac " in sac_ln else (
                bool(re.search(r"\bsac_material ([1-9]\d{2,})", sac_ln))
            )
            is_bril = " brilliant_cand true " in sac_ln
            if is_bril:
                bril_cnt += 1

            is_ex = (bm == it["played_uci"])
            if is_ex:
                exact += 1

            q = it["quality"]
            if q in ("sound_safe", "sound_risky"):
                sound_tot += 1
                if is_ex:
                    sound_exact += 1
                if is_ex or is_played:
                    sound_sac += 1
            elif q == "unsound":
                uns_tot += 1
                if not is_ex:
                    uns_av += 1
            elif it.get("is_control"):
                ctrl_tot += 1
                if is_played:
                    ctrl_fp += 1
    finally:
        send("quit")
        p.wait(timeout=5)

    return {
        "engine": name,
        "positions": len(items),
        "exact_matches": exact,
        "exact_pct": round(exact * 100.0 / max(1, len(items)), 1),
        "sound_tot": sound_tot,
        "sound_exact": sound_exact,
        "sound_exact_pct": round(sound_exact * 100.0 / max(1, sound_tot), 1),
        "sound_sac_found": sound_sac,
        "sound_sac_pct": round(sound_sac * 100.0 / max(1, sound_tot), 1),
        "unsound_tot": uns_tot,
        "unsound_avoided": uns_av,
        "unsound_avoided_pct": round(uns_av * 100.0 / max(1, uns_tot), 1),
        "ctrl_tot": ctrl_tot,
        "ctrl_false_pos": ctrl_fp,
        "ctrl_clean_pct": round((ctrl_tot - ctrl_fp) * 100.0 / max(1, ctrl_tot), 1),
        "brilliant_cands": bril_cnt,
        "avg_nps": sum(nps_list) // max(1, len(nps_list)),
    }


def main() -> int:
    test_all = json.load(open(os.path.join("datasets", "evo_test.json"), encoding="utf-8"))
    s_items = [x for x in test_all if x["quality"] in ("sound_safe", "sound_risky")][:110]
    u_items = [x for x in test_all if x["quality"] == "unsound"][:40]
    c_items = [x for x in test_all if x.get("is_control")][:50]
    items = s_items + u_items + c_items

    manifest = json.load(open(os.path.join("opponents", "manifest.json"), encoding="utf-8"))
    engines = [
        ("SacrificeFish 1.2.0 (MaxSac 4.0)", "SacrificeFish-1.2.0.exe", "Maximum Sacrifice"),
        ("SacrificeFish 1.1.0 (MaxSac 3.0)", os.path.join("backups", "v1.1.0", "SacrificeFish-1.1.0.exe"), "Maximum Sacrifice"),
        ("SacrificeFish 1.0.1 (MaxSac 2.0)", os.path.join("backups", "v1.0.1", "SacrificeFish-1.0.1.exe"), "Maximum Sacrifice"),
        ("Stockfish 19 (Unmodified)", manifest["sf19"]["exe"], "VANILLA"),
    ]

    print(f"=== Held-Out Evo Test Set Benchmark ({len(items)} positions: {len(s_items)} sound, {len(u_items)} unsound, {len(c_items)} controls, 60ms/pos, 2T) ===")
    out = []
    for name, exe, mode in engines:
        r = eval_engine(name, exe, mode, items, movetime_ms=60, threads=2)
        out.append(r)
        print(
            f"  {r['engine']:<33} | Exact:{r['exact_matches']:3d}/200 ({r['exact_pct']:4.1f}%) "
            f"| SoundSac:{r['sound_sac_found']:3d}/{r['sound_tot']} ({r['sound_sac_pct']:4.1f}%) "
            f"| UnsoundAvoid:{r['unsound_avoided']:2d}/{r['unsound_tot']} ({r['unsound_avoided_pct']:4.1f}%) "
            f"| CtrlClean:{r['ctrl_clean_pct']:5.1f}% | Bril:{r['brilliant_cands']:2d} | NPS:{r['avg_nps']:,}"
        )

    with open(os.path.join("evolution", "evo_test_benchmark_200.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
