# SacrificeFish 1.0.1 — Root Cause Analysis (`ROOT_CAUSE_ANALYSIS.md`)

## 1. Executive Summary

During the controlled 4-thread (`512 MB` Hash, `30+1s`) test match of **SacrificeFish 1.0.1 (`Maximum Sacrifice 2.0`)** against unmodified official **Stockfish** (`702af64`, `nn-6abd563d6cfa.nnue`), 4 games completed before the tournament was safely paused:

| Game | Opening | Color | Result | Moves | Reported Sacs | Sound | Speculative | Unsound | Reported Q-Sacs | Avg NPS |
|-----:|---------|-------|--------|------:|--------------:|------:|------------:|--------:|----------------:|--------:|
| 1 | Italian Giuoco Piano | White | `0-1` | 19 | 13 | 3 | 0 | 10 | 4 | 2,471,057 |
| 2 | Italian Giuoco Piano | Black | `1-0` | 18 | 11 | 0 | 2 | 9 | 5 | 2,657,161 |
| 3 | Ruy Lopez Morphy | White | `0-1` | 29 | 15 | 1 | 5 | 9 | 2 | 2,965,038 |
| 4 | Ruy Lopez Morphy | Black | `1-0` | 12 | 8 | 0 | 0 | 8 | 4 | 2,335,122 |

**Key observation from Games 1–2**:
- 2 losses, average **18.5 moves**, 24 reported sacrifices, only **3 objectively sound** (12.5%), and **9 reported Queen sacrifices** across just 2 games — physically impossible as played sacrifices.
- Engine speed was strong (~2.56M NPS on 4 threads), proving the failure was **algorithmic decision-making and sacrifice classification**, not raw search speed.

---

## 2. Move-by-Move Audit of Games 1 & 2

### Game 1: Italian Giuoco Piano (SacrificeFish White vs Stockfish Black, `0-1`, 19 moves)
`1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. b4 Bxb4 5. c3 Ba5 6. d4 d6 7. Qb3 Qd7 8. Ba3 exd4 9. Ng5 Nh6 10. Be2 d3 11. Bd1 Qe7 12. Nxf7 Qxe4+ 13. Kd2 Qf4+ 14. Ke1 Nxf7 15. h4 O-O 16. g3 Qe4+ 17. Kd2 Qxh1 18. Qc4 Bb6 19. Bxc5`

- **Moves 4–8 (`4. b4!`, `5. c3`, `8. Ba3`) — GENUINELY STRONG**:
  - `4. b4` (Evans Gambit): `obj = -7 cp`, Stockfish verify = `-13 cp` (**SOUND**).
  - `5. c3`: `obj = -1 cp`, Stockfish verify = `-11 cp` (**SOUND**).
  - `8. Ba3`: `obj = -57 cp`, Stockfish verify = `-44 cp` (**SOUND**).
- **Move 9 (`9. Ng5?`) — FIRST CRITICAL FAILURE**:
  - `obj = -216 cp`, Stockfish verify = `-226 cp` (**UNSOUND**), `override = True`, `sac_score = 3700`, `sac_material = 550`.
  - Why: `MaximumSacrifice` allowed `candCp >= -280` from an equal position. Because `9. Ng5` gets refuted with material loss deeper in the PV, `analyze_pv` scored the future refutation loss as a `mega (x4)` sacrifice (`sc=3700`) and overrode sound moves.
- **Move 10 (`10. Be2??`) — DEATH SPIRAL BEGINS**:
  - `obj = -458 cp`, Stockfish verify = `-484 cp` (**UNSOUND**), `override = True`, `sac_score = 2191`.
  - Why: Since `bestObjCp < -50`, `select_best_move` permitted `lossCp <= 350` on EVERY move! It threw away another `-242 cp`.
- **Moves 12–19 (`12. Nxf7`, `13. Kd2`, `14. Ke1`, `15. h4`, `16. g3`, `17. Kd2`, `18. Qc4`, `19. Bxc5`) — FAKE PV-LOSS QUEEN SACRIFICES**:
  - `13. Kd2` (forced king evasion!) was classified as a **Queen sacrifice (`mat=1220`, `sc=4051`)** because Black won White's Queen deeper in the losing PV.
  - `14. Ke1` (moving the King back!) was classified as a **second Queen sacrifice (`mat=1010`, `sc=4372`)**!
  - `18. Qc4` was classified as a **fourth Queen sacrifice (`mat=1540`, `sc=4585`)**!

### Game 2: Italian Giuoco Piano (Stockfish White vs SacrificeFish Black, `1-0`, 18 moves)
`1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. d3 Qe7 5. O-O Nf6 6. Nc3 Qd8 7. Nd5 O-O 8. c3 b6? 9. Bg5 Be7 10. Nxe7+ Qxe7 11. Nh4 d6 12. Bd5 Na5 13. Bxa8 Nxc4 14. dxc4 h6 15. Bxf6 Qd7 16. Nf5 g6 17. Nxh6+ Kh7 18. Qc1 Qd8`

- **Move 8 (`8... b6??`) — SMOKING GUN OF THE PV-REFUTATION BUG**:
  - `b7b6` is a quiet pawn move that does NOT offer any piece. Yet v1.0.1 reported:
    `mat=1000, sc=4054, chain=queen+minor+pawn+triple, obj=-254 cp, override=True`.
  - Because `8... b6` weakens the position so badly that Stockfish's refutation wins Black's Queen later in the PV, `analyze_pv` mistook the **opponent's refutation winning our Queen** for a **deliberate Queen sacrifice**, awarding `sac_score = 4054` and overriding the solid move!
- **Moves 16–18 (`16... g6`, `17... Kh7`, `18... Qd8`) — 3 MORE FAKE QUEEN SACRIFICES**:
  - `17... Kh7` (forced king move out of check!) was counted as a Queen sacrifice (`mat=570`, `sc=2577`)!
  - That explains how Game 2 reported **5 Queen sacrifices in 18 moves** when Black never played a single genuine Queen sacrifice!

---

## 3. Source-Code Root Causes Identified

### RC-1: PV Material-Loss Misclassification (`src/sacrifice.cpp::analyze_pv`, lines 625–675)
- `analyze_pv()` credited *any* net material deficit occurring anywhere in the PV (up to ply 40) to the root move, **even when ply 0 did not offer, hang, or tactically initiate a sacrifice** and even when the position was already losing (`objCp <= -200`).
- **Effect**: Opponent refutations that win our Queen/Rook 6–12 plies later were misclassified as "Queen + triple sacrifices" with massive `sac_score` (3,000–4,500), actively incentivizing the engine to play **blunders**!

### RC-2: Compounding Losing-Position Death Spiral (`src/sacrifice.cpp::select_best_move`, lines 815–825)
- In `MaximumSacrifice` mode:
  ```cpp
  if (bestObjCp >= -50 && bestObjCp < 200 && candCp < -280) continue;
  if (bestObjCp < -50 && lossCp > 350) continue;
  ```
- Allowing `-280 cp` from equality and then another `350 cp` loss *on every subsequent move* guaranteed an exponential collapse (`0 -> -250 -> -500 -> -800 -> -1200`) in under 10 moves.

### RC-3: Uncoupled `sacrificeScore` Overpowering Objective Evaluation (`src/sacrifice.cpp::select_best_move`, lines 852–858)
- Selection ranked eligible moves purely by `candA.sacrificeScore` without subtracting a risk/WDL/eval-loss penalty. A `-250 cp` blunder with a high fake `sac_score` always beat a `+10 cp` sound Evans Gambit!

### RC-4: Conflation of "PV-Analyzed Future Material Loss" with "Actually Played Sacrifices" (`tests/run_tournament.py` & `src/sacrifice.cpp`)
- `info string sacrifice` reported `q_sac / r_sac / m_sac / p_sac` from the entire future PV rather than distinguishing **actually played ply-0 sacrifice moves** from **PV-projected candidate chains**. As a result, a single threatened Queen in a losing position was re-counted on moves 12, 13, 14, 16, 17, 18.

### RC-5: Missing WDL Risk Model
- Raw centipawn thresholds ignore game phase and Stockfish's calibrated `WinRateModel` (`win_rate_model`). Losing 180 cp at `+600` barely affects Win probability (`>99%`), whereas losing 180 cp at `0` collapses Win+Draw probability.

### RC-6: Missing Proactive Sacrifice-Creation Evaluation
- When no immediate sound sacrifice existed, v1.0.1 lacked a way to prefer **attack-building moves** (king-zone pressure, open files, development, piece activity, initiative) and instead forced unsound moves to get `sac_score > 0`.

---

## 4. Required Fixes for SacrificeFish 1.1.0

1. **Strict Genuine-Sacrifice Verification**: A move can only be credited as a played sacrifice if ply 0 itself (or a forcing check/capture chain starting at ply 0) genuinely offers material (`is_sacrifice_candidate` or real net deficit initiated by root side within plies 0–2) AND passes tactical/WDL verification. Forced king evasions and passive blunders refuted 8 plies later are **never** classified as sacrifices.
2. **WDL-Anchored 3-Stage Decision Engine**: Separate objective Stockfish evaluation, WDL win/draw/loss risk, and creative sacrifice/attack potential. Never allow a sacrifice bonus to turn a winning/equal move into a losing blunder (unless `AllowLosingSacrifices=true`, and even then strictly reject aimless losses).
3. **Eliminate the Losing-Position Death Spiral**: In losing positions (`bestObjCp < -100`), cap allowed eval loss tightly (`<= 40–60 cp`) so counterplay sacrifices must *maintain or improve* practical resistance rather than accelerating collapse.
4. **Proactive Sacrifice-Creation Intelligence**: When no sound immediate sacrifice is available, rank near-equal objective moves (`lossCp <= 20–30 cp`) by attacking setup quality (enemy king safety, open files, piece activity, king-zone attackers, escape squares, initiative) — building Tal/Nezhmetdinov positions *before* striking!
5. **Honest Separated Measurement**: Track `played_sac` (actually played on ply 0) separately from `pv_sac_chain` (projected continuation), `candidates_examined`, `candidates_verified`, `accepted`, `declined`, `temporary`, `permanent`, `sound`, `risky`, `unsound`.
