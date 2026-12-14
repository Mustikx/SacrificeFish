# SacrificeFish 1.1.0 — Algorithm Design (`ALGORITHM_DESIGN.md`)

This document specifies the **Ultimate Sacrifice 3.0** architecture designed to resolve all six root causes identified in `ROOT_CAUSE_ANALYSIS.md` while integrating proven insights from Patricia, AggroChess, and Leela Chess Zero.

---

## 1. Core Architectural Principle

> **Do not reduce sacrifice ambition — increase sacrifice intelligence.**

SacrificeFish 1.1.0 keeps **Stockfish's objective evaluation completely pure** and separates three orthogonal concepts:
1. **Played Sacrifice Detection (Ply 0–2)** vs **PV-Projected Continuation Chains**
2. **Proactive Sacrifice-Creation Setup Evaluation** (when no immediate sound sacrifice exists)
3. **WDL-Anchored 3-Stage Risk & Utility Decision Engine**

---

## 2. Strict Genuine-Sacrifice Verification (Fixing RC-1 & RC-4)

A root move `m = pv[0]` is classified as a **played sacrifice (`playedSac = true`)** if and only if:
- `type_of(movedPiece) != KING` (forced king evasions are NEVER sacrifices).
- Either:
  - `pv[0]` directly initiates a negative-SEE capture/check or quiet en-prise offer (`is_sacrifice_candidate`), AND the opponent's best reply (`pv[1]`) either accepts a net deficit `>= 100 cp` (not immediately recaptured equally on `pv[2]`) OR declines a legal capture of the offered piece (`SAC_DECLINED`), **OR**
  - `pv[0]` is a forcing move (check/capture/attack) that causes a net material deficit `>= 150 cp` within plies 1–3 with no immediate equal recapture.
- **PV-Projected Losses Excluded**: If `pv[0]` is a passive quiet move (e.g., `b7b6`, `h2h4`) and material is only lost 6–12 plies later because the position is bad, `playedSac = false` and `sacrificeScore = 0`. Blunders refuted deeper in the PV can **never** receive a sacrifice bonus.

### Separated Measurement Counters
Every `info string sacrifice ...` line reports:
- `played_sac <true|false>` — Was a genuine sacrifice actually played on ply 0?
- `played_type <queen|rook|exchange|minor|pawn|none>`
- `played_mat <cp>` — Genuine material offered/sacrificed at the root
- `pv_chain_mat <cp>` — Peak net deficit across the full verified PV (anti-double-counting)
- `sac_kind <temporary|permanent|declined|mate_chain|none>`
- `cands_examined <N>` / `cands_verified <N>`
- `wdl_win <0..1000>`, `wdl_draw <0..1000>`, `wdl_loss <0..1000>`, `wdl_drop <0..1000>`
- `setup_score <N>` — Attack-building setup quality
- `sac_depth <plies>` — Actual PV horizon reached (configurable up to `80` half-moves)
- `std_nodes`, `sac_nodes`, `total_nodes` — Exact node split

---

## 3. Proactive Sacrifice-Creation Intelligence (`evaluate_attack_setup`)

Instead of waiting passively for sacrifices to appear (or forcing blunders when none exist), SacrificeFish 1.1.0 evaluates **attack-creation potential** after every root move:
1. **Enemy King Safety & Escape Squares**: Restricting empty unattacked squares adjacent to the enemy king.
2. **Open & Semi-Open Files Near Enemy King**: Files `kf-1 .. kf+1` lacking friendly/enemy pawns.
3. **Coordinated King-Zone Attackers**: Multiple knights, bishops, rooks, and queen targeting the extended enemy king zone.
4. **Piece Activity & Development Lead**: Developed minor pieces off the back rank, centralized pieces, rooks on open files / 7th rank, and piece mobility.
5. **Initiative & Tactical Tension**: Checks, pins/attacks on defended enemy pieces near the king, and pawn storms toward the castled enemy king.

When no verified sacrifice passes Stage 3, Maximum Sacrifice 3.0 compares near-equal objective moves (`lossCp <= 25`, `wdlDrop <= 30`) by `setupScore - 6 * lossCp`, systematically steering into sharp Tal/Nezhmetdinov attacking positions.

---

## 4. Three-Stage WDL-Anchored Decision Engine (Fixing RC-2, RC-3, RC-5)

Using Stockfish's calibrated `UCIEngine::win_rate_model(v, pos)`:
- `win` and `loss` in permille (`0..1000`), `draw = 1000 - win - loss`.
- Expected score `E = win + 0.5 * draw`; `wdlDrop = E_best - E_cand`.

### Stage 1: Potential & Creativity
- Computes `sacrificeScore` (for `playedSac == true`) with high priority for Queen sacrifices, multi-piece chains (`double`, `triple+`, `mega`), quiet offers, king attack, and multi-sacrifice mate chains.
- Computes `setupScore` for attack-building moves.

### Stage 2: Deep Tactical Verification
- Independent root sacrifice candidate enumeration (`enumerate_root_sacrifice_candidates`) promotes top tactical and quiet sacrifice candidates into the iterative deepening root window (`12` candidates in MaxSac 3.0).
- Inside `search<NT>()`, sacrifice candidates within `effective_horizon()` (`40` default in MaxSac 3.0, configurable up to `80` via `SacrificeDepth`) receive anti-pruning protection, lower LMR, and bounded selective `+1` ply extension for checking/queen/rook sacrifices.

### Stage 3: WDL & Objective Risk Gating + Risk-Adjusted Utility
- **Forced Mate**: Never abandon forced mate for a non-mate. Never mix mate scores with centipawn bonuses. Among verified forced mates within tolerance (`+12` full moves in MaxSac 3.0), pick the highest genuine sacrifice score.
- **Winning (`bestObjCp >= 200`)**: Preserve the win (`candCp >= 110`, `wdlDrop <= 80` unless `AllowLosingSacrifices=true`). Pick the highest risk-adjusted genuine sacrifice.
- **Equal / Sharp (`-60 <= bestObjCp < 200`)**:
  - Require `lossCp <= 75` (up to `105` only for genuine Queen sacrifices or strong king attacks with `kingAttackScore >= 160`), `wdlDrop <= 95`, and `candCp >= -90`.
- **Losing (`bestObjCp < -60`)**:
  - Eliminate the death spiral: require `lossCp <= 45` and `wdlDrop <= 55`, favoring counterplay sacrifices (`SAC_COUNTERPLAY`) that maximize practical resistance.
- **Risk-Adjusted Utility**:
  $$\text{utility} = \text{sacrificeScore} - 8 \cdot \text{lossCp} - 6 \cdot \text{wdlDrop}$$
  Sound sacrifices (`lossCp ≈ 0..30`) cleanly beat risky sacrifices (`lossCp ≈ 80..100`) unless the sacrificial compensation is truly extraordinary.
- **Aimless Blunder Rejection**: Even with `AllowLosingSacrifices=true`, aimless hanging pieces with zero attacking/tactical compensation (`isAimless`) are rejected.

---

## 5. Performance Optimizations (Section 12)

1. **Single-Copy `do_move` / `undo_move` PV Analysis**: `select_best_move()` initializes ONE `Position` copy from `rootPos` and replays/undoes each candidate PV in-place, eliminating repeated FEN string serialization and parsing across 12 root candidates.
2. **O(1) Hot-Loop Candidate Detection**: `is_sacrifice_candidate()` uses bitboard lookups with early exits for non-sacrifices.
3. **Lock-Free Per-Worker Node Counters**: Each worker updates `sacNodes` via relaxed load/store without atomic `lock xadd` contention across 8 threads.
4. **Preserved Non-MaxSac Modes**: `Normal`, `Tal`, `Aggressive`, and `Chaos` retain their verified behavior.
