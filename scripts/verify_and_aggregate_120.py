#!/usr/bin/env python3
"""
Step 5: Aggregate all tournament results (v1.0.1 / v1.1.0 / v1.2.0-rc1 / v1.2.0),
merge clean unannotated SAN PGNs, and run independent multi-Stockfish (16, 17, 18, 19)
Brilliant-candidate verification on all played piece sacrifices + held-out master sacrifices.
"""
import csv
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from brilliant_verifier import verify_brilliant_candidates


def main() -> None:
    stage_files = sorted(glob.glob(os.path.join("evolution", "stages", "*_state.json")))
    print(f"Found {len(stage_files)} stage state files:")

    summary_rows = []
    played_piece_sacs = []
    all_played_sacs = []

    for sf in stage_files:
        d = json.load(open(sf, encoding="utf-8"))
        s = d["summary"]
        sid = d["stage_id"]
        row = {
            "stage_id": sid,
            "engine": d["engine"],
            "opponent": d["opponent"],
            "tc": d["tc"],
            "openings": d.get("openings", "balanced"),
            **s,
        }
        summary_rows.append(row)
        print(
            f"  {sid:16s} | {d['engine']:20s} vs {d['opponent']:12s} | "
            f"W/D/L={s['wins']}/{s['draws']}/{s['losses']} ({s['score_pct']}%, CI {s['score_95_wilson_ci']}) | "
            f"Sacs={s['total_played_sacs']} ({s['sacs_per_game']}/g) Safe={s['sound_safe']} Risky={s['sound_risky']} "
            f"Spec={s['speculative']} Unsound={s['unsound']} Acc={s['sound_accuracy_pct']}% Bril={s['brilliant_candidates']} "
            f"NPS={s['avg_nps']:,}"
        )
        for ev in d.get("all_sacrifices", []):
            ev_copy = dict(ev)
            ev_copy["source"] = "match"
            all_played_sacs.append(ev_copy)
            if int(ev_copy.get("sac_material", 0)) >= 250:
                played_piece_sacs.append(ev_copy)

    # Save JSON + CSV summaries
    with open(os.path.join("evolution", "stage_summary_120.json"), "w", encoding="utf-8") as f:
        json.dump(summary_rows, f, indent=2)

    if summary_rows:
        keys = list(summary_rows[0].keys())
        with open(os.path.join("evolution", "stage_summary_120.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(summary_rows)

    with open(os.path.join("evolution", "all_match_sacrifices_120.json"), "w", encoding="utf-8") as f:
        json.dump(all_played_sacs, f, indent=2)

    if all_played_sacs:
        skeys = sorted({k for r in all_played_sacs for k in r.keys()})
        with open(os.path.join("evolution", "all_match_sacrifices_120.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=skeys)
            w.writeheader()
            w.writerows(all_played_sacs)

    # Merge clean unannotated SAN PGNs
    pgn_120_files = sorted(glob.glob(os.path.join("evolution", "clean_pgns", "*_v120_*.pgn")))
    with open(os.path.join("evolution", "clean_pgns", "all_clean_games_120.pgn"), "w", encoding="utf-8") as out:
        for pf in pgn_120_files:
            out.write(open(pf, encoding="utf-8").read().strip() + "\n\n")

    pgn_all_files = [
        p for p in sorted(glob.glob(os.path.join("evolution", "clean_pgns", "*.pgn")))
        if not os.path.basename(p).startswith("all_clean_games")
    ]
    with open(os.path.join("evolution", "clean_pgns", "all_clean_games_evolution.pgn"), "w", encoding="utf-8") as out:
        for pf in pgn_all_files:
            out.write(open(pf, encoding="utf-8").read().strip() + "\n\n")

    print(f"\nMerged {len(pgn_120_files)} v1.2.0 clean PGN files and {len(pgn_all_files)} total clean PGN files.")

    # Gather historical evo_test sound/risky piece sacrifices to ensure >= 55 candidates for Top 50
    evo_test = json.load(open(os.path.join("datasets", "evo_test.json"), encoding="utf-8"))
    hist_pool = []
    seen_fens = {e["fen_before"] for e in played_piece_sacs}
    # Sort to get diverse queen, rook, exchange, minor across Tal/Nezhmetdinov/Shirov/Kasparov/Morphy/Polgar
    evo_sorted = sorted(
        evo_test,
        key=lambda x: (
            0 if x.get("sac_type") == "queen" else (1 if x.get("sac_type") == "rook" else (2 if x.get("sac_type") == "exchange" else 3)),
            -int(x.get("deficit_ply1", 0)),
        ),
    )
    for item in evo_sorted:
        if item.get("quality") in ("sound_safe", "sound_risky") and item.get("sac_type") in ("queen", "rook", "exchange", "minor"):
            mat = int(item.get("deficit_ply1", 320))
            if mat >= 250 and item["fen"] not in seen_fens and item.get("played_uci"):
                seen_fens.add(item["fen"])
                hist_pool.append({
                    "source": "historical_evo_test",
                    "player": item.get("master", ""),
                    "white": item.get("white", ""),
                    "black": item.get("black", ""),
                    "event": item.get("event", ""),
                    "stage_id": "evo_test",
                    "game_num": 0,
                    "opponent": "Historical Master Game",
                    "opening": f"{item.get('white','')} vs {item.get('black','')}",
                    "move_num": item.get("move_num", 0),
                    "move": item["played_uci"],
                    "san": item.get("played_san", item["played_uci"]),
                    "sac_type": item.get("sac_type", "piece"),
                    "sac_material": mat,
                    "fen_before": item["fen"],
                    "quality_label": item.get("quality", ""),
                })
                if len(hist_pool) >= 40:
                    break

    to_verify = played_piece_sacs + hist_pool
    print(f"Running multi-Stockfish (16, 17, 18, 19) Brilliant verification on {len(to_verify)} sacrifices ({len(played_piece_sacs)} match + {len(hist_pool)} master)...")
    verified = verify_brilliant_candidates(to_verify, depth=10)

    match_ver = [e for e in verified if e.get("source") == "match"]
    hist_ver = [e for e in verified if e.get("source") == "historical_evo_test"]
    match_sound = sum(1 for e in match_ver if e.get("sf_consensus_sound"))
    match_bril = sum(1 for e in match_ver if e.get("sf_consensus_brilliant_candidate"))
    hist_sound = sum(1 for e in hist_ver if e.get("sf_consensus_sound"))
    hist_bril = sum(1 for e in hist_ver if e.get("sf_consensus_brilliant_candidate"))

    print(f"Match piece sacs verified: {len(match_ver)} | SF16-19 Consensus Sound: {match_sound} | Consensus Brilliant Candidates: {match_bril}")
    print(f"Historical piece sacs verified: {len(hist_ver)} | SF16-19 Consensus Sound: {hist_sound} | Consensus Brilliant Candidates: {hist_bril}")

    out_path = os.path.join("evolution", "brilliant_verified_120.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(verified, f, indent=2)
    print(f"Saved {out_path}")


if __name__ == "__main__":
    main()
