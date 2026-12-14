# SacrificeFish 1.2.0 — Maximum Sacrifice 4.0 & Algorithm Report (`ALGORITHM_REPORT.md`)

## 1. Core Architectural Pillars

1. **Ply-0 Honest Sacrifice Detection (`src/sacrifice.cpp`)**:
   - Distinguishes genuine played sacrifices (`played_sac == true`, `played_mat >= 100`) from deep PV projected lines (`sac_material`).
   - `immediateEqualRecapture` compares recovered balance against `prevBalance - 30` so normal piece exchanges never register as sacrifices.
   - `quiet_offered_piece_value` scopes quiet-offer checks strictly to the newly moved piece square (`movedTo`) rather than re-attributing already-attacked pieces elsewhere on the board.
2. **External Brilliant-Candidate Optimization**:
   - Evaluates Chess.com Article `8572705`-inspired criteria internally during root move selection (`brilliant_cand`, controlled by `BrilliantCandidateWeight = 200`): genuine sacrifice (`>= 250 cp`), objective rank near best (`lossCp <= 30`, `wdlDrop <= 35`), playable post-move score (`>= -40 cp`), and non-trivial winning margin (`alt_cp < 420`).
   - Separately audited offline by unmodified Stockfish 16, 17, 18, and 19 (`scripts/brilliant_verifier.py`).
3. **Position-Class Decision Matrix & Zero-Blunder Guard**:
   - **Winning (`>= +150 cp`)**: Chooses deepest/highest-scoring genuine or multi-piece sacrifice that keeps a decisive win (`>= +120 cp`, WDL drop bounded).
   - **Equal (`[-50, +150) cp`)**: Permits SoundRisky piece/Queen sacrifices (`<= 45 cp` or `<= 60 cp` for multi-depth-stable attacks with `kingAttackScore >= 190`); strictly caps 1-pawn offers (`lossCp <= 18, depthStable >= 1`).
   - **Losing (`< -50 cp`)**: Resists aimless material surrender while permitting counterplay resources; requires explicit `AllowLosingSacrifices=true` for extreme desperation risk.
   - **Forced Mates**: Never drops a shorter forced mate for non-mate play; breaks mate-length ties in favor of higher sacrifice chains.
4. **Horizon & Selective Search**:
   - `SacrificeDepth` spin ranges `1..120` half-moves (default `40`). Measured honestly during `movetime 1200` 4T probes at depth settings `20, 40, 60, 80, 100, 120`, reaching actual PV sacrifice horizons of `15, 21, 20, 12, 29, 17` plies respectively.
   - Selective `+1` ply root/near-root extension (`search<NT>`) and reduced LMR for high-potential tactical sacrifice candidates.
   - Zero external non-GPL code: 100% original SacrificeFish algorithms on top of official GPL-3.0 Stockfish.

## 2. Dataset Composition (`datasets/evo_summary.json`)

- **Total Positions**: `2,997` (`2,410` sacrifices + `587` quiet/trade controls) across 14 aggressive masters, verified by `Stockfish 19 (unmodified, nn-1a298aa575a0.nnue)`.
- **Splits (Game-Disjoint)**: Train `1,757` | Dev `601` | Independent Test `639`.
- **Quality Distribution**: `sound_safe=733`, `sound_risky=817`, `speculative=282`, `unsound=578`, `control_quiet=490`, `control_trade=97`.
- **Piece Distribution**: `queen=453`, `rook=588`, `exchange=215`, `minor=1154`.
