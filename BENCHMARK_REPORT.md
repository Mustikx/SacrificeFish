# SacrificeFish 1.2.0 — Benchmark Report (`BENCHMARK_REPORT.md`)

Executed live on **Intel Core i5-1135G7 (4C/8T, 12 GB RAM, Windows x64, AVX2)** with **no synthetic numbers**. Binary: `SacrificeFish-1.2.0.exe` (GCC 16.2.0 MinGW-w64, `ARCH=x86-64-avx2`, `-flto`, PGO `profile-build`, `142,263,217` bytes).

## 1. Cooled Thread-Scaling Benchmark (`tests/bench_threads.py`, `SacrificeFish-1.2.0.exe`)

```text
=== SacrificeFish 1.0.1 Thread-Scaling Benchmark ===
Binary: .\SacrificeFish-1.2.0.exe

Mode               Thr  Time(ms)   TotalNodes     StdNodes    SacNodes SacD         NPS   Move
------------------------------------------------------------------------------------------------
Normal               1        15        9,055        9,055           0    0     646,785   e4d5
Normal               2        31       30,742       30,742           0    0     991,677   e4d5
Normal               4        21       65,070       65,070           0    0   3,098,571   e4d5
Normal               8        48      205,117      205,117           0    0   4,273,270   e4d5
MaximumSacrifice     1       333      269,473      191,097      78,376    4     809,228   e4d5
MaximumSacrifice     2       338      611,133      419,205     191,928   14   1,813,270   e4d5
MaximumSacrifice     4       454    1,303,754      894,115     409,639    7   2,871,704   e4d5
MaximumSacrifice     8       499    1,754,262    1,216,996     537,266    6   3,522,263   e4d5
```

## 2. Post-Compile Reference & Peak Throughput Notes

- **PGO Gain (`1.2.0-alpha1` non-PGO vs PGO, 8T `MaxSac`)**: `3,436,867 NPS -> 4,707,187 NPS` (+37.0% PGO speedup verified on this machine).
- **Final `1.2.0` (`Normal`, 8T cooled)**: `4,273,270 NPS`.
- **Final `1.2.0` (`MaxSac 4.0`, 8T cooled `499ms`)**: `3,522,263 NPS` (`1,754,262` total = `1,216,996` std + `537,266` sac nodes; mobile TDP throttling reduces sustained short burst after iterative root work compared to peak PGO burst of `4.71M`).
- **In-Match Peak NPS (`15+0.3s`, 2T)**: Up to `8,326,360 max NPS` (`s1_v120_sf18`) and `7,507,975 max NPS` (`s1_v120_sf19`, `2,252,073` avg NPS).

## 3. Held-Out Equal-Time Tactical Benchmark (200 Positions, `60ms/pos`, 2T, 128 MB Hash)

| Engine | Exact Matches | Sound Exact | Sound Sacs Found | Unsound Avoided | Control Clean | Brilliant Cands | Avg NPS |
|--------|--------------:|------------:|-----------------:|----------------:|--------------:|----------------:|--------:|
| SacrificeFish 1.2.0 (MaxSac 4.0) | 115/200 (57.5%) | 84/110 (76.4%) | 91/110 (82.7%) | 26/40 (65.0%) | 50/50 (100.0%) | 17 | 1,706,883 |
| SacrificeFish 1.1.0 (MaxSac 3.0) | 114/200 (57.0%) | 80/110 (72.7%) | 95/110 (86.4%) | 27/40 (67.5%) | 45/50 (90.0%) | 0 | 1,854,585 |
| SacrificeFish 1.0.1 (MaxSac 2.0) | 77/200 (38.5%) | 56/110 (50.9%) | 98/110 (89.1%) | 27/40 (67.5%) | 24/50 (48.0%) | 0 | 1,854,775 |
| Stockfish 19 (Unmodified) | 118/200 (59.0%) | 83/110 (75.5%) | 83/110 (75.5%) | 28/40 (70.0%) | 50/50 (100.0%) | 0 | 1,411,581 |
