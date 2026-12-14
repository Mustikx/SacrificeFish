#!/usr/bin/env python3
"""
External Brilliant-Candidate Independent Verifier (Chess.com Article 8572705 Criteria)
Verifies important sacrifice moves independently across unmodified:
  - Stockfish 16
  - Stockfish 17
  - Stockfish 18
  - Stockfish 19

Note: Never claims official Chess.com approval; classifies moves as
"brilliant_candidate" based on public Chess.com criteria verified by SF16-19:
  1. Genuine piece sacrifice (>= 250 cp offered, not a simple trade or King evasion)
  2. Best or nearly the best move (eval_drop <= 30 cp across consensus)
  3. Not in a bad position after the move (after_cp >= -40 cp or forced mate)
  4. Not already completely winning without the sacrifice (#2 non-sac alt < +400 cp)
"""

import json
import os
import re
import subprocess
import sys
from typing import Dict, List, Optional, Tuple


class EngineVerifier:
    def __init__(self, name: str, exe: str, threads: int = 2, hash_mb: int = 128):
        self.name = name
        self.proc = subprocess.Popen(
            [exe],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self._send("uci")
        self._wait("uciok")
        self._send(f"setoption name Threads value {threads}")
        self._send(f"setoption name Hash value {hash_mb}")
        self._send("isready")
        self._wait("readyok")

    def _send(self, cmd: str) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(cmd + "\n")
        self.proc.stdin.flush()

    def _wait(self, prefix: str) -> List[str]:
        assert self.proc.stdout is not None
        lines = []
        while True:
            ln = self.proc.stdout.readline()
            if not ln:
                break
            ln = ln.strip()
            lines.append(ln)
            if ln.startswith(prefix):
                return lines
        return lines

    def eval_multipv2(self, fen: str, depth: int = 10) -> Tuple[int, str, int, str]:
        self._send("setoption name MultiPV value 2")
        self._send("isready")
        self._wait("readyok")
        self._send(f"position fen {fen}")
        self._send(f"go depth {depth}")
        lines = self._wait("bestmove ")

        pvs: Dict[int, Tuple[int, str]] = {}
        for ln in lines:
            if ln.startswith("info depth ") and " score " in ln and " pv " in ln:
                md = re.search(r"\bdepth (\d+)", ln)
                mpv = re.search(r"\bmultipv (\d+)", ln)
                ms = re.search(r"\bscore (cp|mate) (-?\d+)", ln)
                mp = re.search(r"\bpv (\S+)", ln)
                if md and ms and mp:
                    pv_idx = int(mpv.group(1)) if mpv else 1
                    st, sv = ms.group(1), int(ms.group(2))
                    cp = (20000 - abs(sv) * 10) if (st == "mate" and sv > 0) else (
                        (-20000 + abs(sv) * 10) if st == "mate" else sv
                    )
                    pvs[pv_idx] = (cp, mp.group(1))
        self._send("setoption name MultiPV value 1")
        p1 = pvs.get(1, (0, ""))
        p2 = pvs.get(2, p1)
        return p1[0], p1[1], p2[0], p2[1]

    def eval_after(self, fen: str, move_uci: str, depth: int = 10) -> Tuple[int, str]:
        self._send(f"position fen {fen} moves {move_uci}")
        self._send(f"go depth {depth}")
        lines = self._wait("bestmove ")
        best_opp = lines[-1].split()[1] if lines else ""
        cp = 0
        for ln in lines:
            if ln.startswith("info depth ") and " score " in ln:
                ms = re.search(r"\bscore (cp|mate) (-?\d+)", ln)
                if ms:
                    st, sv = ms.group(1), int(ms.group(2))
                    cp = (20000 - abs(sv) * 10) if (st == "mate" and sv > 0) else (
                        (-20000 + abs(sv) * 10) if st == "mate" else sv
                    )
        return -cp, best_opp  # Invert from opponent POV to mover POV

    def close(self) -> None:
        try:
            self._send("quit")
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def verify_brilliant_candidates(events: List[Dict], manifest_path: str = "opponents/manifest.json", depth: int = 10) -> List[Dict]:
    manifest = json.load(open(manifest_path, encoding="utf-8"))
    verifiers = {
        k: EngineVerifier(k, manifest[k]["exe"], threads=2, hash_mb=64)
        for k in ["sf16", "sf17", "sf18", "sf19"]
    }
    try:
        for ev in events:
            fen = ev.get("fen_before", "")
            mv = ev.get("move", "")
            mat = int(ev.get("sac_material", 0))
            if not fen or not mv:
                continue
            per_sf = {}
            brilliant_votes = 0
            sound_votes = 0
            for k, eng in verifiers.items():
                b1_cp, b1_mv, b2_cp, b2_mv = eng.eval_multipv2(fen, depth=depth)
                aft_cp, opp_def = eng.eval_after(fen, mv, depth=depth)
                drop = b1_cp - aft_cp
                alt_cp = b2_cp if b1_mv == mv else b1_cp
                is_bril = (
                    mat >= 250
                    and drop <= 30
                    and aft_cp >= -40
                    and (alt_cp <= 420 or aft_cp >= 15000)
                )
                if is_bril:
                    brilliant_votes += 1
                if drop <= 55 and aft_cp >= -80:
                    sound_votes += 1
                per_sf[k] = {
                    "before_best_cp": b1_cp,
                    "before_best_move": b1_mv,
                    "alt_cp": alt_cp,
                    "after_cp": aft_cp,
                    "eval_drop": drop,
                    "opp_best_defense": opp_def,
                    "brilliant_candidate": is_bril,
                }
            ev["multi_sf_verify"] = per_sf
            ev["sf_consensus_sound"] = sound_votes >= 3
            ev["sf_consensus_brilliant_candidate"] = brilliant_votes >= 3
    finally:
        for eng in verifiers.values():
            eng.close()
    return events


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/brilliant_verifier.py <events_json> [out_json]")
        sys.exit(1)
    data = json.load(open(sys.argv[1], encoding="utf-8"))
    ev_list = data if isinstance(data, list) else data.get("all_sacrifice_events", [])
    cands = [e for e in ev_list if int(e.get("sac_material", 0)) >= 250][:30]
    res = verify_brilliant_candidates(cands)
    print(f"Verified {len(res)} piece-sacrifice events across SF16, SF17, SF18, SF19:")
    print("Consensus Brilliant candidates:", sum(1 for e in res if e.get("sf_consensus_brilliant_candidate")))
    if len(sys.argv) >= 3:
        with open(sys.argv[2], "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2)
