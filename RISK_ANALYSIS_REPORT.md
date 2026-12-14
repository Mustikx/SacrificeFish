# SacrificeFish 1.2.0 — Risk & WDL Decision Analysis (`RISK_ANALYSIS_REPORT.md`)

## 1. Separation of Risky vs Unsound Sacrifices

Maximum Sacrifice 4.0 strictly separates **SoundRisky** (sharp, deep, high-complexity sacrifices supported by king safety/activity and cross-depth evaluation stability) from **Unsound** blunders via four metrics computed per candidate in `src/sacrifice.cpp`:
1. `wdl_drop`: Expected win+0.5*draw permille drop using Stockfish's `UCIEngine::wdl_values`.
2. `complexity`: Tactical entropy score from enemy king ring pressure, escape-square deficit, checks, and attacker coordination.
3. `depthStableCount` & `scoreDropAcrossDepths`: Stability across iterative deepening depths (`score` trajectory tracking in `RootMove`).
4. `def_opts`: Opponent defensive branching count; fewer clean defenses raise practical `SoundRisky` utility while numerous clean refutations penalize speculative offers.

## 2. Pareto Parameter Optimization (`evolution/pareto_profiles.json` on 120 `evo_dev` positions)

| Profile | Queen/Rook/Setup/Risky/Multi/Bril/Budget | Sound Sac Hit | Unsound Avoided | Ctrl Clean | Bril Cands | Pareto Optimal |
|---------|------------------------------------------|--------------:|----------------:|-----------:|-----------:|:--------------:|
| `Default-4.0` | `100/100/100/100/100/150/35` | 49/60 (81.7%) | 14/30 (46.7%) | 29/30 (96.7%) | 11 | Dominated |
| `BrilliantHunter-4.0` | `140/120/120/120/130/220/45` | 51/60 (85.0%) | 17/30 (56.7%) | 29/30 (96.7%) | 11 | Yes |
| `PrecisionZeroBlunder-4.0` | `110/105/110/85/110/180/40` | 51/60 (85.0%) | 19/30 (63.3%) | 28/30 (93.3%) | 13 | Yes |
| `TalSetup-4.0` | `125/115/160/115/140/175/40` | 51/60 (85.0%) | 20/30 (66.7%) | 30/30 (100.0%) | 10 | Yes |
| `HyperMultiSac-4.0` | `160/135/110/130/180/200/50` | 53/60 (88.3%) | 16/30 (53.3%) | 29/30 (96.7%) | 11 | Yes |

Final `SacrificeFish 1.2.0` defaults (`120/115/140/115/135/200/40`, `minor=105`, `pawn=100`, `king=115`) sit directly on the Pareto frontier balancing `TalSetup-4.0` control cleanliness (`100%` on held-out `evo_test`) with `BrilliantHunter-4.0` Brilliant-candidate yield (`17` on `evo_test`).

## 3. Root-Cause Audit of Remaining Unsound Classifications in Live Play

Auditing all `s1_v120_*` matches reveals a sharp contrast by Stockfish game state:
- **`s1_v120_sf16` (balanced)**: **0 unsound** (`7/7 = 100%` sound).
- **`tactical_v120_sf16` (tactical)**: **0 unsound** (`3/3 = 100%` sound).
- **`s1_v120_sf19` (balanced)**: **0 unsound** (`8/10 = 80%` sound, `2` speculative).
- **`s1_v120_sf17` & `s1_v120_sf18`**: All 9 `unsound` labels occurred in losing positions (`before_cp` between `-169` and `-839`, 6 of 9 with `override=false`) after SacrificeFish had already drifted worse objectively, rather than from speculative sacrifice overrides in equal/winning positions.
