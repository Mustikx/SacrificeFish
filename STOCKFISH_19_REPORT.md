# SacrificeFish 1.2.0 vs Stockfish 19 Report (`STOCKFISH_19_REPORT.md`)

- **Date**: 2026-12-13
- **Opponent**: `Stockfish 19` (Official unmodified binary)
- **Executable**: `opponents\sf19\stockfish\stockfish-windows-x86-64-universal.exe` (103,046,300 bytes)
- **NNUE Network(s)**: `option name EvalFile type string default nn-1a298aa575a0.nnue`
- **Common Match Conditions**: `15.0+0.3s`, `Threads=2`, `Hash=256 MB`, `MultiPV=1`, `Ponder=false`, `UCI_LimitStrength=false`, 1 game at a time, balanced swapped-color openings (tactical suite reported separately).
- **Important Statistical Disclaimer**: Sample sizes in this fast-tracked verification suite are small (2–6 games per stage). Exact numerators/denominators and 95% Wilson confidence intervals are shown; finite samples cannot prove asymptotic Elo or universal zero-blunder claims.

## 1. Balanced Opening Results

| Stage ID | Version | Games | W/D/L | Win Rate | Match Score (95% Wilson CI) | Played Sacs (/g) | Sound Safe | Sound Risky | Speculative | Unsound | Sound Accuracy | Brilliant Cands | Avg Depth | Avg NPS | Max NPS |
|----------|---------|------:|-------|---------:|----------------------------:|-----------------:|-----------:|------------:|------------:|--------:|---------------:|----------------:|----------:|--------:|--------:|
| `s1_v110_sf19` | SacrificeFish 1.1.0 | 4 | 0/0/4 | 0/4 (0.0%) | 0.0/4 (0.0%, CI [0.0%, 49.0%]) | 26 (6.5/g) | 4 | 3 | 7 | 12 | 7/26 (26.9%) | 1 | 23.94 | 2,153,278 | 6,730,500 |
| `s1_v120_sf19` | SacrificeFish 1.2.0 | 4 | 0/3/1 | 0/4 (0.0%) | 1.5/4 (37.5%, CI [9.2%, 78.1%]) | 10 (2.5/g) | 8 | 0 | 2 | 0 | 8/10 (80.0%) | 2 | 14.12 | 2,252,073 | 7,507,975 |

## 3. Sacrifice Material & Type Breakdown

| Stage ID | Q Sacs | R Sacs | B/N/Exch Sacs | P Sacs | Multi-Sac Events | Games With Sac | Wins With Sac | Avg Material (cp) | Avg Game Moves | Total Nodes |
|----------|-------:|-------:|--------------:|-------:|-----------------:|---------------:|--------------:|------------------:|---------------:|------------:|
| `s1_v110_sf19` | 0 | 1 | 7 | 18 | 8 | 4/4 (100.0%) | 0/4 | 168.8 | 66.5 | 206,795,543 |
| `s1_v120_sf19` | 0 | 0 | 6 | 4 | 2 | 3/4 (75.0%) | 0/4 | 208.0 | 58.8 | 227,931,274 |

## 4. Per-Move Sacrifice Verification Log (Independent SF19 Verification)

| Stage | Game | Move | Type | Mat (cp) | Before cp | Alt cp | After cp | Drop cp | SF19 Category | Brilliant Cand | Reason |
|-------|-----:|------|------|---------:|----------:|-------:|---------:|--------:|---------------|----------------|--------|
| `s1_v110_sf19` | G1 | `4. d4` | `pawn` | 100 | 25 | 25 | -3 | 28 | `sound_safe` | No | `sacrifice_override` |
| `s1_v110_sf19` | G1 | `30. h5` | `pawn` | 100 | -46 | -46 | -71 | 25 | `sound_risky` | No | `sacrifice_override` |
| `s1_v110_sf19` | G1 | `31. h6` | `pawn` | 100 | -34 | -55 | -42 | 8 | `sound_safe` | No | `sacrifice_override` |
| `s1_v110_sf19` | G1 | `38. b4` | `pawn` | 100 | -81 | -81 | -139 | 58 | `speculative` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G1 | `41. Nd2` | `pawn` | 100 | -140 | -145 | -157 | 17 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G1 | `61. e5` | `pawn` | 100 | -405 | -405 | -401 | -4 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G2 | `5. d5` | `pawn` | 100 | -12 | -12 | -143 | 131 | `unsound` | No | `sacrifice_override` |
| `s1_v110_sf19` | G2 | `13. e3` | `pawn` | 100 | -88 | -88 | -110 | 22 | `speculative` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G2 | `24. Qd8` | `exchange` | 170 | -86 | -108 | -61 | -25 | `sound_risky` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G2 | `25. Nxf2` | `minor` | 390 | -191 | -513 | -129 | -62 | `speculative` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G2 | `26. Nxh3+` | `minor` | 230 | -134 | -198 | -127 | -7 | `speculative` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G2 | `36. g5` | `pawn` | 100 | -177 | -196 | -109 | -68 | `speculative` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G2 | `38. g4` | `pawn` | 100 | -187 | -187 | -339 | 152 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G2 | `46. h2` | `pawn` | 100 | -714 | -796 | -771 | 57 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G3 | `5. d4` | `pawn` | 100 | 24 | 24 | 8 | 16 | `sound_safe` | No | `sacrifice_override` |
| `s1_v110_sf19` | G3 | `9. Nd2` | `minor` | 320 | -8 | -8 | -21 | 13 | `sound_safe` | Yes | `sacrifice_override` |
| `s1_v110_sf19` | G3 | `17. b4` | `minor` | 420 | -21 | -21 | -84 | 63 | `speculative` | No | `sacrifice_override` |
| `s1_v110_sf19` | G3 | `25. Rd7` | `pawn` | 100 | -92 | -92 | -138 | 46 | `speculative` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G3 | `41. Rf7` | `pawn` | 100 | -302 | -302 | -342 | 40 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G3 | `47. Bxf3` | `minor` | 230 | -487 | -674 | -478 | -9 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G4 | `19. Rac8` | `pawn` | 100 | -36 | -36 | -63 | 27 | `sound_risky` | No | `sacrifice_override` |
| `s1_v110_sf19` | G4 | `34. Nc7` | `rook` | 500 | -136 | -137 | -171 | 35 | `unsound` | No | `defensive_sacrifice` |
| `s1_v110_sf19` | G4 | `37. Qc8` | `minor` | 330 | -183 | -183 | -180 | -3 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G4 | `39. Nf6` | `pawn` | 100 | -203 | -203 | -224 | 21 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G4 | `60. f5` | `pawn` | 100 | -478 | -478 | -622 | 144 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v110_sf19` | G4 | `69. f4` | `pawn` | 100 | -815 | -815 | -947 | 132 | `unsound` | No | `rejected_losing_sacrifice` |
| `s1_v120_sf19` | G1 | `16. c4` | `pawn` | 100 | 15 | 13 | 12 | 3 | `sound_safe` | No | `sacrifice_override` |
| `s1_v120_sf19` | G1 | `26. b4` | `pawn` | 200 | 17 | 10 | 16 | 1 | `sound_safe` | No | `sacrifice_override` |
| `s1_v120_sf19` | G1 | `27. a5` | `pawn` | 100 | -5 | -37 | -13 | 8 | `sound_safe` | No | `highest_verified_sacrifice` |
| `s1_v120_sf19` | G1 | `33. Rcxd3` | `exchange` | 170 | 48 | 48 | -18 | 66 | `speculative` | No | `sacrifice_override` |
| `s1_v120_sf19` | G1 | `36. Rd2` | `minor` | 320 | 3 | 3 | -11 | 14 | `sound_safe` | Yes | `brilliant_candidate_sacrifice` |
| `s1_v120_sf19` | G1 | `44. Rxa6` | `exchange` | 300 | -4 | -4 | -2 | -2 | `sound_safe` | Yes | `brilliant_candidate_sacrifice` |
| `s1_v120_sf19` | G3 | `7. Qe2` | `minor` | 330 | 59 | 59 | -23 | 82 | `speculative` | No | `sacrifice_override` |
| `s1_v120_sf19` | G3 | `39. c4` | `pawn` | 100 | -24 | -25 | -26 | 2 | `sound_safe` | No | `highest_verified_sacrifice` |
| `s1_v120_sf19` | G4 | `37. Rxc6` | `minor` | 230 | -12 | -567 | -12 | 0 | `sound_safe` | No | `highest_verified_sacrifice` |
| `s1_v120_sf19` | G4 | `38. Bxa5` | `minor` | 230 | -12 | -633 | -10 | -2 | `sound_safe` | No | `highest_verified_sacrifice` |

## 5. Clean PGN Files

- [`evolution/clean_pgns/s1_v110_sf19.pgn`](evolution/clean_pgns/s1_v110_sf19.pgn)
- [`evolution/clean_pgns/s1_v120_sf19.pgn`](evolution/clean_pgns/s1_v120_sf19.pgn)
