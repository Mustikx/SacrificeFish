# SacrificeFish Evolution Log (`EVOLUTION_LOG.md`)

Continuous checkpointed progression from SacrificeFish 1.0.0 through 1.2.0 (Maximum Sacrifice 4.0 + External Brilliant Move Optimization).

| Checkpoint | Version / Build | Key Engineering & Algorithmic Change | Benchmark / Verification Result | Decision |
|---|---|---|---|---|
| CP-0 | `1.0.0` (`backups/v1.0/`) | Initial Sacrifice Search System + 5 modes + `ucioption.cpp` fix | 39/39 tests pass; Chaos vs Normal `2/3/3` | Baseline |
| CP-1 | `1.0.1` (`backups/v1.0.1/`) | Maximum Sacrifice 2.0: 40-ply horizon, `+1` ply selective extension, escape squares, anti-aimless | 54/54 tests; `evo_test`: `38.5%` exact, `48.0%` control clean | Over-aggressive on controls -> evolve |
| CP-2 | `1.1.0` (`backups/v1.1.0/`) | Maximum Sacrifice 3.0: ply-0 vs PV separation, WDL decision model, `evaluate_attack_setup`, 670 master DB | 104/104 tests; `evo_test`: `57.0%` exact, `90.0%` control clean; vs SF19 `0/0/4` (`26.9%` sac acc) | Retained sound core -> launch Project Evolution |
| CP-3 | Dataset & Opponents | Built 2,997-pos SF19-verified DB (`evo_train=1757`, `evo_dev=601`, `evo_test=639`) + verified official SF16, SF17, SF18, SF19 | 4 unmodified official binaries & NNUEs locked in `opponents/manifest.json` | Kept |
| CP-4 | `1.2.0-alpha1` PGO | Multi-stage verification, Brilliant-candidate scoring, WDL risk/complexity matrix, 40–120 ply `SacrificeDepth`, GCC AVX2+LTO+PGO | `MaxSac 8T`: `3,436,867 -> 4,707,187 NPS` (+37.0% speedup) | Kept |
| CP-5 | Pareto Tuning (`evo_dev`) | Evaluated `Default-4.0` vs 4 Pareto candidates (`BrilliantHunter`, `PrecisionZeroBlunder`, `TalSetup`, `HyperMultiSac`) on 120 dev positions | `Default-4.0` dominated (`46.7%` uns avoid); Pareto frontier reached `66.7%` uns avoid & `100%` ctrl clean | Adopted Pareto-balanced weights |
| CP-6 | `1.2.0-rc1` (`checkpoints/`) | Fixed `immediateEqualRecapture` (`prevBalance - 30`) + baked Pareto defaults; ran 311 tests + 10 Stage 1 games (`rc1` vs SF16/SF17) | `311/311` tests (`0/60` ctrl FP); vs SF17 `0/4/0 (50%, 100% sound, 3 Bril)`; vs SF16 `0/2/4` (`42.9%` acc) | Root-caused `quiet_offered_piece_value` & pawn override cap |
| CP-7 | **`1.2.0` Final Release** (`SacrificeFish-1.2.0.exe`) | Scoped `quiet_offered_piece_value` to `movedTo` (fixed phantom Queen tags), tightened equal-pos pawn override (`<=18cp, depthStable>=1`), updated `run_evolution_tournament.py` rejected/lost-defense filters | **`311/311` tests pass**; `evo_test` **`57.5%` exact, `82.7%` SoundSac (vs SF19 `75.5%`), `100%` CtrlClean, 17 Bril**; vs SF19 **`37.5%` (3 draws, 0 unsound, 2 Bril)**; vs SF16 **`50.0%` (100% sound, 3 Bril)** | **Accepted Final 1.2.0** |
