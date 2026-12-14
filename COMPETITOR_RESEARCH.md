# Competitor Engine & EAS Research (`COMPETITOR_RESEARCH.md`)

This document surveys 13 chess engines and Stefan Pohl's **EAS (Engine Aggressiveness Statistics)** framework to inform the architecture of **SacrificeFish 1.1.0**. No code from GPL-3.0-incompatible projects was copied; all ideas are synthesized into original GPL-3.0 C++ code.

---

## 1. Verified Engine Catalog & Licensing

| # | Engine | Author / Maintainer | Repository / Source | Language | Verified Version | License | GPL-3.0 Compatible? |
|---|--------|---------------------|---------------------|----------|------------------|---------|---------------------|
| 1 | **Stockfish** | Stockfish Developers | `official-stockfish/Stockfish` | C++17 | `dev` (`702af64`, 2026) | GPL-3.0 | Base engine (GPL-3.0) |
| 2 | **Patricia** | Adam Kulju | `Adam-Kulju/Patricia` | C++ | v4 / active dev (~3500 Elo, >430k EAS) | MIT | Yes (permissive) |
| 3 | **AggroChess** | PhelRin | `PhelRin/AggroChess` | Rust | Active dev | GPL-3.0 | Yes |
| 4 | **Chess System Tal** | Chris Whittington / Ed Schröder | `ChrisWhittington/Chess-System-Tal-NNUE-2` | C/C++ | CSTal NNUE 2 (EAS builds) | Proprietary / custom freeware | **No** (do not copy code) |
| 5 | **OpenTal** | Paweł Kozioł / Brendan Norman | `bcm314/OpenTal` (Rodent-based) | C++ | v1.1 | GPL | Yes |
| 6 | **Jackal** | Tomasz Jaworski | `TomaszJaworski777/Jackal` | Rust | Active dev (MCTS CPU) | Open-source | Reference only |
| 7 | **Dtsudo Queen Sacrifice Bot** | dtsudo | `dtsudo/Dtsudo-Queen-Sacrifice-Bot` | JS/Web | Active bot | MIT | Yes (concept only) |
| 8 | **Leela Chess Zero (Lc0)** | Lc0 Team | `LeelaChessZero/lc0` | C++ | v0.30+ / v0.31+ | GPL-3.0 (+ Sec 7) | Yes |
| 9 | **Berserk** | Jay Honnold | `jhonnold/berserk` | C | v14 / dev | GPL-3.0 | Yes |
| 10 | **PlentyChess** | Yoshie2000 | `Yoshie2000/PlentyChess` | C++ | v8.0.0 | GPL-3.0 | Yes |
| 11 | **Obsidian** | Gabriele Lombardo (`gab8192`) | `gab8192/Obsidian` | C++ | v15.0 | GPL-3.0 | Yes |
| 12 | **Reckless** | codedeliveryservice | `codedeliveryservice/Reckless` | Rust | v0.9.0 / 0.10-dev | AGPL-3.0 | **Careful** (AGPL-3.0; do not copy code) |
| 13 | **Caissa** | Michał Witanowski (`Witek902`) | `Witek902/Caissa` | C++ | v2.0+ | MIT | Yes (permissive) |

---

## 2. Deep Dive: Patricia, AggroChess, and Lc0

### 2.1 Patricia (Adam Kulju) — Why It Achieves ~3500 Elo AND >430,000 EAS
Patricia solves the exact paradox SacrificeFish 1.0.1 struggled with (how to sacrifice frequently *without* collapsing in 18 moves):
1. **Asymmetrical Evaluation (One-Sided)**: Aggression/sacrifice bonuses apply **only to the root attacking side**, not symmetrically.
2. **Compensation-Gated Sacrifice Reward**: Instead of rewarding raw material loss (which rewards blunders!), Patricia rewards **going down in material *when* the neural evaluation says the position is still better than static material suggests** (i.e. dynamic initiative/attack compensates for the material).
3. **Draw Contempt (~30 cp)**: Avoids sterile repetitions and dry equal endgames, naturally steering games into sharp, unbalanced battles where genuine sacrifices become tactically viable.
4. **Attack-Biased Steering**: Favors open files toward the enemy king, piece proximity to the king, and continuous threats *before* sacrificing.

### 2.2 AggroChess (PhelRin)
- Built around Mikhail Tal / Morphy / Fischer / Kasparov attacking heuristics:
  - Coordinates multiple attacking pieces toward the enemy king.
  - Applies bounded speculative sacrifice discounts when king safety is compromised.
  - Refuses passive drawing lines in favor of dynamic piece activity.

### 2.3 Leela Chess Zero (Lc0) — WDL Contempt & Risk Calibration
- Uses calibrated **Win / Draw / Loss (`WDL`) probabilities** rather than raw centipawn cutoffs.
- Allows dynamic risk management: a 100 cp sacrifice at `+500` barely changes expected WDL score, whereas a 250 cp drop at `0` collapses Win+Draw probability.

### 2.4 Top Classical Alpha-Beta Engines (Stockfish, Berserk, PlentyChess, Obsidian, Reckless, Caissa)
- Maintain extreme tactical accuracy via deep PVS + LMR + Singular Extensions + TT + NNUE, keeping NPS high by **never doing heavy allocations or full board copies inside the hot search loop** and keeping extensions strictly bounded to avoid tree explosion.

---

## 3. Answers to the 7 Core Architectural Questions

1. **How do they detect genuine sacrifices?**
   - By checking whether the **root move itself** (or a forcing sequence initiated immediately by the root side) creates a real material deficit while the engine's **objective evaluation remains competitive or winning** (eval > material expectation).
2. **How do they eliminate ordinary trades?**
   - By checking SEE and next-ply recaptures: if material balance returns to near-zero within 1–2 plies (`QxQ`, `BxN`), it is an exchange, not a sacrifice.
3. **How do they create positions where sacrifices become possible?**
   - Through **proactive attack-building heuristics** (king-zone pressure, open files, pawn storms, piece activity, development lead, avoiding dry trades and draws via mild contempt) during normal moves where no immediate sacrifice exists.
4. **At what depth do they verify sacrifices?**
   - Verified inside the main alpha-beta search (typically 12–25+ plies in blitz/rapid) with reduced LMR and protected pruning on forcing/sacrificial lines — never trusted on 1-ply heuristics alone.
5. **How do they preserve playing strength?**
   - **Never let a sacrifice bonus override a massive WDL/objective drop.** Patricia stays ~3500 Elo because every sacrifice must pass deep tactical search against the opponent's best defense!
6. **How do they minimize performance loss?**
   - Keep hot-loop checks O(1) bitboard operations (no FEN parsing, no heap allocations in `search<NT>()`), reuse TT entries across root candidates, and avoid atomic contention across threads.
7. **How do they evaluate long sacrifice chains?**
   - Track peak net material deficit (anti-double-counting) along the verified PV, separately measuring immediate ply-0 sacrifices vs multi-move chains, and weighing king escape squares + direct mate threats over material recovery.

---

## 4. Stefan Pohl's EAS (Engine Aggressiveness Statistics)

- **Source**: [Stefan Pohl Computer Chess (SPCC)](https://www.sp-cc.de/)
- **Components**:
  1. **Sacrifice Rate (`Sacs`)**: Genuine material drops held during winning/sharp games.
  2. **Short Win Rate (`Shorts`)**: Fast decisive victories punishing opponent errors.
  3. **Avoidable Draw Rate**: Penalizes passive/dry draws.
- **Reference Benchmarks**:
  - Standard top engines: ~50,000–100,000 EAS
  - Stockfish: ~190,000–250,000 EAS
  - Patricia: ~400,000–430,000+ EAS
- **Integration in SacrificeFish 1.1.0**:
  - SacrificeFish provides `scripts/eas_analyzer.py` to compute EAS-style PGN metrics (Sacrifice Rate, Short Win Rate, Draw Avoidance) **completely separated** from SacrificeFish's internal sacrifice counters, and produces standard PGNs directly compatible with Stefan Pohl's official Windows `EAS` executable.
