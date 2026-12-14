#!/usr/bin/env python3
"""
Pareto Parameter Optimization on SacrificeFish 1.2.0-alpha1 using datasets/evo_dev.json.
NEVER touches datasets/evo_test.json (strictly held-out test split).
Evaluates 5 distinct parameter profiles and computes the Pareto frontier across:
  - sound_sac_match_rate (matching sound_safe + sound_risky master sacrifices)
  - brilliant_cand_rate (external Brilliant-candidate discovery)
  - zero_unsound_rate (avoiding unsound master sacrifices)
  - control_clean_rate (0% false positives on non-sacrifice control positions)
"""

import json
import os
import re
import subprocess
import sys
from typing import Dict, List


PROFILES: List[Dict[str, str]] = [
    {
        "name": "Default-4.0",
        "QueenSacrificeWeight": "100",
        "RookSacrificeWeight": "100",
        "SetupScoreWeight": "100",
        "RiskySacrificeWeight": "100",
        "MultiSacrificeBonus": "100",
        "BrilliantCandidateWeight": "150",
        "SacrificeSearchBudget": "35",
    },
    {
        "name": "BrilliantHunter-4.0",
        "QueenSacrificeWeight": "140",
        "RookSacrificeWeight": "120",
        "SetupScoreWeight": "120",
        "RiskySacrificeWeight": "120",
        "MultiSacrificeBonus": "130",
        "BrilliantCandidateWeight": "220",
        "SacrificeSearchBudget": "45",
    },
    {
        "name": "PrecisionZeroBlunder-4.0",
        "QueenSacrificeWeight": "110",
        "RookSacrificeWeight": "105",
        "SetupScoreWeight": "110",
        "RiskySacrificeWeight": "85",
        "MultiSacrificeBonus": "110",
        "BrilliantCandidateWeight": "180",
        "SacrificeSearchBudget": "40",
    },
    {
        "name": "TalSetup-4.0",
        "QueenSacrificeWeight": "125",
        "RookSacrificeWeight": "115",
        "SetupScoreWeight": "160",
        "RiskySacrificeWeight": "115",
        "MultiSacrificeBonus": "140",
        "BrilliantCandidateWeight": "175",
        "SacrificeSearchBudget": "40",
    },
    {
        "name": "HyperMultiSac-4.0",
        "QueenSacrificeWeight": "160",
        "RookSacrificeWeight": "135",
        "SetupScoreWeight": "110",
        "RiskySacrificeWeight": "130",
        "MultiSacrificeBonus": "180",
        "BrilliantCandidateWeight": "200",
        "SacrificeSearchBudget": "50",
    },
]


def eval_profile(exe: str, prof: Dict[str, str], dev_items: List[Dict], movetime_ms: int = 45) -> Dict:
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
    send("setoption name Threads value 2")
    send("setoption name Hash value 128")
    send("setoption name SacrificeMode value Maximum Sacrifice")
    send("setoption name SacrificeIntensity value 100")
    for k, v in prof.items():
        if k != "name":
            send(f"setoption name {k} value {v}")
    send("isready")
    wait("readyok")

    sound_tot = sound_hit = 0
    unsound_tot = unsound_avoided = 0
    ctrl_tot = ctrl_clean = 0
    brilliant_cnt = 0
    played_sac_cnt = 0

    try:
        for item in dev_items:
            send(f"position fen {item['fen']}")
            send(f"go movetime {movetime_ms}")
            lines = wait("bestmove ")
            bm = lines[-1].split()[1]
            sac_ln = next((l for l in lines if l.startswith("info string sacrifice ")), "")
            is_played = " played_sac true " in sac_ln
            is_bril = " brilliant_cand true " in sac_ln

            if is_played:
                played_sac_cnt += 1
            if is_bril:
                brilliant_cnt += 1

            q = item["quality"]
            if q in ("sound_safe", "sound_risky"):
                sound_tot += 1
                if bm == item["played_uci"] or is_played:
                    sound_hit += 1
            elif q == "unsound":
                unsound_tot += 1
                if bm != item["played_uci"]:
                    unsound_avoided += 1
            elif item.get("is_control"):
                ctrl_tot += 1
                if not is_played:
                    ctrl_clean += 1
    finally:
        send("quit")
        p.wait(timeout=5)

    return {
        "name": prof["name"],
        "params": {k: v for k, v in prof.items() if k != "name"},
        "sound_sac_hit": f"{sound_hit}/{sound_tot}",
        "sound_sac_pct": round(sound_hit * 100.0 / max(1, sound_tot), 1),
        "unsound_avoided": f"{unsound_avoided}/{unsound_tot}",
        "unsound_avoided_pct": round(unsound_avoided * 100.0 / max(1, unsound_tot), 1),
        "ctrl_clean": f"{ctrl_clean}/{ctrl_tot}",
        "ctrl_clean_pct": round(ctrl_clean * 100.0 / max(1, ctrl_tot), 1),
        "brilliant_cands": brilliant_cnt,
        "played_sacs": played_sac_cnt,
    }


def is_dominated(a: Dict, b: Dict) -> bool:
    metrics = ["sound_sac_pct", "unsound_avoided_pct", "ctrl_clean_pct", "brilliant_cands"]
    ge_all = all(b[m] >= a[m] for m in metrics)
    gt_any = any(b[m] > a[m] for m in metrics)
    return ge_all and gt_any


def main() -> int:
    exe = sys.argv[1] if len(sys.argv) > 1 else os.path.join("checkpoints", "SacrificeFish-1.2.0-alpha1.exe")
    dev_all = json.load(open(os.path.join("datasets", "evo_dev.json"), encoding="utf-8"))
    # Stratified 120-position dev slice (60 sound_safe/risky, 30 unsound, 30 controls)
    s_items = [x for x in dev_all if x["quality"] in ("sound_safe", "sound_risky")][:60]
    u_items = [x for x in dev_all if x["quality"] == "unsound"][:30]
    c_items = [x for x in dev_all if x.get("is_control")][:30]
    sample = s_items + u_items + c_items

    print(f"=== Pareto Parameter Optimization on {len(sample)} Dev Positions ({exe}) ===")
    results = []
    for prof in PROFILES:
        r = eval_profile(exe, prof, sample, movetime_ms=45)
        results.append(r)
        print(
            f"  {r['name']:<26} | SoundHit: {r['sound_sac_pct']:5.1f}% ({r['sound_sac_hit']}) "
            f"| UnsoundAvoid: {r['unsound_avoided_pct']:5.1f}% ({r['unsound_avoided']}) "
            f"| CtrlClean: {r['ctrl_clean_pct']:5.1f}% | BrilliantCands: {r['brilliant_cands']}"
        )

    for r in results:
        r["pareto_optimal"] = not any(is_dominated(r, other) for other in results if other is not r)

    print("\nPareto Frontier Profiles:", [r["name"] for r in results if r["pareto_optimal"]])
    os.makedirs("evolution", exist_ok=True)
    with open(os.path.join("evolution", "pareto_profiles.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
