# SacrificeFish Technical Architecture

SacrificeFish is a C++20/C++17-compatible, GPL-3.0, high-performance UCI chess engine derived from the official Stockfish codebase.

## 1. Design Philosophy

Rather than replacing Stockfish's proven bitboard representation, legal move generator, transposition table, NNUE evaluation, or SMP threading, SacrificeFish adds a **modular, isolated Sacrifice Search & Evaluation layer** (`src/sacrifice.h` and `src/sacrifice.cpp`) with minimal, targeted hooks into:

- `src/engine.cpp` — Registers all SacrificeFish UCI options with defaults.
- `src/ucioption.cpp` — Supports `"Maximum Sacrifice"` (with space) as an alias for `"MaximumSacrifice"` while keeping UCI `combo` syntax valid.
- `src/search.h` & `src/search.cpp` — Loads per-search `Sacrifice::Config`, expands internal candidate evaluation (`sacSearchedMultiPV`), allocates extra search budget to sacrifice candidates within `SacrificeDepth`, and performs post-search sacrifice selection and analysis reporting.
- `src/uci.cpp` — Adds the `sacanalyze <move>` diagnostic command for exhaustive legal-reply inspection and updates help/license text.
- `src/misc.cpp` — Updates `engine_version_info()` to report `SacrificeFish 1.0 (Stockfish dev)`.

When `SacrificeMode` is set to `Normal` (or `SacrificeIntensity` is `0`), SacrificeFish bypasses all sacrifice hooks and runs standard Stockfish search unmodified.

## 2. Base Piece Weights

The sacrifice evaluator uses the specified base centipawn weights:

| Piece  | Value |
|--------|-------|
| Pawn   | 100   |
| Knight | 320   |
| Bishop | 330   |
| Rook   | 500   |
| Queen  | 900   |

## 3. Sacrifice Search System

### 3.1 In-Tree Candidate Detection (`Sacrifice::is_sacrifice_candidate`)
Within `ss->ply < SacrificeDepth`, the search flags a move as a sacrifice candidate if:
1. **Tactical sacrifice**: It is a capture or check with negative Static Exchange Evaluation (`!pos.see_ge(move, 0)`), covering queen/rook/exchange/minor/pawn sacrifices and sacrificial checks (e.g., `Rxd6+`, `Bxh7+`, `Qxe6`).
2. **Quiet sacrifice**: It is a non-capture move placing a piece on a square attacked by a strictly cheaper enemy piece or leaving a non-pawn piece undefended en prise.

### 3.2 Extra Search Budget & Anti-Pruning
When a move is flagged as a sacrifice candidate and `SacrificeSearchBudget > 0`:
- Early shallow-depth pruning (Step 15 futility and negative-SEE pruning) is **bypassed** so Stockfish does not discard sacrificial ideas prematurely.
- Late Move Reductions (LMR, Step 18) are **lowered** proportionally to `SacrificeSearchBudget` and `SacrificeIntensity`, with an extra boost for checking sacrifices.

### 3.3 Internal Multi-Candidate Root Evaluation
When `SacrificeMode != Normal` and `SacrificeIntensity > 0`, `iterative_deepening()` widens its internal `multiPV` target:
- `Tal`: 5 candidates
- `Aggressive`: 6 candidates
- `Chaos`: 7 candidates
- `MaximumSacrifice`: 9 candidates

Standard UCI `info ... multipv N` output continues to honor the user-configured `MultiPV` option.

## 4. Genuine Sacrifice Evaluator (`Sacrifice::analyze_pv`)

For each searched PV (up to `SacrificeDepth` half-moves, default `20`):

- **Anti-Double-Counting**: Tracks the high-water mark (`maxDeficit`) of the net material deficit relative to the root position. Only *increases* in net deficit beyond the previous peak count as new sacrifice events.
- **Trade Exclusion**: Immediate equal recaptures on the following ply (where balance returns to within 30 cp of root material) are excluded so normal exchanges (`QxQ`, `BxN`) are never misclassified as sacrifices.
- **Classification Flags**:
  - `queen`, `rook`, `exchange`, `minor`, `pawn`
  - `quiet` (non-capture, non-check material offer)
  - `double` / `triple+` (multiple distinct sacrifice events)
  - `consecutive` (back-to-back plies deepening the deficit)
  - `positional` (material deficit persists through the end of the PV without forced mate)
  - `declined` (opponent had a legal capture of the offered piece and declined)
  - `mate_chain` (objective score is a forced mate)
- **King Attack Score**: Evaluates attacker pieces hitting the extended enemy king zone plus open/semi-open files adjacent to the enemy king, scaled by `KingAttackWeight`.
- **Blunder Rejection**: If the line yields a losing objective evaluation (`<= -200 cp` from an equal/winning root, or mated) and neither `AllowLosingSacrifices` nor `MaximumSacrifice` is active, it is flagged `isBlunder = true` and rejected.

## 5. Modes and Mate Handling

| Mode | Eval Loss Cap | Mate Tolerance | Losing Sacs |
|------|---------------|----------------|-------------|
| `Normal` | 0 cp | 0 moves | Never |
| `Tal` | 45 cp | +1 move | Only if explicitly enabled |
| `Aggressive` | 120 cp | +2 moves | Only if explicitly enabled |
| `Chaos` (default) | 220 cp (up to 300 cp when winning by >400 cp) | +3 moves | Only if explicitly enabled |
| `MaximumSacrifice` | Unlimited | +10 moves | Always allowed |

When a forced mate is found, SacrificeFish **never abandons a forced mate for a non-mate**. It selects the verified forced mate within the mode's mate-length tolerance that contains the highest genuine sacrifice score.

## 6. UCI Analysis Output

After root selection (when `SacrificeMode != Normal`), SacrificeFish prints a standard-compliant `info string sacrifice ...` line before `bestmove`:

```text
info string sacrifice move <uci> override <true|false> obj_score <cp X|mate Y> sac_score <N> sac_material <cp> recovered <cp> sac_chain <flags> best_defense <uci|none> defense_status <accepted|declined|forced|quiet_defense|none> risk <low|medium|high|extreme> [mate <N>] reason <reason>
```

## 7. Licensing

SacrificeFish is distributed under the **GNU General Public License v3.0 (GPL-3.0)**, matching upstream Stockfish. Full license text is included in `Copying.txt`.
