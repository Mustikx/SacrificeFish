# SacrificeFish 1.0.1 – Maximum Sacrifice 2.0 Report

## 1. Summary of Changes (1.0 -> 1.0.1)

SacrificeFish 1.0 has been backed up to `backups/v1.0/` and upgraded to **SacrificeFish 1.0.1 (`SacrificeFish-1.0.1.exe`)**, focusing exclusively on elevating **Maximum Sacrifice** mode while keeping `Normal`, `Tal`, `Aggressive`, and `Chaos` unchanged.

### Key Architectural Upgrades
1. **Independent Root Sacrifice Candidate Search**: `enumerate_root_sacrifice_candidates()` scores every legal root move for queen/rook/minor/pawn sacrifice potential, checks, king proximity, and quiet en-prise offers, promoting top candidates directly into the iterative deepening search window (12 candidates in MaxSac 2.0).
2. **40 Half-Move Horizon**: Expanded `effective_horizon()` to `40` plies in Maximum Sacrifice mode, reporting the actual analyzed ply depth via `sac_depth`.
3. **Selective Depth Extension & Anti-Pruning**: Protects sacrifice candidates against shallow futility/SEE pruning, lowers LMR reductions aggressively (extra boost for queen/checking sacrifices), and grants a bounded `+1` ply selective extension near the root.
4. **King Escape Squares & Attack Potential**: `evaluate_king_attack()` measures empty unattacked escape squares around the enemy king (`escape_sq`), pawn shield damage, and open/semi-open files.
5. **Multi-Sacrifice & Queen Sacrifice Priority**: Introduces `SAC_MEGA` (4+ distinct sacrifices), heavily rewards queen sacrifices and multi-sacrifice forced mate chains (`mate_chain`), and preserves forced mates over non-mates within a `+12` full-move tolerance.
6. **Position-Class Aware Guardrails & Aimless Blunder Rejection**:
   - Winning (`>= +200 cp`): preserves the win unless `AllowLosingSacrifices` is explicitly enabled.
   - Equal (`-50..+200 cp`): allows creative/risky sacrifices with compensation.
   - Losing (`< -50 cp`): seeks complex counterplay sacrifices (`SAC_COUNTERPLAY`).
   - Aimless hanging pieces with zero compensation (`isAimless`) are rejected even when `AllowLosingSacrifices=true`.
7. **Lock-Free Per-Worker Node Accounting**: Tracks `std_nodes`, `sac_nodes`, and `total_nodes` without atomic `lock xadd` overhead, preserving 8-thread scalability.

## 2. Automated Test Results (`tests/test_sacrificefish_101.py`)

**Total: 54 PASSED, 0 FAILED**

- **Part A (All 39 original v1.0 tests, strictly unchanged)**: **39 PASSED, 0 FAILED**
  - UCI options & defaults (`SacrificeMode=Chaos`, `SacrificeIntensity=100`, `"Maximum Sacrifice"` alias): 20/20
  - Perft (`startpos` d1-d4, `kiwipete` d1-d3, `pos3` d4): 8/8
  - Forced mate preservation: 3/3
  - Sacrifice detection, blunder rejection, and `Rxd6+` regression: 8/8
- **Part B (15 new Maximum Sacrifice 2.0 tests)**: **15 PASSED, 0 FAILED**
  - Version string `SacrificeFish 1.0.1`
  - Node accounting invariant (`std_nodes + sac_nodes == total_nodes`) on 1T and 8T
  - Independent sacrifice nodes searched (`sac_nodes > 0`)
  - `Rxd6+` piece-type breakdown (`q_sac`, `r_sac`, `m_sac`, `p_sac`) — MaxSac 2.0 independently played **`16. Rxd6+`** (`sac_score 2039`, `sac_material 400`, `r_sac=1`)
  - Sharp middlegame test (`r2q1rk1/...`): MaxSac 2.0 found quiet triple sacrifice **`Na4`** (`c3a4`, `minor+pawn+quiet+triple+(x3,peak=420)`, `sac_score 1741`, `sac_depth 13`)
  - Forced mate preservation, quiet/preparatory search, losing-position counterplay, immediate-mate avoidance
  - 8-thread + `Hash=2048 MB` + `movetime 1000`: completed cleanly in `1000 ms` (`4,138,674` total nodes, `1,380,320` sac nodes)
  - Regression checks for `Normal`, `Tal`, `Aggressive`, `Chaos`: all 4 passed

## 3. Thread-Scaling Benchmarks (`tests/bench_threads.py`)

Hardware: Intel Core i5-1135G7 (4C/8T), 12 GB RAM, Windows x64, AVX2, 256 MB Hash.

| Mode | Threads | Time (ms) | Total Nodes | Std Nodes | Sac Nodes | Sac Depth | NPS |
|------|--------:|----------:|------------:|----------:|----------:|----------:|----:|
| Normal | 1 | 10 | 9,055 | 9,055 | 0 | 0 | 905,500 |
| Normal | 2 | 35 | 59,757 | 59,757 | 0 | 0 | 1,707,342 |
| Normal | 4 | 65 | 177,864 | 177,864 | 0 | 0 | 2,736,369 |
| Normal | 8 | 35 | 131,059 | 131,059 | 0 | 0 | 3,744,542 |
| MaximumSacrifice | 1 | 229 | 229,090 | 164,630 | 64,460 | 11 | 1,000,393 |
| MaximumSacrifice | 2 | 338 | 640,223 | 443,604 | 196,619 | 9 | 1,894,150 |
| MaximumSacrifice | 4 | 395 | 1,231,028 | 843,141 | 387,887 | 15 | 3,124,152 |
| MaximumSacrifice | 8 | 528 | 2,153,101 | 1,475,044 | 678,057 | 16 | **4,077,842** |

*Note*: On 8 threads, Maximum Sacrifice 2.0 reaches **4.08M NPS** with **31.5%** of total search nodes dedicated to sacrifice candidates (`678,057 / 2,153,101`), scaling smoothly from 1.00M NPS (1T) -> 1.89M (2T) -> 3.12M (4T) -> 4.08M (8T).
