# SacrificeFish 1.2.0 vs Stockfish 18 Report (`STOCKFISH_18_REPORT.md`)

- **Date**: 2026-12-13
- **Opponent**: `Stockfish 18` (Official unmodified binary)
- **Executable**: `opponents\sf18\stockfish\stockfish-windows-x86-64-avx2.exe` (114,007,552 bytes)
- **NNUE Network(s)**: `option name EvalFile type string default nn-c288c895ea92.nnue` + `option name EvalFileSmall type string default nn-37f18f62d772.nnue`
- **Common Match Conditions**: `15.0+0.3s`, `Threads=2`, `Hash=256 MB`, `MultiPV=1`, `Ponder=false`, `UCI_LimitStrength=false`, 1 game at a time, balanced swapped-color openings (tactical suite reported separately).
- **Important Statistical Disclaimer**: Sample sizes in this fast-tracked verification suite are small (2–6 games per stage). Exact numerators/denominators and 95% Wilson confidence intervals are shown; finite samples cannot prove asymptotic Elo or universal zero-blunder claims.

## 1. Balanced Opening Results

| Stage ID | Version | Games | W/D/L | Win Rate | Match Score (95% Wilson CI) | Played Sacs (/g) | Sound Safe | Sound Risky | Speculative | Unsound | Sound Accuracy | Brilliant Cands | Avg Depth | Avg NPS | Max NPS |
|----------|---------|------:|-------|---------:|----------------------------:|-----------------:|-----------:|------------:|------------:|--------:|---------------:|----------------:|----------:|--------:|--------:|
| `s1_v120_sf18` | SacrificeFish 1.2.0 | 4 | 0/1/3 | 0/4 (0.0%) | 0.5/4 (12.5%, CI [1.3%, 60.4%]) | 14 (3.5/g) | 4 | 2 | 1 | 7 | 6/14 (42.9%) | 0 | 21.01 | 1,951,595 | 8,326,360 |

## 3. Sacrifice Material & Type Breakdown

| Stage ID | Q Sacs | R Sacs | B/N/Exch Sacs | P Sacs | Multi-Sac Events | Games With Sac | Wins With Sac | Avg Material (cp) | Avg Game Moves | Total Nodes |
|----------|-------:|-------:|--------------:|-------:|-----------------:|---------------:|--------------:|------------------:|---------------:|------------:|
| `s1_v120_sf18` | 1 | 3 | 5 | 5 | 4 | 4/4 (100.0%) | 0/4 | 294.3 | 57.8 | 184,453,537 |

## 4. Per-Move Sacrifice Verification Log (Independent SF19 Verification)

| Stage | Game | Move | Type | Mat (cp) | Before cp | Alt cp | After cp | Drop cp | SF19 Category | Brilliant Cand | Reason |
|-------|-----:|------|------|---------:|----------:|-------:|---------:|--------:|---------------|----------------|--------|
| `s1_v120_sf18` | G1 | `17. Bxh6` | `minor` | 230 | 45 | 18 | 52 | -7 | `sound_safe` | No | `highest_verified_sacrifice` |
| `s1_v120_sf18` | G1 | `20. exd5` | `rook` | 400 | -34 | -167 | -44 | 10 | `sound_risky` | No | `highest_verified_sacrifice` |
| `s1_v120_sf18` | G1 | `21. Qc3` | `rook` | 500 | -139 | -281 | -144 | 5 | `speculative` | No | `counterplay_sacrifice` |
| `s1_v120_sf18` | G1 | `31. Nh2` | `minor` | 320 | -507 | -507 | -713 | 206 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v120_sf18` | G1 | `36. Rxc7+` | `rook` | 400 | -725 | -725 | -750 | 25 | `sound_safe` | No | `counterplay_sacrifice` |
| `s1_v120_sf18` | G1 | `37. Rb7` | `queen` | 820 | -739 | -773 | -867 | 128 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v120_sf18` | G2 | `40. b4` | `pawn` | 100 | -188 | -188 | -216 | 28 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v120_sf18` | G2 | `42. c5` | `pawn` | 100 | -169 | -169 | -231 | 62 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v120_sf18` | G2 | `53. d4` | `pawn` | 100 | -499 | -499 | -644 | 145 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v120_sf18` | G2 | `58. Qe8` | `minor` | 400 | -805 | -805 | -1042 | 237 | `unsound` | No | `defensive_sacrifice` |
| `s1_v120_sf18` | G3 | `41. g4` | `pawn` | 100 | -7 | -7 | -23 | 16 | `sound_safe` | No | `sacrifice_override` |
| `s1_v120_sf18` | G4 | `7. b5` | `minor` | 320 | -76 | -107 | -58 | -18 | `sound_risky` | No | `brilliant_candidate_sacrifice` |
| `s1_v120_sf18` | G4 | `38. Bxc5` | `minor` | 230 | -197 | -336 | -201 | 4 | `sound_safe` | No | `counterplay_sacrifice` |
| `s1_v120_sf18` | G4 | `54. h4` | `pawn` | 100 | -422 | -422 | -505 | 83 | `unsound` | No | `counterplay_sacrifice` |

## 5. Clean PGN Files

- [`evolution/clean_pgns/s1_v120_sf18.pgn`](evolution/clean_pgns/s1_v120_sf18.pgn)
