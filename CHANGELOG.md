# Changelog

All notable changes to SacrificeFish are documented in this file.

## [2.0.0-beta2] - 2026-12-14

### Added
- Staged sacrifice search: unmodified main search, then focused verification of planned candidates.
  `SacrificeStrategy` (Static, Dynamic, Forcing, Compensation, Adaptive, WdlRisk, Hybrid) and ten
  tuning options; phase-aware WDL gate.
- `Analysis` mode and `SacrificeReport` (`info string candidate ...` per verified move).
- GUI analysis page: candidates, multi-PV, FEN/PGN import/export, per-move game report, match table;
  foreign Host/Origin requests are refused.
- `tests/test_sacrificefish_v3.py`, `gui/analysis_test.py`, v3 dataset extension, parameter search,
  match runner checkpoints and SPRT.

### Changed
- `MaximumSacrifice` sacrifices more: every offer is screened, the four cheapest are verified, and offers
  costing up to `MaxSacLossLimit` (default 400 cp) are played even when unsound. A won game must stay at
  least +1.50. This is weaker than before (see `BETA_REPORT_2.0.0-beta2.md`).

### Fixed
- Unstable `Rxd6+` regression: the move is a forced mate that the fixed-depth root search could not
  resolve reliably; focused verification resolves it.
- Test harness treated a score of 0 as missing (`score or -999`).

## [1.2.0] - 2026-12-13 – Project Evolution (Maximum Sacrifice 4.0 + External Brilliant Optimization)

### Added
- **Maximum Sacrifice 4.0 (`src/sacrifice.h`, `src/sacrifice.cpp`)**:
  - **External Brilliant-Candidate Optimization (`BrilliantCandidateWeight=200`)**: Targets Chess.com Article `8572705` public criteria (genuine piece sacrifice `>=250 cp`, objective move rank near best, playable post-move position, non-trivial alternative) and exposes `brilliant_cand` + `risk_cat` (`sound_safe`, `sound_risky`, `speculative`, `unsound`) in `info string sacrifice`.
  - **Multi-Dimensional Risk & Complexity Matrix**: Evaluates `complexity`, opponent defensive branching (`def_opts`), and cross-depth score consistency (`depth_drop`, `depth_stable`) to boost `SoundRisky` attacks while suppressing blind blunders.
  - **Expanded Horizon up to 120 Half-Moves**: `SacrificeDepth` spin expanded `1..120` (default `40`) with honest reached PV horizon reporting (`sac_depth`).
  - **4 Pareto-Tuned UCI Weights (`src/engine.cpp`)**: `SetupScoreWeight=140`, `RiskySacrificeWeight=115`, `MultiSacrificeBonus=135`, `BrilliantCandidateWeight=200`.
- **2,997-Position Master Sacrifice Dataset (`datasets/`)**: Independently verified by unmodified Stockfish 19 (`nn-1a298aa575a0.nnue`), game-disjoint split (`evo_train=1757`, `evo_dev=601`, `evo_test=639`).
- **Multi-Stockfish Verification Suite (`scripts/brilliant_verifier.py`) & Crash-Resumable Staged Runner (`tests/run_evolution_tournament.py`, `scripts/run_all_stages.ps1`)**: Unmodified official Stockfish 16, 17, 18, and 19 binaries verified in `opponents/manifest.json`; emits clean unannotated SAN PGNs (`evolution/clean_pgns/`).
- **311-Check Automated Test Suite (`tests/test_sacrificefish_120.py`)**: All 39 original v1.0 checks preserved + 20 v1.2.0 checks + 12 root-cause regressions + 240 `evo_test` checks (**311/311 passing**).
- **v1.1.0 Backup & Reports**: Full `1.1.0` backup in `backups/v1.1.0/`, plus `EVOLUTION_LOG.md`, `ALGORITHM_REPORT.md`, `RISK_ANALYSIS_REPORT.md`, `STOCKFISH_16..19_REPORT.md`, `FINAL_COMPARISON.md`, `TOP_50_SACRIFICES.md`.

### Fixed
- Fixed `immediateEqualRecapture` in `src/sacrifice.cpp` comparing recapture balance against `prevBalance - 30` instead of `rootMaterial - 30` (reducing control false positives from `6/60` to `0/60`).
- Fixed `quiet_offered_piece_value` in `src/sacrifice.cpp` scanning unrelated already-attacked squares on the board, eliminating phantom Queen sacrifice misattributions (`G3 m7 Re1`).
- Tightened equal-position 1-pawn overrides (`lossCp <= 18, wdlDrop <= 22, depthStableCount >= 1`) and excluded non-sacrifice rejected/endgame tags in tournament statistics.

### Verified Results
- **Held-Out 200-Pos `evo_test.json` Benchmark (`60ms/pos`, 2T)**: `115/200 (57.5%)` exact matches, `91/110 (82.7%)` SoundSac (vs Stockfish 19's `83/110 = 75.5%`), **`100.0%` Control Clean (`0/50` false positives)**, **`17` Brilliant candidates**.
- **Short Controlled Matches (`15+0.3s`, 2T, 256MB Hash)**:
  - vs Stockfish 16 (2 balanced + 2 tactical): `50.0%` balanced score (`0/2/0`, `7/7 = 100%` sound, `3` Bril) + `25.0%` tactical (`3/3 = 100%` sound).
  - vs Stockfish 19 (4 balanced): **`37.5%` (`0/3/1`, `8/10 = 80.0%` sound, `0` unsound, `2` Bril)** vs `1.1.0`'s `0.0%` (`0/0/4`, `26.9%` sound).
  - vs Stockfish 17 (2 balanced): `25.0%` (`0/1/1`, `1/3` sound) | vs Stockfish 18 (4 balanced): `12.5%` (`0/1/3`, `6/14` sound).
- **Multi-Stockfish (16–19) Consensus**: `7` consensus Brilliant candidates played live in matches + `22` across historical `evo_test` masters (`29` total).
- **PGO AVX2+LTO Throughput**: Cooled `Normal 8T = 4,273,270 NPS`, `MaxSac 8T = 3,522,263 NPS` (`alpha1-pgo` peak `4,707,187 NPS`, match peak `8,326,360 NPS`).

## [1.1.0] - 2026-12-13 – Project Ultimate Sacrifice

### Added
- **Maximum Sacrifice 3.0 (`src/sacrifice.h`, `src/sacrifice.cpp`)**:
  - Strict separation of **actually played ply-0 sacrifices (`played_sac`)** vs PV-projected continuations, completely eliminating phantom Queen sacrifices on forced King evasions and passive blunders.
  - **Stockfish WDL Integration (`UCIEngine::wdl_values`)**: Three-stage WDL-anchored decision engine using real Win/Draw/Loss permille probabilities (`wdl`, `wdl_drop`) and risk-adjusted utility (`utility = sacScore - 8*lossCp - 6*wdlDrop`).
  - **Proactive Sacrifice-Creation Intelligence (`evaluate_attack_setup`)**: Scores enemy king safety, escape squares, open files, coordinated king-zone attackers, development lead, and piece mobility to steer equal positions into sharp attacking battlegrounds before striking.
  - **Eliminated Losing-Position Death Spiral**: Tightened losing-position eval loss cap (`<= 45 cp`, `wdlDrop <= 55`) while supporting defensive and counterplay sacrifices (`SAC_DEFENSIVE`, `SAC_COUNTERPLAY`).
  - **Extended Horizon up to 80 Half-Moves**: `SacrificeDepth` spin expanded to `1..80` (with actual reached depth reported as `sac_depth`).
  - **Single-Copy `do_move`/`undo_move` PV Analysis**: Eliminated repeated FEN serialization/parsing across root candidates (+9.0% NPS on equal-time validation benchmark).
- **Verified Historical Sacrifice Dataset (`datasets/`)**: 670 real historical master sacrifices from Alekhine, Anderssen, Fischer, Kasparov, Morphy, Shirov, Tal, and Nezhmetdinov, independently verified by unmodified Stockfish and split into `train` (402), `dev` (134), and `val` (134).
- **EAS-Style PGN Analyzer**: `scripts/eas_analyzer.py` (strictly separated from SacrificeFish internal counters).
- **104-Check Automated Test Suite**: `tests/test_sacrificefish_110.py` (all 39 original v1.0 tests preserved unchanged + 65 new checks = **104/104 passing**).
- **Full Research & Engineering Reports**: `ROOT_CAUSE_ANALYSIS.md`, `COMPETITOR_RESEARCH.md`, `ALGORITHM_DESIGN.md`, `OPTIMIZATION_REPORT.md`, `SACRIFICE_ACCURACY_REPORT.md`, `BENCHMARK_REPORT.md`, `TEST_REPORT.md`.
- **v1.0.1 Backup**: Full binary, source, and partial tournament logs preserved in `backups/v1.0.1/`.

### Verified Results
- Held-out 134-position historical benchmark (60ms/pos, 2T): **93/134 (69.4%)** exact master matches (up from 47.0% in 1.0.1; unmodified Stockfish scored 92/134 = 68.7%).
- Controlled 4-game match vs unmodified Stockfish (same openings as 1.0.1): **0/1/3** (drew Game 1 in 98 moves with 8 sound & 0 unsound sacrifices), average game length jumped from **19.5 -> 73.8 moves**, unsound sacrifices dropped from **36 -> 4 (-89%)**.

## [1.0.1] - 2026-12-13 – Maximum Sacrifice Overhaul

### Added
- **Maximum Sacrifice 2.0**:
  - Independent root sacrifice candidate enumeration (`Sacrifice::enumerate_root_sacrifice_candidates` and `root_sacrifice_potential`) that promotes bold queen, rook, minor, and quiet sacrifice candidates directly into the iterative deepening root search window rather than relying solely on Stockfish's default MultiPV ordering.
  - Extended sacrifice analysis horizon up to **40 half-moves** (`MaxSacrificeHorizonPlies = 40`) with actual reached depth reported as `sac_depth`.
  - Bounded **selective depth extension** (`+1` ply) for checking, queen, and rook sacrifice candidates near the root inside `search<NT>()`.
  - Enhanced **king attack & escape square evaluation** (`enemy_king_escape_squares`), rewarding escape-square restriction, pawn shield damage, and open/semi-open files near the enemy king.
  - **Mega-sacrifice classification** (`SAC_MEGA` for 4+ distinct sacrifice events, e.g., `Q+R+R+minor`), strong Queen sacrifice priority, and multi-sacrifice mate-chain bonuses.
  - **Position-class aware selection** in Maximum Sacrifice 2.0: preserves wins in winning positions (unless `AllowLosingSacrifices` is explicitly enabled), encourages creative/risky sacrifices in equal positions, and seeks complex counterplay sacrifices in losing positions.
  - **Aimless blunder detection** (`isAimless`): rejects hanging pieces with zero attacking/tactical/positional compensation even when `AllowLosingSacrifices=true`.
  - Accurate **per-thread node accounting** (`std_nodes`, `sac_nodes`, `total_nodes`) using relaxed per-worker storage to avoid atomic `lock xadd` contention on 8-thread systems.
  - Detailed UCI `info string sacrifice ...` fields: `sac_depth`, `escape_sq`, `q_sac`, `r_sac`, `m_sac`, `p_sac`, `std_nodes`, `sac_nodes`, `total_nodes`.
- **Backup**: SacrificeFish 1.0 binary and modified source files backed up to `backups/v1.0/`.
- **Extended Test Suite**: `tests/test_sacrificefish_101.py` (retains all 39 original tests unchanged + 15 new Maximum Sacrifice 2.0 tests = **54/54 passing**).
- **Thread-Scaling Benchmark**: `tests/bench_threads.py` (1, 2, 4, 8 threads).
- **Full Tournament Harness**: `tests/run_tournament.py` with real clock control (`180+2s`), PGN/UCI log/JSON/CSV generation, system RAM/thermal sampling, and post-game independent verification via unmodified Stockfish.

### Preserved
- Exact behavior of `Normal`, `Tal`, `Aggressive`, and `Chaos` modes preserved and verified via regression tests.
- All 39 original v1.0 automated tests pass without modification or weakening.

### Fixed
- Upgraded engine version string to `SacrificeFish 1.0.1 (Stockfish dev)`.

## [1.0.0] - 2026-12-12 – Initial Release

- Initial SacrificeFish engine derived from official Stockfish (`702af64`, NNUE `nn-6abd563d6cfa.nnue`).
- Implemented `Sacrifice Search System` (`src/sacrifice.h`, `src/sacrifice.cpp`), 5 modes (`Normal`, `Tal`, `Aggressive`, `Chaos` default, `MaximumSacrifice`), all 14 UCI options, and `sacanalyze` diagnostic command.
- Fixed Stockfish `ucioption.cpp` crash when validating `combo` options containing multiple `var` tokens.
- Verified with 39/39 automated tests, `Rxd6+` regression analysis, `bench` (1,025,626 NPS single-threaded), and Chaos vs Normal match series (2/3/3, 30.19% sacrifice rate).
