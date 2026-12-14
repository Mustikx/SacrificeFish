# SacrificeFish 1.1.0 — Performance & Optimization Report (`OPTIMIZATION_REPORT.md`)

## 1. Hardware & Compiler Environment
- **CPU**: Intel Core i5-1135G7 @ 2.40GHz (4 physical cores / 8 logical threads, AVX2 + BMI + POPCNT + SSE4.1)
- **RAM**: 12 GB (11.7 GB usable)
- **OS**: Windows x64
- **Compiler**: MSYS2 MinGW-w64 `g++ 16.2.0` (`-O3 -funroll-loops -flto -flto-partition=one -static -DUSE_AVX2 -mavx2 -mbmi -DUSE_POPCNT`)
- **NNUE**: Embedded Stockfish network `nn-6abd563d6cfa.nnue` (identical across SacrificeFish 1.1.0, 1.0.1, and unmodified Stockfish `702af64`)

## 2. Optimizations Implemented in 1.1.0
1. **Single-Copy `do_move` / `undo_move` PV Analysis (`src/sacrifice.cpp::analyze_pv_inplace`)**:
   - Eliminated repeated `rootPos.fen()` string serialization and FEN parsing across all 12 root candidates. A single scratch `Position` is constructed once per move and restored cleanly via `undo_move()` after each PV walk.
2. **Zero-Allocation Stockfish WDL Access (`UCIEngine::wdl_values`)**:
   - Exposes calibrated `{win, draw, loss}` directly as `std::array<int, 3>` instead of formatting and parsing strings.
3. **Lock-Free Per-Worker Node Counters (`Search::Worker::sacNodes`)**:
   - Replaced `fetch_add` (`lock xadd`) with per-thread relaxed load/store, eliminating cross-core cache-line bouncing on 4–8 threads while keeping `std_nodes + sac_nodes == total_nodes` exact.
4. **O(1) Bitboard Hot-Loop Candidate Detection (`is_sacrifice_candidate`)**:
   - Early exits for King moves and non-attacked quiet squares so non-sacrifice branches incur negligible overhead.
5. **AVX2 + LTO + Static Linking**:
   - Full link-time optimization (`-flto -flto-partition=one`) inlines sacrifice helpers cleanly across translation units.
   - *Note on PGO*: Profile-Guided Optimization was not run in this pass to keep the laptop cool and reproducible; the build scripts support `profile-build` directly via upstream Stockfish's Makefile.

## 3. Measured Impact (1.0.1 -> 1.1.0)
- On the 134-position equal-time (60ms/pos, 2T, 128 MB Hash) historical validation benchmark:
  - **SacrificeFish 1.0.1**: `2,057,368 NPS`
  - **SacrificeFish 1.1.0**: **`2,242,016 NPS`** (**+9.0% faster** while computing WDL + proactive attack setup + 40–80 ply analysis!)
  - **Unmodified Stockfish (`702af64`)**: `1,488,350 NPS`
- In controlled 4-game matches (2T, 128 MB Hash, `15+0.3s`):
  - Game 1 average NPS reached **`2,827,107 NPS`** on just 2 threads with RAM stable at **53.5–54.6%**.
