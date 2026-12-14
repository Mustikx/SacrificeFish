#!/usr/bin/env python3
"""Build and label the SacrificeFish 2.0 validation dataset (>= 3000 unique positions).

Sources (all local, see datasets/DATASET_V2.md for provenance):
  1. datasets/evo_{train,dev,test}.json     (2997 positions from master games, v1.2 pipeline)
  2. datasets/sacrifice_{train,dev,val}.json (670 positions, v1.0/1.1 pipeline)
  3. New positions extracted from datasets/raw/*.pgn (endgames, defensive and quiet
     middlegame positions, extra sacrifice candidates).

Every position is re-labelled with an independent reference: unmodified Stockfish 19,
1 thread, fresh hash, fixed node budget (deterministic). Earlier labels (depth 11) are kept
only as metadata.

Split: by game (sha1 of game id + fixed seed) into 60/20/20 train/dev/test. Identical and
colour-mirrored positions are removed across the whole dataset before splitting, so the same
position can never appear in two parts.

Usage: python scripts/build_dataset_v2.py [--nodes 800000] [--workers 2] [--extra 1000]
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import multiprocessing as mp
import os
import random
import sys
import time
from collections import Counter

import chess
import chess.pgn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sfv2_common import (ROOT, Oracle, mirror_key, pos_key, result_class, sac_profile,  # noqa: E402
                         sac_type)

SEED = "sacrificefish-v2-20261213"
DS = os.path.join(ROOT, "datasets")
CACHE_DIR = os.path.join(DS, "v2_cache")


def gid(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:12]


def load_existing():
    items = []
    for sp in ("train", "dev", "test"):
        for x in json.load(open(os.path.join(DS, f"evo_{sp}.json"), encoding="utf-8")):
            items.append({"fen": x["fen"], "played_uci": x["played_uci"], "game_id": x["game_id"],
                          "master": x["master"], "white": x["white"], "black": x["black"],
                          "event": x["event"], "source": "evo_v1.2", "old_quality": x["quality"],
                          "theme_hint": "control" if x.get("is_control") else "master_sacrifice"})
    for sp in ("train", "dev", "val"):
        for x in json.load(open(os.path.join(DS, f"sacrifice_{sp}.json"), encoding="utf-8")):
            items.append({"fen": x["fen"], "played_uci": x["played_uci"],
                          "game_id": gid(x["master"], x["white"], x["black"], x["event"]),
                          "master": x["master"], "white": x["white"], "black": x["black"],
                          "event": x["event"], "source": "sacrifice_v1.0", "old_quality": x["quality"],
                          "theme_hint": "master_sacrifice"})
    return items


def offers_material(board: chess.Board, mv: chess.Move) -> bool:
    """Cheap pre-filter: the moved piece lands on a square attacked by a cheaper piece, or on an
    attacked and undefended square, or captures something cheaper on a defended square."""
    piece = board.piece_at(mv.from_square)
    if piece is None or piece.piece_type == chess.KING:
        return False
    val = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}
    b2 = board.copy(stack=False)
    b2.push(mv)
    attackers = b2.attackers(b2.turn, mv.to_square)
    if not attackers:
        return False
    cheapest = min(val[b2.piece_at(s).piece_type] for s in attackers)
    captured = board.piece_at(mv.to_square)
    gain = val[captured.piece_type] if captured else 0
    defended = bool(b2.attackers(not b2.turn, mv.to_square))
    mine = val[piece.piece_type]
    if not defended:
        return mine - gain >= 1
    return cheapest < mine and mine - gain - cheapest >= 1


def extract_new(target: int, seen: set):
    """Endgame, defensive/quiet middlegame and extra sacrifice-candidate positions."""
    rng = random.Random(SEED)
    games = []
    for path in sorted(glob.glob(os.path.join(DS, "raw", "*.pgn"))):
        master = os.path.splitext(os.path.basename(path))[0]
        with open(path, encoding="latin-1") as f:
            while True:
                try:
                    g = chess.pgn.read_game(f)
                except Exception:
                    continue
                if g is None:
                    break
                games.append((master, g))
    rng.shuffle(games)
    out = []
    quotas = {"endgame": target * 35 // 100, "middlegame": target * 30 // 100,
              "sac_candidate": target - target * 35 // 100 - target * 30 // 100}
    have = Counter()
    for master, g in games:
        if all(have[k] >= quotas[k] for k in quotas):
            break
        h = g.headers
        game_id = gid(master, h.get("White"), h.get("Black"), h.get("Event"), h.get("Date"),
                      h.get("Round"))
        board = g.board()
        cands = []
        for ply, mv in enumerate(g.mainline_moves()):
            if ply >= 12 and not board.is_check():
                npm = sum(v for p, v in ((p, {2: 3, 3: 3, 4: 5, 5: 9}.get(p.piece_type, 0))
                                         for p in board.piece_map().values()))
                kind = None
                if offers_material(board, mv):
                    kind = "sac_candidate"
                elif npm <= 26:
                    kind = "endgame"
                elif ply % 7 == 3:
                    kind = "middlegame"
                if kind:
                    cands.append((kind, board.fen(), mv.uci()))
            board.push(mv)
        rng.shuffle(cands)
        took = Counter()
        for kind, fen, uci in cands:
            if have[kind] >= quotas[kind] or took[kind] >= 1:
                continue
            k, mk = pos_key(fen), mirror_key(fen)
            if k in seen or mk in seen:
                continue
            seen.add(k)
            have[kind] += 1
            took[kind] += 1
            out.append({"fen": fen, "played_uci": uci, "game_id": game_id, "master": master,
                        "white": h.get("White", "?"), "black": h.get("Black", "?"),
                        "event": h.get("Event", "?"), "source": "raw_pgn_v2",
                        "old_quality": None, "theme_hint": kind})
    return out


def split_of(game_id: str) -> str:
    v = int(hashlib.sha1((SEED + game_id).encode()).hexdigest(), 16) % 100
    return "train" if v < 60 else ("dev" if v < 80 else "test")


_ORACLE = None


def _init(nodes: int):
    global _ORACLE
    _ORACLE = Oracle(os.path.join(CACHE_DIR, f"sf19_w{os.getpid()}.jsonl"), nodes=nodes)


def _label(item):
    o = _ORACLE
    fen = item["fen"]
    best = o.query(fen, "best")
    played = o.move_eval(fen, item["played_uci"])
    return item, best, played


def finalize(item, best, played):
    fen = item["fen"]
    bcp, pcp = best["score"], played["score"]
    loss = max(0, bcp - pcp)
    psac = sac_profile(fen, [item["played_uci"]] + played["pv"][1:])
    bsac = sac_profile(fen, best["pv"])
    board = chess.Board(fen)
    npm = sum({2: 3, 3: 3, 4: 5, 5: 9}.get(p.piece_type, 0) for p in board.piece_map().values())
    themes = []
    if abs(bcp) >= 9000:
        themes.append("forced_mate")
    if npm <= 26:
        themes.append("endgame")
    if bcp <= -100:
        themes.append("defense")
    if psac["is_sac"]:
        t = sac_type(psac["deficit2"])
        themes.append(f"{t}_sacrifice")
        if psac["permanent"] and abs(pcp) < 9000:
            themes.append("positional_sacrifice")
        if board.is_capture(chess.Move.from_uci(item["played_uci"])) is False and \
                not board.gives_check(chess.Move.from_uci(item["played_uci"])):
            themes.append("quiet_sacrifice")
    if bsac["is_sac"]:
        themes.append("best_is_sacrifice")
    if item["source"] != "raw_pgn_v2" or item["theme_hint"] == "sac_candidate":
        themes.append("human_master_combination" if psac["is_sac"] else "human_master_move")
    same = result_class(pcp) >= result_class(bcp)
    if psac["is_sac"]:
        if loss <= 30 and same:
            label = "sound_sac"
        elif loss >= 100 or not same:
            label = "unsound_sac"
        else:
            label = "speculative_sac"
    else:
        label = "control_wrong_sac_absent" if not bsac["is_sac"] else "control_best_is_sac"
    zone = "winning" if bcp >= 150 else ("losing" if bcp <= -150 else "equal")
    return dict(item, ref_engine="Stockfish 19 (unmodified)", ref_nodes=best.get("k", "").split("|")[-1],
                ref_best_move=best["move"], ref_best_cp=bcp, ref_best_pv=best["pv"],
                ref_played_cp=pcp, ref_played_pv=played["pv"], ref_loss_cp=loss,
                played_is_sac=psac["is_sac"], played_deficit2=psac["deficit2"],
                played_deficit4=psac["deficit4"], best_is_sac=bsac["is_sac"],
                best_deficit2=bsac["deficit2"], label=label, zone=zone, themes=themes,
                split=split_of(item["game_id"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nodes", type=int, default=800_000)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--extra", type=int, default=1000)
    args = ap.parse_args()

    base = load_existing()
    seen, items, dropped = set(), [], 0
    for x in base:
        try:
            b = chess.Board(x["fen"])
            mv = chess.Move.from_uci(x["played_uci"])
            if not b.is_valid() or mv not in b.legal_moves:
                dropped += 1
                continue
        except Exception:
            dropped += 1
            continue
        k, mk = pos_key(x["fen"]), mirror_key(x["fen"])
        if k in seen or mk in seen:
            dropped += 1
            continue
        seen.add(k)
        items.append(x)
    print(f"existing: {len(base)} -> {len(items)} unique valid ({dropped} dropped)", flush=True)
    extra = extract_new(args.extra, seen)
    print(f"new from raw PGNs: {len(extra)} {Counter(x['theme_hint'] for x in extra)}", flush=True)
    items += extra

    t0 = time.time()
    done = []
    with mp.Pool(args.workers, initializer=_init, initargs=(args.nodes,)) as pool:
        for i, (item, best, played) in enumerate(pool.imap_unordered(_label, items, chunksize=4)):
            done.append(finalize(item, best, played))
            if (i + 1) % 100 == 0:
                el = time.time() - t0
                print(f"  labelled {i + 1}/{len(items)}  {el / 60:.1f} min  "
                      f"eta {(len(items) - i - 1) * el / (i + 1) / 60:.1f} min", flush=True)

    done.sort(key=lambda r: (r["split"], r["game_id"], r["fen"]))
    for sp in ("train", "dev", "test"):
        part = [r for r in done if r["split"] == sp]
        json.dump(part, open(os.path.join(DS, f"v2_{sp}.json"), "w", encoding="utf-8"), indent=1)
    # leakage audit
    keys = {sp: {pos_key(r["fen"]) for r in done if r["split"] == sp} for sp in ("train", "dev", "test")}
    mkeys = {sp: {mirror_key(r["fen"]) for r in done if r["split"] == sp} for sp in keys}
    games = {sp: {r["game_id"] for r in done if r["split"] == sp} for sp in keys}
    leak = {f"{a}-{b}": {"same": len(keys[a] & keys[b]), "mirror": len(keys[a] & mkeys[b]),
                         "games": len(games[a] & games[b])}
            for a in keys for b in keys if a < b}
    summary = {
        "total": len(done), "seed": SEED, "reference": "Stockfish 19 unmodified, 1 thread, "
        f"Hash 64, fresh hash per query, nodes={args.nodes}",
        "splits": {sp: len([r for r in done if r["split"] == sp]) for sp in keys},
        "labels": Counter(r["label"] for r in done),
        "zones": Counter(r["zone"] for r in done),
        "themes": Counter(t for r in done for t in r["themes"]),
        "sources": Counter(r["source"] for r in done),
        "masters": Counter(r["master"] for r in done),
        "leakage": leak,
        "label_minutes": round((time.time() - t0) / 60, 1),
    }
    json.dump(summary, open(os.path.join(DS, "v2_summary.json"), "w", encoding="utf-8"), indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
