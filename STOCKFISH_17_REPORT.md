# SacrificeFish 1.2.0 vs Stockfish 17 Report (`STOCKFISH_17_REPORT.md`)

- **Date**: 2026-12-13
- **Opponent**: `Stockfish 17` (Official unmodified binary)
- **Executable**: `opponents\sf17\stockfish\stockfish-windows-x86-64-avx2.exe` (79,811,584 bytes)
- **NNUE Network(s)**: `option name EvalFile type string default nn-1111cefa1111.nnue` + `option name EvalFileSmall type string default nn-37f18f62d772.nnue`
- **Common Match Conditions**: `15.0+0.3s`, `Threads=2`, `Hash=256 MB`, `MultiPV=1`, `Ponder=false`, `UCI_LimitStrength=false`, 1 game at a time, balanced swapped-color openings (tactical suite reported separately).
- **Important Statistical Disclaimer**: Sample sizes in this fast-tracked verification suite are small (2–6 games per stage). Exact numerators/denominators and 95% Wilson confidence intervals are shown; finite samples cannot prove asymptotic Elo or universal zero-blunder claims.

## 1. Balanced Opening Results

| Stage ID | Version | Games | W/D/L | Win Rate | Match Score (95% Wilson CI) | Played Sacs (/g) | Sound Safe | Sound Risky | Speculative | Unsound | Sound Accuracy | Brilliant Cands | Avg Depth | Avg NPS | Max NPS |
|----------|---------|------:|-------|---------:|----------------------------:|-----------------:|-----------:|------------:|------------:|--------:|---------------:|----------------:|----------:|--------:|--------:|
| `s1_rc1_sf17` | SacrificeFish 1.2.0-rc1 | 4 | 0/4/0 | 0/4 (0.0%) | 2.0/4 (50.0%, CI [15.0%, 85.0%]) | 10 (2.5/g) | 7 | 3 | 0 | 0 | 10/10 (100.0%) | 3 | 13.49 | 1,960,878 | 4,961,390 |
| `s1_v120_sf17` | SacrificeFish 1.2.0 | 2 | 0/1/1 | 0/2 (0.0%) | 0.5/2 (25.0%, CI [2.7%, 80.2%]) | 3 (1.5/g) | 1 | 0 | 0 | 2 | 1/3 (33.3%) | 0 | 11.93 | 1,795,380 | 2,479,242 |

## 3. Sacrifice Material & Type Breakdown

| Stage ID | Q Sacs | R Sacs | B/N/Exch Sacs | P Sacs | Multi-Sac Events | Games With Sac | Wins With Sac | Avg Material (cp) | Avg Game Moves | Total Nodes |
|----------|-------:|-------:|--------------:|-------:|-----------------:|---------------:|--------------:|------------------:|---------------:|------------:|
| `s1_rc1_sf17` | 0 | 1 | 5 | 4 | 2 | 4/4 (100.0%) | 0/4 | 240.0 | 66.8 | 219,994,410 |
| `s1_v120_sf17` | 0 | 0 | 2 | 1 | 2 | 2/2 (100.0%) | 0/2 | 310.0 | 60.5 | 101,420,880 |

## 4. Per-Move Sacrifice Verification Log (Independent SF19 Verification)

| Stage | Game | Move | Type | Mat (cp) | Before cp | Alt cp | After cp | Drop cp | SF19 Category | Brilliant Cand | Reason |
|-------|-----:|------|------|---------:|----------:|-------:|---------:|--------:|---------------|----------------|--------|
| `s1_rc1_sf17` | G1 | `19. Nf5` | `pawn` | 220 | 29 | 9 | 18 | 11 | `sound_safe` | No | `highest_verified_sacrifice` |
| `s1_rc1_sf17` | G2 | `12. b5` | `minor` | 320 | -20 | -20 | -40 | 20 | `sound_safe` | Yes | `brilliant_candidate_sacrifice` |
| `s1_rc1_sf17` | G2 | `41. Rxb3` | `exchange` | 170 | -24 | -24 | -1 | -23 | `sound_safe` | No | `highest_verified_sacrifice` |
| `s1_rc1_sf17` | G3 | `33. Re3` | `minor` | 330 | -1 | -1 | -1 | 0 | `sound_safe` | Yes | `brilliant_candidate_sacrifice` |
| `s1_rc1_sf17` | G3 | `35. h4` | `pawn` | 100 | 0 | 0 | 4 | -4 | `sound_safe` | No | `sacrifice_override` |
| `s1_rc1_sf17` | G3 | `41. f4` | `pawn` | 100 | 3 | 3 | 10 | -7 | `sound_safe` | No | `sacrifice_override` |
| `s1_rc1_sf17` | G4 | `10. Qh4` | `pawn` | 100 | 3 | -289 | 44 | -41 | `sound_safe` | No | `counterplay_sacrifice` |
| `s1_rc1_sf17` | G4 | `17. Ng5+` | `minor` | 330 | -63 | -65 | -65 | 2 | `sound_risky` | No | `counterplay_sacrifice` |
| `s1_rc1_sf17` | G4 | `37. Rh8` | `minor` | 330 | -93 | -100 | -56 | -37 | `sound_risky` | No | `defensive_sacrifice` |
| `s1_rc1_sf17` | G4 | `111. Rb4` | `rook` | 400 | -38 | -38 | -2 | -36 | `sound_risky` | Yes | `brilliant_candidate_sacrifice` |
| `s1_v120_sf17` | G1 | `19. f4` | `pawn` | 100 | 21 | 21 | 4 | 17 | `sound_safe` | No | `highest_verified_sacrifice` |
| `s1_v120_sf17` | G2 | `38. f6` | `minor` | 330 | -307 | -307 | -475 | 168 | `unsound` | No | `counterplay_sacrifice` |
| `s1_v120_sf17` | G2 | `43. Rh1+` | `minor` | 500 | -839 | -1021 | -880 | 41 | `unsound` | No | `counterplay_sacrifice` |

## 5. Clean PGN Files

- [`evolution/clean_pgns/s1_rc1_sf17.pgn`](evolution/clean_pgns/s1_rc1_sf17.pgn)
- [`evolution/clean_pgns/s1_v120_sf17.pgn`](evolution/clean_pgns/s1_v120_sf17.pgn)
