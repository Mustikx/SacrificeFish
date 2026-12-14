# SacrificeFish 1.2.0 vs Stockfish 16 Report (`STOCKFISH_16_REPORT.md`)

- **Date**: 2026-12-13
- **Opponent**: `Stockfish 16` (Official unmodified binary)
- **Executable**: `opponents\sf16\stockfish\stockfish-windows-x86-64-avx2.exe` (41,409,024 bytes)
- **NNUE Network(s)**: `option name EvalFile type string default nn-5af11540bbfe.nnue`
- **Common Match Conditions**: `15.0+0.3s`, `Threads=2`, `Hash=256 MB`, `MultiPV=1`, `Ponder=false`, `UCI_LimitStrength=false`, 1 game at a time, balanced swapped-color openings (tactical suite reported separately).
- **Important Statistical Disclaimer**: Sample sizes in this fast-tracked verification suite are small (2–6 games per stage). Exact numerators/denominators and 95% Wilson confidence intervals are shown; finite samples cannot prove asymptotic Elo or universal zero-blunder claims.

## 1. Balanced Opening Results

| Stage ID | Version | Games | W/D/L | Win Rate | Match Score (95% Wilson CI) | Played Sacs (/g) | Sound Safe | Sound Risky | Speculative | Unsound | Sound Accuracy | Brilliant Cands | Avg Depth | Avg NPS | Max NPS |
|----------|---------|------:|-------|---------:|----------------------------:|-----------------:|-----------:|------------:|------------:|--------:|---------------:|----------------:|----------:|--------:|--------:|
| `s1_rc1_sf16` | SacrificeFish 1.2.0-rc1 | 6 | 0/2/4 | 0/6 (0.0%) | 1.0/6 (16.7%, CI [3.0%, 56.4%]) | 14 (2.33/g) | 4 | 2 | 4 | 4 | 6/14 (42.9%) | 1 | 18.02 | 1,827,555 | 8,176,000 |
| `s1_v120_sf16` | SacrificeFish 1.2.0 | 2 | 0/2/0 | 0/2 (0.0%) | 1.0/2 (50.0%, CI [9.5%, 90.5%]) | 7 (3.5/g) | 6 | 1 | 0 | 0 | 7/7 (100.0%) | 3 | 11.76 | 1,454,401 | 3,196,784 |
| `tactical_v120_sf16` | SacrificeFish 1.2.0 | 2 | 0/1/1 | 0/2 (0.0%) | 0.5/2 (25.0%, CI [2.7%, 80.2%]) | 3 (1.5/g) | 2 | 1 | 0 | 0 | 3/3 (100.0%) | 0 | 19.48 | 1,634,703 | 6,449,200 |

## 3. Sacrifice Material & Type Breakdown

| Stage ID | Q Sacs | R Sacs | B/N/Exch Sacs | P Sacs | Multi-Sac Events | Games With Sac | Wins With Sac | Avg Material (cp) | Avg Game Moves | Total Nodes |
|----------|-------:|-------:|--------------:|-------:|-----------------:|---------------:|--------------:|------------------:|---------------:|------------:|
| `s1_rc1_sf16` | 1 | 2 | 6 | 5 | 2 | 5/6 (83.3%) | 0/6 | 300.0 | 58.5 | 261,799,937 |
| `s1_v120_sf16` | 0 | 1 | 4 | 2 | 1 | 2/2 (100.0%) | 0/2 | 240.0 | 54.5 | 74,303,681 |
| `tactical_v120_sf16` | 0 | 0 | 0 | 3 | 0 | 2/2 (100.0%) | 0/2 | 103.3 | 53.5 | 78,690,116 |

## 4. Per-Move Sacrifice Verification Log (Independent SF19 Verification)

| Stage | Game | Move | Type | Mat (cp) | Before cp | Alt cp | After cp | Drop cp | SF19 Category | Brilliant Cand | Reason |
|-------|-----:|------|------|---------:|----------:|-------:|---------:|--------:|---------------|----------------|--------|
| `s1_rc1_sf16` | G1 | `4. b4` | `pawn` | 100 | 18 | 18 | -45 | 63 | `speculative` | No | `sacrifice_override` |
| `s1_rc1_sf16` | G1 | `14. Bc5` | `minor` | 330 | -52 | -65 | -47 | -5 | `sound_safe` | No | `counterplay_sacrifice` |
| `s1_rc1_sf16` | G1 | `43. g5` | `pawn` | 100 | -109 | -150 | -91 | -18 | `speculative` | No | `counterplay_sacrifice` |
| `s1_rc1_sf16` | G3 | `7. Re1` | `queen` | 900 | 39 | 39 | -25 | 64 | `speculative` | No | `sacrifice_override` |
| `s1_rc1_sf16` | G3 | `8. Qe2` | `minor` | 330 | -60 | -68 | -58 | -2 | `sound_risky` | No | `brilliant_candidate_sacrifice` |
| `s1_rc1_sf16` | G3 | `12. c3` | `minor` | 320 | -9 | -9 | -62 | 53 | `sound_risky` | No | `brilliant_candidate_sacrifice` |
| `s1_rc1_sf16` | G3 | `30. Rf1` | `minor` | 320 | -118 | -230 | -91 | -27 | `speculative` | No | `counterplay_sacrifice` |
| `s1_rc1_sf16` | G3 | `70. a7` | `pawn` | 100 | -814 | -832 | -836 | 22 | `unsound` | No | `rejected_losing_sacrifice` |
| `s1_rc1_sf16` | G4 | `31. Qh3` | `rook` | 500 | -277 | -277 | -284 | 7 | `unsound` | No | `counterplay_sacrifice` |
| `s1_rc1_sf16` | G4 | `32. Qh4` | `rook` | 500 | -270 | -270 | -423 | 153 | `unsound` | No | `counterplay_sacrifice` |
| `s1_rc1_sf16` | G5 | `20. Rxf6+` | `exchange` | 180 | 20 | 20 | 0 | 20 | `sound_safe` | No | `sacrifice_override` |
| `s1_rc1_sf16` | G5 | `24. a3` | `pawn` | 100 | 0 | 0 | 0 | 0 | `sound_safe` | No | `sacrifice_override` |
| `s1_rc1_sf16` | G5 | `26. Nd5` | `minor` | 320 | 4 | 4 | 0 | 4 | `sound_safe` | Yes | `brilliant_candidate_sacrifice` |
| `s1_rc1_sf16` | G6 | `47. f4` | `pawn` | 100 | -401 | -401 | -467 | 66 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v120_sf16` | G1 | `15. axb5` | `exchange` | 170 | 67 | -33 | 124 | -57 | `sound_safe` | No | `highest_verified_sacrifice` |
| `s1_v120_sf16` | G1 | `16. Rxf2` | `exchange` | 170 | 128 | -58 | 127 | 1 | `sound_safe` | No | `highest_verified_sacrifice` |
| `s1_v120_sf16` | G1 | `21. cxb7` | `minor` | 320 | -1 | -70 | -4 | 3 | `sound_safe` | Yes | `brilliant_candidate_sacrifice` |
| `s1_v120_sf16` | G1 | `22. Qb3` | `minor` | 320 | -9 | -9 | -31 | 22 | `sound_safe` | Yes | `brilliant_candidate_sacrifice` |
| `s1_v120_sf16` | G1 | `37. h4` | `pawn` | 100 | -27 | -40 | -45 | 18 | `sound_safe` | No | `highest_verified_sacrifice` |
| `s1_v120_sf16` | G2 | `22. g4` | `pawn` | 100 | 11 | 11 | -13 | 24 | `sound_safe` | No | `highest_verified_sacrifice` |
| `s1_v120_sf16` | G2 | `44. Qf3` | `rook` | 500 | -49 | -159 | -17 | -32 | `sound_risky` | Yes | `brilliant_candidate_sacrifice` |
| `tactical_v120_sf16` | G1 | `29. Be4+` | `pawn` | 110 | -59 | -91 | -70 | 11 | `sound_risky` | No | `counterplay_sacrifice` |
| `tactical_v120_sf16` | G2 | `9. d5` | `pawn` | 100 | 38 | 38 | 40 | -2 | `sound_safe` | No | `highest_verified_sacrifice` |
| `tactical_v120_sf16` | G2 | `32. c5` | `pawn` | 100 | 28 | 28 | 0 | 28 | `sound_safe` | No | `sacrifice_override` |

## 5. Clean PGN Files

- [`evolution/clean_pgns/s1_rc1_sf16.pgn`](evolution/clean_pgns/s1_rc1_sf16.pgn)
- [`evolution/clean_pgns/s1_v120_sf16.pgn`](evolution/clean_pgns/s1_v120_sf16.pgn)
- [`evolution/clean_pgns/tactical_v120_sf16.pgn`](evolution/clean_pgns/tactical_v120_sf16.pgn)
