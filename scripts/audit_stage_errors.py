#!/usr/bin/env python3
"""
Audit Stage 1 losses and unsound/speculative sacrifices across all stage state files.
"""
import glob
import json
import os
import sys


def audit(pattern: str) -> None:
    files = sorted(glob.glob(pattern))
    for path in files:
        d = json.load(open(path, encoding="utf-8"))
        s = d["summary"]
        print(f"\n=== {d['stage_id']} ({d['engine']} vs {d['opponent']}, {d['tc']}) ===")
        print(
            f"  W/D/L: {s['wins']}/{s['draws']}/{s['losses']} ({s['score_pct']}%, 95% CI {s['score_95_wilson_ci']}) "
            f"| Sacs: {s['total_played_sacs']} ({s['sacs_per_game']}/g) "
            f"| Safe:{s['sound_safe']} Risky:{s['sound_risky']} Spec:{s['speculative']} Unsound:{s['unsound']} "
            f"| SoundAcc:{s['sound_accuracy_pct']}% Bril:{s['brilliant_candidates']} NPS:{s['avg_nps']:,}"
        )
        for ev in d["all_sacrifices"]:
            if ev.get("sf19_cat") in ("unsound", "speculative"):
                print(
                    f"    [{ev['sf19_cat'].upper():<11}] G{ev['game_num']} m{ev['move_num']:2d} {ev['move']} ({ev['san']}) "
                    f"mat={ev['sac_material']} drop={ev.get('sf19_eval_drop')} before={ev.get('sf19_before_cp')} "
                    f"after={ev.get('sf19_after_cp')} ov={ev['override']} eng_cat={ev['engine_risk_cat']} reason={ev['reason']}"
                )


if __name__ == "__main__":
    pat = sys.argv[1] if len(sys.argv) > 1 else os.path.join("evolution", "stages", "s1_*_state.json")
    audit(pat)
