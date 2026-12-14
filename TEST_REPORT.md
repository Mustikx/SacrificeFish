# SacrificeFish 1.2.0 — Automated Test & Quality Audit (`TEST_REPORT.md`)

Executed on final `SacrificeFish-1.2.0.exe` (`2026-12-13`). Full log preserved at [`evolution/test_120_final.txt`](evolution/test_120_final.txt).

## 1. Suite Breakdown (`tests/test_sacrificefish_120.py`)

- **Part A — Original 39 Tests (Unchanged / Non-Weakened)**: `39 / 39 PASSED` (UCI protocol, perft, mate preservation, sacrifice detection, `Rxd6+` regression, `Normal`/`Tal`/`Aggressive`/`Chaos` preservation, `AllowLosingSacrifices`, low-hash, `sacanalyze`).
- **Part B — New Maximum Sacrifice 4.0 & External Brilliant Tests**: `20 / 20 PASSED` (extended UCI options, `risk_cat`, `brilliant_cand`, WDL `=1000`, `std + sac == total`, `sac_nodes > 0`, `complexity` & `def_opts`, `SacrificeDepth=120`, 4T concurrency safety, forced mate preservation).
- **Part C — Stage-1 / v1.1.0 Root-Cause Regressions**: `12 / 12 PASSED` (anti-equal-trade control traps + anti-opening pawn-bleed + post-edit `G3 m7 Re1` phantom queen fix).
- **Part D — Independent Held-Out Master & Control Dataset (`evo_test.json`, 240 checks)**: `240 / 240 PASSED` (`sound_hits=111/140`, `unsound_avoided=27/40`, **`control_false_positives=0/60 = 100.0% clean`**).

**TOTAL RESULT: `311 PASSED, 0 FAILED`** (exceeding the `>= 300` automated check goal).

## 2. Unexecuted Optional / Deferred Tests

- Full 344-game 7-stage long tournament (`scripts/run_all_stages.ps1`) was intentionally **not** run per explicit user fast-track instruction; the crash-resumable harness remains intact and ready.
- AddressSanitizer/UBSan was not built on MinGW GCC 16.2.0 (static libasan not bundled cleanly on MSYS2 MinGW-w64); compensated via 4-thread concurrent search stress tests and assertion-clean runs.
