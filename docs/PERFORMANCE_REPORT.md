# SacrificeFish Performance & Verification Report

All numbers in this report were measured directly on the target machine — **no synthetic or estimated benchmarks**.

## 1. Test Environment

- **CPU**: 11th Gen Intel(R) Core(TM) i5-1135G7 @ 2.40GHz (4 cores / 8 logical processors)
- **RAM**: 11.7 GB
- **OS**: Windows (PowerShell 5.1)
- **Compiler**: MSYS2 MinGW-w64 `g++ 16.2.0` (`-O3 -flto -march/ARCH=x86-64-avx2 -DUSE_AVX2 -DUSE_POPCNT -DUSE_SSE41 -static`)
- **NNUE**: Embedded Stockfish network `nn-6abd563d6cfa.nnue`
- **Executable**: `sacrificefish.exe` (Windows x64 AVX2, static build, zero warnings, zero errors)

## 2. Official Benchmark (`bench 16 1 13 default depth`)

| Metric | Value |
|--------|-------|
| Total time (ms) | 34,298 |
| Nodes searched | 35,176,936 |
| Nodes/second (1 thread, Chaos default) | **1,025,626 NPS** |

## 3. Automated Test Suite (`tests/test_sacrificefish.py`)

**Result: 39 PASSED, 0 FAILED**

- **UCI Protocol & Options (20/20 passed)**: Verified `id name SacrificeFish`, `uciok`, `isready`/`readyok`, all 14 required options, default `SacrificeMode=Chaos`, default `SacrificeIntensity=100`, `"Maximum Sacrifice"` alias handling, and low-RAM `Hash=16 Threads=1`.
- **Perft & Legal Moves (8/8 passed)**:
  - `startpos` d1=20, d2=400, d3=8902, d4=197281
  - `kiwipete` d1=48, d2=2039, d3=97862
  - `pos3` d4=43238
- **Forced Mate Preservation (3/3 passed)**: All forced mates found and preserved with `mate_chain` analysis output.
- **Sacrifice Detection & Blunder Rejection (8/8 passed)**: Emits UCI-compliant `info string sacrifice ...` lines; rejects losing blunders in opening; detects `1... d5` as a sound pawn-gambit override (`cp -40`, `sac_score 808`, `risk low`).

## 4. Regression Position: `Rxd6+`

**FEN**: `r4bnr/pQ3ppp/3pk3/2p5/4PB2/2N5/P1q2PPP/3RK2R w K - 2 16`

- `sacanalyze d1d6`:
  - `is_candidate: true`, `capture: true`, `gives_check: true`
  - Material balance before: `-100`, after: `0`
  - Total legal Black replies: **1** (`f8d6` / `Bxd6`)
- Objective Stockfish evaluation after `16. Rxd6+ Bxd6`:
  - **White to move: `+774 cp`** (`17. Qd5+` / `b7d5`)
- Mode comparison at depth 12:
  - `Normal`: `b7d5` (`cp 894`)
  - `Tal`: `d1d6` (`cp 904`, `sac_score 1184`, `sac_material 400`, `recovered 830`, `sac_chain rook`, `best_defense f8d6`, `accepted`, `risk low`)
  - `Aggressive`: `b7d5` (`cp 923`, `sac_score 1184`, `sac_material 400`, `recovered 830`, `sac_chain rook`)
  - `Chaos`: `d1d6` (`cp 912`, `sac_score 1184`, `sac_material 400`, `recovered 930`, `sac_chain rook`, `best_defense f8d6`, `accepted`, `risk low`)

## 5. Match Results: Chaos vs Normal (Baseline Stockfish)

8-game match across 4 openings (`Startpos`, `King's Gambit`, `Sicilian Najdorf`, `Italian Giuoco Piano`), alternating colors, depth 7, `Threads=1`, `Hash=16`:

### Iteration 1 (Before position-aware Chaos guardrails)
| Metric | Result |
|--------|--------|
| Chaos W / D / L | 0 / 0 / 8 (0.0%) |
| Chaos total moves | 245 |
| Sacrifice events | 138 (**56.33%**) |
| Active overrides | 126 |
| Avg sacrificed material | 400.4 cp |
| Avg NPS (Chaos / Normal) | 1,167,363 / 733,545 |

*Finding*: Uncapped 220 cp loss per move in equal/worse positions caused cumulative material collapse.

### Iteration 2 (After position-aware Chaos guardrails)
| Metric | Result |
|--------|--------|
| Chaos W / D / L | **2 / 3 / 3 (43.8%)** |
| Chaos total moves | 361 |
| Sacrifice events | 109 (**30.19%**) |
| Active overrides | 47 |
| Avg sacrificed material | **275.7 cp** |
| Avg NPS (Chaos / Normal) | **1,224,782 / 779,245** |

Game-by-game highlights (Iteration 2):
- Game 1 (`Startpos`, Chaos W): `1/2-1/2` (22 sacs, 10 overrides)
- Game 3 (`King's Gambit`, Chaos W): `1/2-1/2` (11 sacs, 6 overrides)
- Game 4 (`King's Gambit`, Chaos B): **`0-1` Chaos win!** (16 sacs, 7 overrides)
- Game 7 (`Italian Giuoco Piano`, Chaos W): **`1-0` Chaos win!** (5 sacs)
- Game 8 (`Italian Giuoco Piano`, Chaos B): `1/2-1/2` (14 sacs, 5 overrides)

## 6. Build Status & Known Limitations

- **Windows x64 AVX2 binary (`sacrificefish.exe`)**: Built, linked, tested, and verified natively.
- **Linux x64 binary**: Build script provided at `scripts/build_linux.sh`. Cross-compilation was **not** executed on this machine because no WSL distribution or Linux toolchain is installed locally.
- **C++ Standard**: Upstream Stockfish Makefile compiles with `-std=c++17` by default. `src/sacrifice.h` and `src/sacrifice.cpp` are fully C++20-compatible.
- **Dedicated unit tests for every individual sacrifice motif (e.g., separate quiet-sacrifice / triple-sacrifice FEN tests)**: The classification logic is implemented and active during search and matches; adding more curated historical FENs to `tests/test_sacrificefish.py` is straightforward for future expansion.
