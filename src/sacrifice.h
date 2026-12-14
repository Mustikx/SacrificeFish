/*
  SacrificeFish 2.0.0-beta2, a sacrifice-oriented UCI chess engine based on Stockfish
  Copyright (C) 2026 SacrificeFish contributors
  Copyright (C) 2004-2026 The Stockfish developers (see AUTHORS file)

  SacrificeFish is free software: you can redistribute it and/or modify
  it under the terms of the GNU General Public License as published by
  the Free Software Foundation, either version 3 of the License, or
  (at your option) any later version.

  SacrificeFish is distributed in the hope that it will be useful,
  but WITHOUT ANY WARRANTY; without even the implied warranty of
  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
  GNU General Public License for more details.

  You should have received a copy of the GNU General Public License
  along with this program.  If not, see <http://www.gnu.org/licenses/>.
*/

#ifndef SACRIFICE_H_INCLUDED
#define SACRIFICE_H_INCLUDED

#include <algorithm>
#include <array>
#include <cstdint>
#include <string>
#include <vector>

#include "position.h"
#include "types.h"

namespace Stockfish {

class OptionsMap;

namespace Search {
struct RootMove;
}

namespace Sacrifice {

constexpr int SacrificePawnValue   = 100;
constexpr int SacrificeKnightValue = 320;
constexpr int SacrificeBishopValue = 330;
constexpr int SacrificeRookValue   = 500;
constexpr int SacrificeQueenValue  = 900;

// Maximum Sacrifice 4.0 extended analysis horizon (default 40, configurable up to 120 plies)
constexpr int DefaultMaxSacHorizonPlies = 40;
constexpr int MaxSupportedHorizonPlies  = 120;

enum class Mode {
    Normal,
    Tal,
    Aggressive,
    Chaos,
    MaximumSacrifice,
    Balanced,      // 2.0: strength-first, only verified sound/forced sacrifices, no search changes
    Spectacular,   // 2.0: max-style search, prefers deep/creative verified combinations
    Experimental,  // 2.0: max-style search with experimental, looser gates (opt-in only)
    Analysis       // beta2: plays the objective best move, reports verified sacrifice candidates
};

// 2.0 six-way sacrifice safety classification (see classify_sacrifice()).
enum class SacClass {
    None,
    Sound,            // keeps (nearly) the full objective value against best defence
    Forced,           // the sacrifice is the only move that keeps the result
    RiskyDefensible,  // small objective concession, result class (W/D/L) unchanged
    Speculative,      // noticeable concession, compensation not proven
    Unsound,          // loses value / changes result class: never played voluntarily
    Desperado         // already lost: last-chance sacrifice that does not worsen things
};

enum class RiskCategory {
    None,
    SoundSafe,
    SoundRisky,
    Speculative,
    Unsound
};

// 2.0 beta2 search strategies (algorithm families A-F plus the beta1 baseline).
//   Static       : beta1 behaviour, constant MultiPV per mode
//   Dynamic      : A, MultiPV scaled by the position's tactical load
//   Forcing      : B, verification of checking/capturing sacrifices only
//   Compensation : C, verification of candidates ranked by attacking compensation
//   Adaptive     : D, shallow screen then node-budgeted deep verification
//   WdlRisk      : E, verification gated by phase-aware WDL loss
//   Hybrid       : F, C + D + E combined (default)
enum class Strategy {
    Static,
    Dynamic,
    Forcing,
    Compensation,
    Adaptive,
    WdlRisk,
    Hybrid
};

struct Config {
    Mode     mode              = Mode::Chaos;
    Strategy strategy          = Strategy::Forcing;
    int      verifyCandidates  = 3;    // 1..16 sacrifice moves given a focused search
    int      verifyDepthBonus  = 5;    // extra plies for forcing candidates
    int      verifyNodePercent = 80;   // verification node budget, % of the main search
    int      mainSearchPercent = 60;   // share of time/nodes left to the unmodified main search
    int      soundLossTol      = 15;   // cp
    int      riskyLossTol      = 45;   // cp
    int      maxSacLoss        = 400;  // cp MaximumSacrifice may give up for a sacrifice
    int      wdlTol            = 60;   // permille of expected score
    int      forcingPriority   = 200;  // %
    int      compensationWeight = 100;  // %
    int      materialLimit     = 900;  // largest piece value that may be offered
    int  intensity             = 100;  // 0..100
    int  depth                 = 20;   // Max half-moves for sacrifice chain analysis (1..120)
    int  searchBudget          = 40;   // Extra calculation budget % for sacrifice candidates
    int  queenWeight           = 120;
    int  rookWeight            = 115;
    int  minorWeight           = 105;
    int  pawnWeight            = 100;
    int  kingAttackWeight      = 115;
    int  maxEvalLoss           = 200;
    int  setupWeight           = 140;  // Maximum Sacrifice 4.0 proactive attack setup weight
    int  riskyWeight           = 115;  // Sound-but-risky preference weight
    int  multiSacBonus         = 135;  // Multi-piece sacrifice chain multiplier
    int  brilliantWeight       = 200;  // External Brilliant-candidate priority weight
    bool allowLosingSacrifices = false;

    bool active() const { return mode != Mode::Normal && intensity > 0; }
    bool is_max_sac() const { return mode == Mode::MaximumSacrifice && intensity > 0; }
    // Modes that use the Maximum-Sacrifice style analysis, search budget and root promotion.
    bool max_style() const {
        return intensity > 0
            && (mode == Mode::MaximumSacrifice || mode == Mode::Spectacular
                || mode == Mode::Experimental);
    }
    // Modes that modify the inner alpha-beta search (pruning/LMR/extension). Balanced never does.
    bool modifies_search() const { return active() && mode != Mode::Balanced && searchBudget > 0; }
    bool allows_losing() const { return allowLosingSacrifices; }
    // Staged search: unmodified main search followed by per-candidate verification.
    bool staged() const {
        return active() && strategy != Strategy::Static && strategy != Strategy::Dynamic;
    }
    bool wdl_gated() const {
        return strategy == Strategy::WdlRisk || strategy == Strategy::Hybrid;
    }

    int effective_horizon() const {
        if (mode == Mode::MaximumSacrifice)
            return std::clamp(std::max(depth, DefaultMaxSacHorizonPlies), 1, MaxSupportedHorizonPlies);
        return std::clamp(depth, 1, MaxSupportedHorizonPlies);
    }

    int target_root_candidates() const;
    int mate_tolerance_plies() const;
    int effective_max_eval_loss(Value bestObjScore) const;

    static Config from_options(const OptionsMap& options);
};

enum SacrificeFlags : uint32_t {
    SAC_NONE        = 0,
    SAC_PAWN        = 1u << 0,
    SAC_MINOR       = 1u << 1,
    SAC_EXCHANGE    = 1u << 2,
    SAC_ROOK        = 1u << 3,
    SAC_QUEEN       = 1u << 4,
    SAC_QUIET       = 1u << 5,
    SAC_CONSECUTIVE = 1u << 6,
    SAC_DOUBLE      = 1u << 7,
    SAC_TRIPLE      = 1u << 8,
    SAC_MEGA        = 1u << 9,   // 4+ distinct sacrifice events
    SAC_POSITIONAL  = 1u << 10,
    SAC_DECLINED    = 1u << 11,
    SAC_MATE_CHAIN  = 1u << 12,
    SAC_COUNTERPLAY = 1u << 13,
    SAC_DEFENSIVE   = 1u << 14,
};

struct Analysis {
    bool         isPlayedSacrifice     = false;
    bool         isGenuineSacrifice    = false;
    bool         isBrilliantCandidate  = false;
    bool         isBlunder             = false;
    bool         isAimless             = false;
    RiskCategory riskCategory          = RiskCategory::None;
    SacClass     sacClass              = SacClass::None;
    int          altGapCp              = 0;  // objective gap to best non-sacrificial alternative
    std::string  playedSacType         = "none";
    std::string  sacKind               = "none";
    int          playedMaterial        = 0;
    int          rawMaterialLoss       = 0;
    int          netMaterialEnd        = 0;
    int          recoveredMaterial     = 0;
    int          sacrificeEvents       = 0;
    int          consecutiveEvents     = 0;
    int          queenSacs             = 0;
    int          rookSacs              = 0;
    int          exchangeSacs          = 0;
    int          minorSacs             = 0;
    int          pawnSacs              = 0;
    int          quietOffers           = 0;
    int          kingAttackScore       = 0;
    int          setupScore            = 0;
    int          complexityScore       = 0;
    int          defenseOptions        = 0;
    int          enemyEscapeSquares    = 8;
    int          depthReached          = 0;
    int          scoreDropAcrossDepths = 0;
    int          depthStableCount      = 0;
    int          sacrificeScore        = 0;
    int          utilityScore          = 0;
    int          mateDistance          = 0;
    int          evalLossCp            = 0;
    int          wdlWin                = 0;
    int          wdlDraw               = 0;
    int          wdlLoss               = 0;
    int          wdlDrop               = 0;
    uint32_t     flags                 = SAC_NONE;
    std::string  bestDefense;
    std::string  defenseStatus;
    std::string  riskLevel;
    std::string  chainDescription;
    std::string  reason;
    std::string  objScoreStr;
};

struct SelectionResult {
    size_t   selectedIndex      = 0;
    Analysis selectedAnalysis;
    bool     overrodeBest       = false;
    int      maxDepthReached    = 0;
    int      candidatesExamined = 0;
    int      candidatesVerified = 0;
};

struct NodeStats {
    uint64_t standardNodes  = 0;
    uint64_t sacrificeNodes = 0;
    uint64_t totalNodes() const { return standardNodes + sacrificeNodes; }
};

constexpr int piece_value(PieceType pt) {
    switch (pt)
    {
    case PAWN:
        return SacrificePawnValue;
    case KNIGHT:
        return SacrificeKnightValue;
    case BISHOP:
        return SacrificeBishopValue;
    case ROOK:
        return SacrificeRookValue;
    case QUEEN:
        return SacrificeQueenValue;
    default:
        return 0;
    }
}

int material_of(const Position& pos, Color c);
int material_balance(const Position& pos, Color perspective);

Mode        parse_mode(const std::string& name);
const char* mode_to_string(Mode m);
const char* risk_category_to_string(RiskCategory rc);
const char* sac_class_to_string(SacClass sc);

// Pure, unit-testable 2.0 safety classifier. All values in normalized centipawns from the
// side-to-move perspective (mate scores mapped to +-25000 range by the caller).
//   bestCp      : best objective score at the root
//   candCp      : objective score of the sacrificial move
//   altCp       : best score among non-sacrificial alternatives (-30000 if none searched)
//   wdlDrop     : expected-score drop in permille vs the best move
//   stable      : score stable across iterations and an exact (not bound) root score
SacClass classify_sacrifice(int  bestCp,
                            int  candCp,
                            int  altCp,
                            int  wdlDrop,
                            bool stable,
                            int  soundLossTol = 15,
                            int  riskyLossTol = 45,
                            int  wdlTol       = 40);

// Whether a mode may voluntarily play a move of the given class instead of the objective best.
bool mode_allows_override(const Config& cfg, SacClass sc, int bestCp, int lossCp, int wdlDrop);

int enemy_king_escape_squares(const Position& pos, Color attacker);
int evaluate_attack_setup(const Position& pos, Color attacker);

bool is_sacrifice_candidate(const Position& pos, Move move, bool givesCheck, bool capture);

// Fast hot-loop inline pre-filter: skips king moves and obvious non-losing captures
// without incurring full SEE calls inside search<NT>().
inline bool quick_is_sacrifice_candidate(const Position& pos, Move move, bool givesCheck, bool capture) {
    PieceType mpt = type_of(pos.moved_piece(move));
    if (mpt == KING)
        return false;
    if (capture && !givesCheck)
    {
        Piece cap = pos.piece_on(move.to_sq());
        if (cap != NO_PIECE && piece_value(type_of(cap)) >= piece_value(mpt))
            return false;
    }
    return is_sacrifice_candidate(pos, move, givesCheck, capture);
}

int               root_sacrifice_potential(const Position& pos, Move move);
std::vector<Move> enumerate_root_sacrifice_candidates(const Position& pos, size_t maxCount);

// One root move to be verified by a focused search.
struct Candidate {
    Move move;
    bool forcing;  // gives check or captures
    int  priority;
};

// Cheap discovery + culling of sacrifice candidates (stages B and C).
std::vector<Candidate> plan_candidates(const Position& rootPos, const Config& cfg);
// MultiPV width used by the Dynamic strategy.
int dynamic_multipv(const Position& rootPos, const Config& cfg);
// WDL loss tolerated by the WDL-gated strategies (stricter in simplified positions).
int phase_wdl_tolerance(const Position& pos, const Config& cfg);

Analysis analyze_pv_inplace(Position&                 scratchPos,
                            const std::vector<Move>&  pv,
                            Value                     objectiveScore,
                            Value                     bestObjectiveScore,
                            const std::array<int, 3>& bestWdl,
                            const Config&             cfg);

Analysis analyze_pv(const Position&          rootPos,
                    const std::vector<Move>& pv,
                    Value                    objectiveScore,
                    Value                    bestObjectiveScore,
                    const Config&            cfg);

SelectionResult select_best_move(const Position&                      rootPos,
                                 const std::vector<Search::RootMove>& rootMoves,
                                 size_t                               searchedCount,
                                 const Config&                        cfg);

std::string format_info_string(const SelectionResult& sel,
                               const std::string&     chosenMove,
                               const NodeStats&       nodeStats);

std::string format_objective_score(Value v, const Position& pos);

// One "candidate ..." report line for a verified root move (ANALYSIS mode / SacrificeReport).
std::string describe_candidate(const Position&          rootPos,
                               const std::vector<Move>& pv,
                               Value                    score,
                               Value                    bestScore,
                               Value                    altScore,
                               const std::string&       moveStr,
                               const Config&            cfg);

}  // namespace Sacrifice

}  // namespace Stockfish

#endif  // #ifndef SACRIFICE_H_INCLUDED
