# SacrificeFish – Sacrifice-Oriented Chess Engine

**SacrificeFish** is an open-source, **GPL-3.0**, high-performance UCI chess engine built on the official [Stockfish](https://github.com/official-stockfish/Stockfish) codebase.

Unlike traditional chess engines that optimize purely for objective evaluation, SacrificeFish searches for the **largest, most creative, and longest genuine piece sacrifice combinations** that preserve winning chances (or, in `Maximum Sacrifice` mode, prioritize sacrifice above the game result).

## 2.0.0-beta2

Download: [Windows x86-64 AVX2](https://github.com/Mustikx/SacrificeFish/releases/tag/v2.0.0-beta2).

The main search runs unmodified; planned sacrifice candidates are then verified one by one with a deeper
focused search. Modes: `Normal`, `Balanced`, `MaximumSacrifice`, `Spectacular`, `Experimental` (off by default),
`Analysis` (reports candidates without changing the move). New options: `SacrificeStrategy`, `VerifyCandidates`,
`VerifyDepthBonus`, `MainSearchPercent`, `VerifyNodePercent`, `SoundLossTolerance`, `RiskyLossTolerance`,
`WdlTolerance`, `SacrificeReport`, `MaxSacLossLimit` (0-600, default 400).
`MaximumSacrifice` screens every offer and also plays unsound ones up to that cost: more sacrifices, less
strength. Set it to 45 for the strict behaviour.

Build (MSYS2 MinGW-w64, in `src`): `make -j2 build ARCH=x86-64-avx2 COMP=mingw`. The network
`nn-6abd563d6cfa.nnue` is fetched by `make net` from the official Stockfish server.
GUI: `python gui/server.py` (local only), analysis page at `/analysis`.
Results: [BETA_REPORT_2.0.0-beta2.md](BETA_REPORT_2.0.0-beta2.md).
Binary distribution under GPLv3 requires shipping the corresponding source and `Copying.txt`.

## Key Features

- **Sacrifice Search System**: Detects queen, rook, exchange, bishop/knight, and pawn sacrifices; double/triple/consecutive sacrifices; quiet sacrifice offers; long-term positional sacrifices; declined sacrifice alternatives; and mate-ending sacrifice chains.
- **Extra Search Budget & Anti-Pruning**: Potential sacrifice candidates within `SacrificeDepth` bypass aggressive shallow pruning and receive lower LMR reductions proportional to `SacrificeSearchBudget`.
- **Anti-Double-Counting Evaluator**: Tracks peak net material deficit relative to root material so the same piece is never counted twice. Excludes normal trades and rejects losing blunders unless explicitly allowed.
- **Five Modes** (Default: `Chaos`):
  - `Normal`: Standard strong Stockfish play (zero sacrifice bias).
  - `Tal`: Objectively sound creative sacrifices (up to 45 cp loss).
  - `Aggressive`: Large sacrifices for small evaluation losses (120 cp).
  - `Chaos` *(default)*: Maximum genuine sacrifices in winnable positions (220 cp, up to 300 cp when clearly winning) while safeguarding winning chances.
  - `Maximum Sacrifice`: Prioritizes maximum genuine sacrifice over game outcome.
- **Full Stockfish Performance**: Embedded NNUE evaluation, AVX2 SIMD optimization, SMP multithreading, transposition tables, alpha-beta search, iterative deepening, quiescence search, time management, and configurable `Hash` for low-RAM systems.

## UCI Options

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `SacrificeMode` | combo | `Chaos` | `Normal`, `Tal`, `Aggressive`, `Chaos`, `MaximumSacrifice` (also accepts `Maximum Sacrifice`) |
| `SacrificeIntensity` | spin (0–100) | `100` | Sacrifice preference intensity |
| `SacrificeDepth` | spin (1–120) | `40` | Max half-moves for sacrifice chain analysis |
| `SacrificeSearchBudget` | spin (0–100) | `40` | Extra search budget (%) for sacrifice candidates |
| `QueenSacrificeWeight` | spin (0–500) | `120` | Queen sacrifice weight |
| `RookSacrificeWeight` | spin (0–500) | `115` | Rook / exchange sacrifice weight |
| `MinorPieceSacrificeWeight` | spin (0–500) | `105` | Bishop / knight sacrifice weight |
| `PawnSacrificeWeight` | spin (0–500) | `100` | Pawn sacrifice weight |
| `KingAttackWeight` | spin (0–500) | `115` | King attack pressure weight |
| `SetupScoreWeight` | spin (0–500) | `140` | Proactive attack setup weight (MaxSac 4.0) |
| `RiskySacrificeWeight` | spin (0–500) | `115` | Sound-but-risky preference weight |
| `MultiSacrificeBonus` | spin (0–500) | `135` | Multi-piece sacrifice chain multiplier |
| `BrilliantCandidateWeight` | spin (0–500) | `200` | External Brilliant-candidate priority weight |
| `MaximumEvaluationLoss` | spin (0–2000) | `200` | Max allowed objective eval loss (cp) |
| `AllowLosingSacrifices` | check | `false` | Explicitly allow losing sacrifices |
| `Threads`, `Hash`, `MultiPV` | spin | Stockfish defaults | Standard Stockfish options |

## Build Instructions

### Windows x64 (MSYS2 MinGW-w64)
```powershell
.\scripts\build_windows.ps1 -Arch x86-64-avx2
```

### Linux x64
```bash
chmod +x scripts/build_linux.sh
./scripts/build_linux.sh x86-64-avx2
```

## Running Tests & Matches

```bash
# 311-check automated test suite (v1.0 unchanged + MaxSac 4.0 + regressions + evo_test)
python tests/test_sacrificefish_120.py ./SacrificeFish-1.2.0.exe

# 200-position held-out benchmark (1.2.0 vs 1.1.0 vs 1.0.1 vs Stockfish 19)
python scripts/eval_evo_test.py

# Clean PGN tournament runner vs unmodified Stockfish 16-19
python tests/run_evolution_tournament.py --stage-id s1_v120_sf19 --engine-exe ./SacrificeFish-1.2.0.exe --opponent sf19 --games 4 --threads 2 --hash-mb 256
```

## Documentation

- Turkish README: [README_TR.md](README_TR.md)
- Changelog: [CHANGELOG.md](CHANGELOG.md)
- Evolution Log: [EVOLUTION_LOG.md](EVOLUTION_LOG.md)
- Final Comparison (1.0.1 vs 1.1.0 vs 1.2.0): [FINAL_COMPARISON.md](FINAL_COMPARISON.md)
- Top 50 Multi-Stockfish Verified Sacrifices: [TOP_50_SACRIFICES.md](TOP_50_SACRIFICES.md)
- Stockfish Opponents: [SF16](STOCKFISH_16_REPORT.md) | [SF17](STOCKFISH_17_REPORT.md) | [SF18](STOCKFISH_18_REPORT.md) | [SF19](STOCKFISH_19_REPORT.md)
- Maximum Sacrifice 4.0 Design: [ALGORITHM_REPORT.md](ALGORITHM_REPORT.md)
- Risk & WDL Analysis: [RISK_ANALYSIS_REPORT.md](RISK_ANALYSIS_REPORT.md)
- Sacrifice Accuracy & Brilliant Verification: [SACRIFICE_ACCURACY_REPORT.md](SACRIFICE_ACCURACY_REPORT.md)
- Benchmark Report: [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md)
- Test & Audit Report: [TEST_REPORT.md](TEST_REPORT.md)
- Technical Architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

## License

SacrificeFish is derived from Stockfish and licensed under the **GNU General Public License v3.0 (GPL-3.0)**. See [Copying.txt](Copying.txt) for full license terms and [AUTHORS](AUTHORS) for upstream Stockfish contributors.
