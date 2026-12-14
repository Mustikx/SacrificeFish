# SacrificeFish 1.2.0 — Sacrifice Accuracy & External Brilliant Report (`SACRIFICE_ACCURACY_REPORT.md`)

## 1. Taxonomy & Independent Verification Standard

All played sacrifices (`played_sac == true`) are separated from search-examined candidates (`cands_ex`) and independently evaluated post-hoc using unmodified **Stockfish 19** (`nn-1a298aa575a0.nnue`, MultiPV=2 before move + post-move evaluation):
- **`sound_safe`**: Genuine sacrifice preserving objective evaluation (`eval_drop <= 35 cp`, `after_cp >= -50 cp`, or defensive move in already-lost position holding `eval_drop <= 25 cp`).
- **`sound_risky`**: High-complexity piece/multi-piece or sharp sacrifice accepting slight practical tension (`eval_drop <= 60 cp`, `after_cp >= -80 cp`).
- **`speculative`**: Unverified or double-edged imbalance (`eval_drop <= 130 cp`, `after_cp >= -150 cp`).
- **`unsound`**: Material loss exceeding `130 cp` or dropping into objectively lost territory without compensation.
- **`External Brilliant Candidate` (Chess.com Article `8572705` Approximation)**: Piece sacrifice (`>= 250 cp`), `eval_drop <= 30 cp` across unmodified Stockfish 16–19 consensus (>=3 of 4 engines), `after_cp >= -40 cp` (not bad after move), and `#2 non-sac alternative < +420 cp` (not trivially winning anyway). **Disclaimer**: *Never claimed as officially Chess.com-certified without live upload to Chess.com Game Review.*

## 2. Accuracy Across All Live Stages

| Stage ID | Engine | Opponent | Played Sacs | Sound Safe | Sound Risky | Speculative | Unsound | Sound Accuracy | Brilliant Cands |
|----------|--------|----------|------------:|-----------:|------------:|------------:|--------:|---------------:|----------------:|
| `s1_rc1_sf16` | SacrificeFish 1.2.0-rc1 | Stockfish 16 | 14 | 4 | 2 | 4 | 4 | 6/14 (42.9%) | 1 |
| `s1_rc1_sf17` | SacrificeFish 1.2.0-rc1 | Stockfish 17 | 10 | 7 | 3 | 0 | 0 | 10/10 (100.0%) | 3 |
| `s1_v110_sf19` | SacrificeFish 1.1.0 | Stockfish 19 | 26 | 4 | 3 | 7 | 12 | 7/26 (26.9%) | 1 |
| `s1_v120_sf16` | SacrificeFish 1.2.0 | Stockfish 16 | 7 | 6 | 1 | 0 | 0 | 7/7 (100.0%) | 3 |
| `s1_v120_sf17` | SacrificeFish 1.2.0 | Stockfish 17 | 3 | 1 | 0 | 0 | 2 | 1/3 (33.3%) | 0 |
| `s1_v120_sf18` | SacrificeFish 1.2.0 | Stockfish 18 | 14 | 4 | 2 | 1 | 7 | 6/14 (42.9%) | 0 |
| `s1_v120_sf19` | SacrificeFish 1.2.0 | Stockfish 19 | 10 | 8 | 0 | 2 | 0 | 8/10 (80.0%) | 2 |
| `tactical_v120_sf16` | SacrificeFish 1.2.0 | Stockfish 16 | 3 | 2 | 1 | 0 | 0 | 3/3 (100.0%) | 0 |

## 3. Multi-Stockfish (SF16 + SF17 + SF18 + SF19) Consensus Verification (`evolution/brilliant_verified_120.json`)

- **Match Piece Sacrifices Verified (`sac_material >= 250 cp`)**: `33` total (`15/33` consensus-sound across >=3 of SF16–SF19; **`7/33` consensus External Brilliant Candidates**).
- **Held-Out Historical Master Sacrifices Verified**: `40` total (`34/40` consensus-sound; **`22/40` consensus External Brilliant Candidates**).
- **Combined Verified Pool**: `73` positions (`49` consensus-sound, **`29` consensus Brilliant candidates**).

### Consensus Brilliant Candidates Played Live in Verification Matches

| Stage | Game / Move | SAN | Mat (cp) | SF16 Drop | SF17 Drop | SF18 Drop | SF19 Drop | After cp (SF19) |
|-------|-------------|-----|---------:|----------:|----------:|----------:|----------:|----------------:|
| `s1_rc1_sf16` | G5 m26 | `Nd5` | 320 | 33 | 11 | 0 | 0 | 0 |
| `s1_rc1_sf17` | G3 m33 | `Re3` | 330 | -1 | 3 | 2 | 31 | 2 |
| `s1_rc1_sf17` | G4 m111 | `Rb4` | 400 | 5 | -55 | -6 | 3 | -27 |
| `s1_v120_sf16` | G1 m21 | `cxb7` | 320 | 37 | -2 | 2 | -36 | 8 |
| `s1_v120_sf16` | G2 m44 | `Qf3` | 500 | -57 | -5 | -48 | -47 | 0 |
| `s1_v120_sf18` | G1 m20 | `exd5` | 400 | -14 | 27 | 27 | 4 | -29 |
| `s1_v120_sf19` | G1 m44 | `Rxa6` | 300 | 3 | 13 | -1 | 1 | -1 |
