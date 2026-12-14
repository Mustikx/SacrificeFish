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

#include "sacrifice.h"

#include <algorithm>
#include <utility>
#include <cctype>
#include <cmath>
#include <sstream>

#include "attacks.h"
#include "bitboard.h"
#include "movegen.h"
#include "score.h"
#include "search.h"
#include "uci.h"
#include "ucioption.h"

namespace Stockfish::Sacrifice {

namespace {

std::string to_lower_copy(std::string s) {
    std::transform(s.begin(), s.end(), s.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return s;
}

inline int piece_weight_multiplier(PieceType pt, const Config& cfg) {
    switch (pt)
    {
    case PAWN:
        return cfg.pawnWeight;
    case KNIGHT:
    case BISHOP:
        return cfg.minorWeight;
    case ROOK:
        return cfg.rookWeight;
    case QUEEN:
        return cfg.queenWeight;
    default:
        return 100;
    }
}

inline bool is_attacked_by(const Position& pos, Square sq, Color by) {
    return bool(pos.attackers_to(sq) & pos.pieces(by));
}

inline int cheapest_attacker_value(const Position& pos, Square sq, Color by) {
    Bitboard attackers = pos.attackers_to(sq) & pos.pieces(by);
    if (!attackers)
        return 0;
    if (attackers & pos.pieces(by, PAWN))
        return SacrificePawnValue;
    if (attackers & pos.pieces(by, KNIGHT))
        return SacrificeKnightValue;
    if (attackers & pos.pieces(by, BISHOP))
        return SacrificeBishopValue;
    if (attackers & pos.pieces(by, ROOK))
        return SacrificeRookValue;
    if (attackers & pos.pieces(by, QUEEN))
        return SacrificeQueenValue;
    return 0;
}

inline std::array<int, 3> compute_wdl(Value v, const Position& pos) {
    if (is_mate(v))
        return {1000, 0, 0};
    if (is_mated(v))
        return {0, 0, 1000};
    if (v == -VALUE_INFINITE)
        return {0, 0, 1000};
    if (v == VALUE_INFINITE)
        return {1000, 0, 0};
    return UCIEngine::wdl_values(v, pos);
}

inline int expected_wdl_permille(const std::array<int, 3>& wdl) {
    return wdl[0] + wdl[1] / 2;
}

int evaluate_king_attack(const Position& pos, Color attacker, int& outEscapeSquares) {
    Color    defender = ~attacker;
    Square   ksq      = pos.square<KING>(defender);
    Bitboard kAdj     = Attacks::attacks_bb(KING, ksq, 0);
    Bitboard kingZone = kAdj | square_bb(ksq);

    if (attacker == WHITE && rank_of(ksq) > RANK_1)
        kingZone |= shift(kingZone, SOUTH);
    else if (attacker == BLACK && rank_of(ksq) < RANK_8)
        kingZone |= shift(kingZone, NORTH);

    int      escape   = 0;
    Bitboard emptyAdj = kAdj & ~pos.pieces();
    while (emptyAdj)
    {
        Square es = pop_lsb(emptyAdj);
        if (!is_attacked_by(pos, es, attacker))
            ++escape;
    }
    outEscapeSquares = escape;

    Bitboard occ          = pos.pieces();
    int      score        = 0;
    int      attackingPcs = 0;

    if (escape == 0)
        score += 130;
    else if (escape == 1)
        score += 80;
    else if (escape == 2)
        score += 38;

    for (PieceType pt : {KNIGHT, BISHOP, ROOK, QUEEN})
    {
        Bitboard bb = pos.pieces(attacker, pt);
        while (bb)
        {
            Square   s   = pop_lsb(bb);
            Bitboard atk = Attacks::attacks_bb(pt, s, occ);
            if (atk & kingZone)
            {
                ++attackingPcs;
                int hits = popcount(atk & kingZone);
                switch (pt)
                {
                case KNIGHT:
                    score += 25 * hits;
                    break;
                case BISHOP:
                    score += 25 * hits;
                    break;
                case ROOK:
                    score += 38 * hits;
                    break;
                case QUEEN:
                    score += 64 * hits;
                    break;
                default:
                    break;
                }
            }
        }
    }

    if (attackingPcs >= 3)
        score += 50 * (attackingPcs - 2);

    File kf = file_of(ksq);
    for (int df = -1; df <= 1; ++df)
    {
        int f = int(kf) + df;
        if (f < FILE_A || f > FILE_H)
            continue;
        Bitboard fbb = file_bb(File(f));
        if (!(pos.pieces(attacker, PAWN) & fbb))
            score += (pos.pieces(defender, PAWN) & fbb) ? 22 : 46;
        if (!(pos.pieces(defender, PAWN) & fbb & kingZone))
            score += 22;
    }

    return score;
}

int quiet_offered_piece_value(const Position& pos, Color side, Move lastMove) {
    Color opp      = ~side;
    int   maxOffer = 0;

    Square movedTo = lastMove.to_sq();
    Piece  movedPc = pos.piece_on(movedTo);
    if (movedPc != NO_PIECE && color_of(movedPc) == side && type_of(movedPc) != KING)
    {
        int mv     = piece_value(type_of(movedPc));
        int attVal = cheapest_attacker_value(pos, movedTo, opp);
        if (attVal > 0)
        {
            bool defended = is_attacked_by(pos, movedTo, side);
            if (!defended || attVal < mv)
                maxOffer = std::max(maxOffer, defended ? (mv - attVal) : mv);
        }
    }

    return maxOffer;
}

int to_approx_cp(Value v, const Position& pos) {
    if (v == -VALUE_INFINITE)
        return -30000;
    if (v == VALUE_INFINITE)
        return 30000;
    if (is_mate(v))
        return 25000 - (VALUE_MATE - v) * 10;
    if (is_mated(v))
        return -25000 + (VALUE_MATE + v) * 10;

    Score sc(v, pos);
    if (sc.is<Score::InternalUnits>())
        return sc.get<Score::InternalUnits>().value;
    if (sc.is<Score::Tablebase>())
    {
        auto tb = sc.get<Score::Tablebase>();
        return tb.win ? (10000 - tb.plies * 5) : (-10000 + tb.plies * 5);
    }
    return int(v);
}

std::string build_chain_description(uint32_t flags, int events, int maxDeficit) {
    std::vector<std::string> parts;
    if (flags & SAC_QUEEN)
        parts.push_back("queen");
    if (flags & SAC_ROOK)
        parts.push_back("rook");
    if (flags & SAC_EXCHANGE)
        parts.push_back("exchange");
    if (flags & SAC_MINOR)
        parts.push_back("minor");
    if (flags & SAC_PAWN)
        parts.push_back("pawn");
    if (flags & SAC_QUIET)
        parts.push_back("quiet");
    if (flags & SAC_MEGA)
        parts.push_back("mega");
    else if (flags & SAC_TRIPLE)
        parts.push_back("triple+");
    else if (flags & SAC_DOUBLE)
        parts.push_back("double");
    if (flags & SAC_CONSECUTIVE)
        parts.push_back("consecutive");
    if (flags & SAC_POSITIONAL)
        parts.push_back("positional");
    if (flags & SAC_DECLINED)
        parts.push_back("declined");
    if (flags & SAC_COUNTERPLAY)
        parts.push_back("counterplay");
    if (flags & SAC_DEFENSIVE)
        parts.push_back("defensive");
    if (flags & SAC_MATE_CHAIN)
        parts.push_back("mate_chain");

    if (parts.empty())
        return "none";

    std::string out;
    for (size_t i = 0; i < parts.size(); ++i)
    {
        if (i)
            out += "+";
        out += parts[i];
    }
    if (events > 1)
        out += "(x" + std::to_string(events) + ",peak=" + std::to_string(maxDeficit) + ")";
    return out;
}

const char* classify_type_name(int delta, PieceType lostType) {
    if (delta >= 750 || (lostType == QUEEN && delta >= 350))
        return "queen";
    if (lostType == ROOK && delta >= 350)
        return "rook";
    if (lostType == ROOK && delta >= 150)
        return "exchange";
    if (delta >= 250 || lostType == KNIGHT || lostType == BISHOP)
        return "minor";
    if (delta >= SacrificePawnValue)
        return "pawn";
    return "none";
}

// Fast count of legal opponent replies at `pos` that do not immediately hang material
int count_strong_defenses(Position& pos) {
    int count = 0;
    for (const auto& lm : MoveList<ALL>(pos))
    {
        if (!pos.legal(lm))
            continue;
        if (pos.see_ge(lm, -50))
            ++count;
    }
    return count;
}

}  // namespace

int material_of(const Position& pos, Color c) {
    return pos.count<PAWN>(c) * SacrificePawnValue
         + pos.count<KNIGHT>(c) * SacrificeKnightValue
         + pos.count<BISHOP>(c) * SacrificeBishopValue
         + pos.count<ROOK>(c) * SacrificeRookValue
         + pos.count<QUEEN>(c) * SacrificeQueenValue;
}

int material_balance(const Position& pos, Color perspective) {
    return material_of(pos, perspective) - material_of(pos, ~perspective);
}

int enemy_king_escape_squares(const Position& pos, Color attacker) {
    Square   ksq      = pos.square<KING>(~attacker);
    Bitboard emptyAdj = Attacks::attacks_bb(KING, ksq, 0) & ~pos.pieces();
    int      escape   = 0;
    while (emptyAdj)
    {
        Square es = pop_lsb(emptyAdj);
        if (!is_attacked_by(pos, es, attacker))
            ++escape;
    }
    return escape;
}

int evaluate_attack_setup(const Position& pos, Color attacker) {
    int esc   = 8;
    int score = evaluate_king_attack(pos, attacker, esc);

    // Development lead: minor pieces developed off back rank
    Bitboard backRank = (attacker == WHITE) ? Rank1BB : Rank8BB;
    int      developed =
      popcount((pos.pieces(attacker, KNIGHT) | pos.pieces(attacker, BISHOP)) & ~backRank);
    score += developed * 18;

    // Rooks on 7th rank or open files
    Bitboard seventhRank = (attacker == WHITE) ? Rank7BB : Rank2BB;
    score += popcount(pos.pieces(attacker, ROOK) & seventhRank) * 42;

    // Pawn storm toward defender's king side
    Square   ksq      = pos.square<KING>(~attacker);
    File     kf       = file_of(ksq);
    Bitboard stormZone = 0;
    for (int df = -1; df <= 1; ++df)
    {
        int f = int(kf) + df;
        if (f >= FILE_A && f <= FILE_H)
            stormZone |= file_bb(File(f));
    }
    Bitboard advancedRanks = (attacker == WHITE) ? (Rank5BB | Rank6BB | Rank7BB)
                                                 : (Rank4BB | Rank3BB | Rank2BB);
    score += popcount(pos.pieces(attacker, PAWN) & stormZone & advancedRanks) * 28;

    // Piece mobility and pressure on defender pieces near the king (defender removal / double threats)
    Bitboard occ       = pos.pieces();
    Bitboard ownPcs    = pos.pieces(attacker);
    Bitboard oppDefPcs = pos.pieces(~attacker) & ~pos.pieces(~attacker, KING) & stormZone;
    for (PieceType pt : {KNIGHT, BISHOP, ROOK, QUEEN})
    {
        Bitboard bb = pos.pieces(attacker, pt);
        while (bb)
        {
            Square   s   = pop_lsb(bb);
            Bitboard atk = Attacks::attacks_bb(pt, s, occ);
            score += popcount(atk & ~ownPcs) * 2;
            score += popcount(atk & oppDefPcs) * 14;
        }
    }

    return score;
}

Mode parse_mode(const std::string& name) {
    std::string n = to_lower_copy(name);
    n.erase(std::remove_if(n.begin(), n.end(),
                           [](unsigned char c) { return c == ' ' || c == '_' || c == '-'; }),
            n.end());

    if (n == "normal")
        return Mode::Normal;
    if (n == "tal")
        return Mode::Tal;
    if (n == "aggressive")
        return Mode::Aggressive;
    if (n == "chaos")
        return Mode::Chaos;
    if (n == "maximumsacrifice" || n == "maxsacrifice" || n == "maximum")
        return Mode::MaximumSacrifice;
    if (n == "balanced")
        return Mode::Balanced;
    if (n == "spectacular")
        return Mode::Spectacular;
    if (n == "analysis")
        return Mode::Analysis;
    if (n == "experimental")
        return Mode::Experimental;
    return Mode::Balanced;
}

const char* mode_to_string(Mode m) {
    switch (m)
    {
    case Mode::Normal:
        return "Normal";
    case Mode::Tal:
        return "Tal";
    case Mode::Aggressive:
        return "Aggressive";
    case Mode::Chaos:
        return "Chaos";
    case Mode::MaximumSacrifice:
        return "MaximumSacrifice";
    case Mode::Balanced:
        return "Balanced";
    case Mode::Spectacular:
        return "Spectacular";
    case Mode::Experimental:
        return "Experimental";
    case Mode::Analysis :
        return "Analysis";
    }
    return "Balanced";
}

const char* risk_category_to_string(RiskCategory rc) {
    switch (rc)
    {
    case RiskCategory::None:
        return "none";
    case RiskCategory::SoundSafe:
        return "sound_safe";
    case RiskCategory::SoundRisky:
        return "sound_risky";
    case RiskCategory::Speculative:
        return "speculative";
    case RiskCategory::Unsound:
        return "unsound";
    }
    return "none";
}

const char* sac_class_to_string(SacClass sc) {
    switch (sc)
    {
    case SacClass::None:
        return "none";
    case SacClass::Sound:
        return "sound";
    case SacClass::Forced:
        return "forced";
    case SacClass::RiskyDefensible:
        return "risky_defensible";
    case SacClass::Speculative:
        return "speculative";
    case SacClass::Unsound:
        return "unsound";
    case SacClass::Desperado:
        return "desperado";
    }
    return "none";
}

namespace {
// Coarse result class of a normalized score: +1 winning, 0 balanced, -1 losing.
inline int result_class(int cp) { return cp >= 150 ? 1 : cp <= -150 ? -1 : 0; }
}  // namespace

SacClass classify_sacrifice(int  bestCp,
                            int  candCp,
                            int  altCp,
                            int  wdlDrop,
                            bool stable,
                            int  soundLossTol,
                            int  riskyLossTol,
                            int  wdlTol) {
    const int lossCp = std::max(0, bestCp - candCp);

    // Already lost: a last-chance sacrifice is acceptable only if it does not make things worse.
    if (bestCp <= -300)
        return (candCp >= bestCp - 30 && wdlDrop <= 20) ? SacClass::Desperado : SacClass::Unsound;

    const bool sameResult = result_class(candCp) >= result_class(bestCp);

    if (lossCp <= soundLossTol && wdlDrop <= soundLossTol && sameResult)
    {
        if (!stable)
            return SacClass::Speculative;
        // "Only move": every non-sacrificial alternative is clearly worse.
        if (altCp > -30000 && candCp - altCp >= 100)
            return SacClass::Forced;
        return SacClass::Sound;
    }

    // Changing the result class (win -> draw, draw -> loss) is never acceptable.
    if (!sameResult)
        return SacClass::Unsound;

    if (lossCp <= riskyLossTol && wdlDrop <= wdlTol && stable)
        return SacClass::RiskyDefensible;

    if (lossCp <= 120 && candCp >= -150)
        return SacClass::Speculative;

    return SacClass::Unsound;
}

bool mode_allows_override(const Config& cfg, SacClass sc, int bestCp, int lossCp, int wdlDrop) {
    // Above 120 cp MaximumSacrifice also plays unsound offers; the caller bounds their cost.
    if (cfg.active() && cfg.mode == Mode::MaximumSacrifice && sc == SacClass::Unsound
        && cfg.maxSacLoss > 120)
        return true;
    if (!cfg.active() || cfg.mode == Mode::Analysis || sc == SacClass::None || sc == SacClass::Unsound)
        return false;
    if (cfg.allows_losing())
        return true;

    // In a lost position only a non-worsening desperado sacrifice may replace the best move.
    if (sc == SacClass::Desperado)
        return cfg.mode != Mode::Balanced || lossCp <= 10;

    switch (cfg.mode)
    {
    case Mode::Normal:
    case Mode::Analysis:
        return false;
    case Mode::Balanced:
        return (sc == SacClass::Sound || sc == SacClass::Forced) && lossCp <= 8 && wdlDrop <= 8;
    case Mode::Tal:
    case Mode::Aggressive:
    case Mode::Chaos:
        // Legacy modes keep their own loss caps (applied by the caller) but never play
        // speculative sacrifices in winning positions.
        return sc != SacClass::Speculative || bestCp < 150;
    case Mode::MaximumSacrifice:
        // Speculative offers are wanted here; the caller bounds them by maxSacLoss.
        return sc != SacClass::Speculative || cfg.maxSacLoss > cfg.riskyLossTol;
    case Mode::Spectacular:
        return (sc == SacClass::Sound || sc == SacClass::Forced
                || (sc == SacClass::RiskyDefensible && lossCp <= 35));
    case Mode::Experimental:
        return sc != SacClass::Speculative || (bestCp >= -50 && bestCp < 150 && lossCp <= 60);
    }
    return false;
}

int Config::target_root_candidates() const {
    if (!active())
        return 1;
    switch (mode)
    {
    case Mode::Normal:
        return 1;
    case Mode::Tal:
        return 5;
    case Mode::Aggressive:
        return 6;
    case Mode::Chaos:
        return 7;
    // 2.0: MultiPV 10-12 (1.x) split the search so much that the mode lost every
    // quick-test game against Stockfish; fewer root lines keep it deep enough.
    case Mode::MaximumSacrifice:
        return 4;
    case Mode::Balanced:
        return 2;
    case Mode::Spectacular:
        return 5;
    case Mode::Experimental:
        return 8;
    case Mode::Analysis:
        return 1;
    }
    return 1;
}

int Config::mate_tolerance_plies() const {
    if (!active())
        return 0;
    switch (mode)
    {
    case Mode::Normal:
        return 0;
    case Mode::Tal:
        return 2;
    case Mode::Aggressive:
        return 4;
    case Mode::Chaos:
        return 6;
    case Mode::MaximumSacrifice:
        return 8;  // 1.x used 24 plies; 2.0 caps it so a sacrificial mate never delays mate much
    case Mode::Balanced:
        return 0;
    case Mode::Spectacular:
        return 10;
    case Mode::Experimental:
        return 16;
    case Mode::Analysis:
        return 0;
    }
    return 0;
}

int Config::effective_max_eval_loss(Value bestObjScore) const {
    if (!active())
        return 0;
    if (max_style())
        return allowLosingSacrifices ? 30000 : std::min(maxEvalLoss, 140);

    int modeCap = 0;
    switch (mode)
    {
    case Mode::Normal:
        modeCap = 0;
        break;
    case Mode::Tal:
        modeCap = 45;
        break;
    case Mode::Aggressive:
        modeCap = 120;
        break;
    case Mode::Chaos:
        modeCap = 220;
        break;
    case Mode::MaximumSacrifice:
    case Mode::Spectacular:
    case Mode::Experimental:
        modeCap = 140;
        break;
    case Mode::Balanced:
        modeCap = 8;
        break;
    case Mode::Analysis:
        modeCap = 0;
        break;
    }

    int cap = std::min(maxEvalLoss, modeCap);
    if (mode == Mode::Chaos && !is_mate_or_mated(bestObjScore) && bestObjScore > 400)
        cap = std::max(cap, std::min(maxEvalLoss, 300));

    return cap * std::clamp(intensity, 0, 100) / 100;
}

Config Config::from_options(const OptionsMap& options) {
    Config cfg;
    if (options.count("SacrificeMode"))
    {
        const Option& opt = options["SacrificeMode"];
        if (opt == "Normal")
            cfg.mode = Mode::Normal;
        else if (opt == "Tal")
            cfg.mode = Mode::Tal;
        else if (opt == "Aggressive")
            cfg.mode = Mode::Aggressive;
        else if (opt == "Chaos")
            cfg.mode = Mode::Chaos;
        else if (opt == "MaximumSacrifice")
            cfg.mode = Mode::MaximumSacrifice;
        else if (opt == "Balanced")
            cfg.mode = Mode::Balanced;
        else if (opt == "Spectacular")
            cfg.mode = Mode::Spectacular;
        else if (opt == "Experimental")
            cfg.mode = Mode::Experimental;
        else if (opt == "Analysis")
            cfg.mode = Mode::Analysis;
        else
            cfg.mode = Mode::Balanced;
    }
    if (options.count("SacrificeIntensity"))
        cfg.intensity = int(options["SacrificeIntensity"]);
    if (options.count("SacrificeDepth"))
        cfg.depth = int(options["SacrificeDepth"]);
    if (options.count("SacrificeSearchBudget"))
        cfg.searchBudget = int(options["SacrificeSearchBudget"]);
    if (options.count("QueenSacrificeWeight"))
        cfg.queenWeight = int(options["QueenSacrificeWeight"]);
    if (options.count("RookSacrificeWeight"))
        cfg.rookWeight = int(options["RookSacrificeWeight"]);
    if (options.count("MinorPieceSacrificeWeight"))
        cfg.minorWeight = int(options["MinorPieceSacrificeWeight"]);
    if (options.count("PawnSacrificeWeight"))
        cfg.pawnWeight = int(options["PawnSacrificeWeight"]);
    if (options.count("KingAttackWeight"))
        cfg.kingAttackWeight = int(options["KingAttackWeight"]);
    if (options.count("MaximumEvaluationLoss"))
        cfg.maxEvalLoss = int(options["MaximumEvaluationLoss"]);
    if (options.count("SetupScoreWeight"))
        cfg.setupWeight = int(options["SetupScoreWeight"]);
    if (options.count("RiskySacrificeWeight"))
        cfg.riskyWeight = int(options["RiskySacrificeWeight"]);
    if (options.count("MultiSacrificeBonus"))
        cfg.multiSacBonus = int(options["MultiSacrificeBonus"]);
    if (options.count("BrilliantCandidateWeight"))
        cfg.brilliantWeight = int(options["BrilliantCandidateWeight"]);
    if (options.count("AllowLosingSacrifices"))
        cfg.allowLosingSacrifices = bool(int(options["AllowLosingSacrifices"]));
    if (options.count("SacrificeStrategy"))
    {
        const Option& opt = options["SacrificeStrategy"];
        if (opt == "Static")
            cfg.strategy = Strategy::Static;
        else if (opt == "Dynamic")
            cfg.strategy = Strategy::Dynamic;
        else if (opt == "Forcing")
            cfg.strategy = Strategy::Forcing;
        else if (opt == "Compensation")
            cfg.strategy = Strategy::Compensation;
        else if (opt == "Adaptive")
            cfg.strategy = Strategy::Adaptive;
        else if (opt == "WdlRisk")
            cfg.strategy = Strategy::WdlRisk;
        else
            cfg.strategy = Strategy::Hybrid;
    }
    auto read = [&](const char* name, int& field) {
        if (options.count(name))
            field = int(options[name]);
    };
    read("VerifyCandidates", cfg.verifyCandidates);
    read("VerifyDepthBonus", cfg.verifyDepthBonus);
    read("VerifyNodePercent", cfg.verifyNodePercent);
    read("MainSearchPercent", cfg.mainSearchPercent);
    read("SoundLossTolerance", cfg.soundLossTol);
    read("RiskyLossTolerance", cfg.riskyLossTol);
    read("MaxSacLossLimit", cfg.maxSacLoss);
    read("WdlTolerance", cfg.wdlTol);
    read("ForcingPriority", cfg.forcingPriority);
    read("CompensationWeight", cfg.compensationWeight);
    read("MaterialLimit", cfg.materialLimit);
    return cfg;
}

int phase_wdl_tolerance(const Position& pos, const Config& cfg) {
    // In simplified positions a given expected-score loss is much harder to win back.
    const int npm = int(pos.non_pawn_material(WHITE) + pos.non_pawn_material(BLACK));
    const int mg  = int(2 * (QueenValue + 2 * RookValue + 2 * BishopValue + 2 * KnightValue));
    if (npm < mg / 4)
        return cfg.wdlTol / 2;
    if (npm < mg / 2)
        return cfg.wdlTol * 3 / 4;
    return cfg.wdlTol;
}

std::vector<Candidate> plan_candidates(const Position& pos, const Config& cfg) {
    std::vector<Candidate> found;
    if (!cfg.staged())
        return found;

    Position scratch;
    (void) scratch.set(pos.fen(), pos.is_chess960());
    const Color us           = pos.side_to_move();
    const bool  byComp       = cfg.strategy == Strategy::Compensation
                           || cfg.strategy == Strategy::Hybrid;
    int         baseEsc      = 0;
    const int   baseSetup    = evaluate_attack_setup(pos, us);
    const int   baseAttack   = evaluate_king_attack(pos, us, baseEsc);
    int         forcingMoves = 0;

    for (const Move m : MoveList<ALL>(pos))
    {
        if (!pos.legal(m))
            continue;
        const bool check   = pos.gives_check(m);
        const bool capture = pos.capture(m);
        forcingMoves += check || capture;

        int potential = root_sacrifice_potential(pos, m);
        if (potential < SacrificePawnValue)
            continue;
        if (piece_value(type_of(pos.moved_piece(m))) > cfg.materialLimit)
            continue;
        if (cfg.strategy == Strategy::Forcing && !check && !capture && !cfg.is_max_sac())
            continue;

        if (check && potential >= 1800)
            potential += 1800 * (cfg.forcingPriority - 100) / 100;

        if (byComp)
        {
            scratch.do_move(m);
            int esc    = 0;
            int attack = evaluate_king_attack(scratch, us, esc) - baseAttack;
            int setup  = evaluate_attack_setup(scratch, us) - baseSetup;
            scratch.undo_move(m);
            potential += std::max(0, attack + setup) * cfg.compensationWeight / 25;
        }

        found.push_back({m, check || capture, potential});
    }

    std::stable_sort(found.begin(), found.end(),
                     [](const Candidate& a, const Candidate& b) { return a.priority > b.priority; });

    // One slot per moving piece first: otherwise several hopeless captures by the queen can take
    // every slot and the sound sacrifice by another piece is never verified.
    bool used[SQUARE_NB] = {};
    std::stable_partition(found.begin(), found.end(), [&](const Candidate& c) {
        return !std::exchange(used[c.move.from_sq()], true);
    });

    // MaximumSacrifice plans every offer; the search screens them and verifies the cheapest.
    size_t limit = cfg.is_max_sac() ? 16 : size_t(std::clamp(cfg.verifyCandidates, 1, 16));
    // Adaptive: tactically loaded positions get a wider verification set.
    if ((cfg.strategy == Strategy::Adaptive || cfg.strategy == Strategy::Hybrid)
        && forcingMoves >= 8)
        limit += limit / 2;
    if (found.size() > limit)
        found.resize(limit);
    return found;
}

int dynamic_multipv(const Position& pos, const Config& cfg) {
    int forcing = 0;
    for (Move m : enumerate_root_sacrifice_candidates(pos, 16))
        forcing += pos.gives_check(m) || pos.capture(m);
    if (cfg.mode == Mode::Balanced)
        return forcing ? 2 : 1;
    return std::clamp(1 + forcing, 2, cfg.verifyCandidates + 1);
}

std::string format_objective_score(Value v, const Position& pos) {
    if (v == -VALUE_INFINITE || v == VALUE_INFINITE)
        return "cp 0";
    if (is_mate(v))
        return "mate " + std::to_string((VALUE_MATE - v + 1) / 2);
    if (is_mated(v))
        return "mate -" + std::to_string((VALUE_MATE + v + 1) / 2);

    Score sc(v, pos);
    if (sc.is<Score::InternalUnits>())
        return "cp " + std::to_string(sc.get<Score::InternalUnits>().value);
    if (sc.is<Score::Tablebase>())
    {
        auto tb = sc.get<Score::Tablebase>();
        return std::string(tb.win ? "cp " : "cp -") + std::to_string(10000 - tb.plies);
    }
    return "cp " + std::to_string(int(v));
}

bool is_sacrifice_candidate(const Position& pos, Move move, bool givesCheck, bool capture) {
    Piece     moved = pos.moved_piece(move);
    PieceType mpt   = type_of(moved);
    if (mpt == KING)
        return false;

    if (capture || givesCheck)
        return !pos.see_ge(move, 0);

    Square to  = move.to_sq();
    Color  us  = pos.side_to_move();
    int    att = cheapest_attacker_value(pos, to, ~us);
    if (att > 0)
    {
        int mv = piece_value(mpt);
        if (att < mv)
            return true;
        if (mpt != PAWN && !(pos.attackers_to(to) & (pos.pieces(us) ^ square_bb(move.from_sq()))))
            return true;
    }

    return false;
}

int root_sacrifice_potential(const Position& pos, Move move) {
    Piece     moved = pos.moved_piece(move);
    PieceType mpt   = type_of(moved);
    if (mpt == KING)
        return 0;

    bool   givesCheck = pos.gives_check(move);
    bool   capture    = pos.capture(move);
    Color  us         = pos.side_to_move();
    Square to         = move.to_sq();
    Square oppKing    = pos.square<KING>(~us);
    int    dist       = std::max(std::abs(int(file_of(to)) - int(file_of(oppKing))),
                                 std::abs(int(rank_of(to)) - int(rank_of(oppKing))));

    int pot = 0;

    if ((capture || givesCheck) && !pos.see_ge(move, 0))
    {
        pot += piece_value(mpt);
        if (mpt == QUEEN)
            pot += 900;
        else if (mpt == ROOK)
            pot += 350;
        if (givesCheck)
            pot += 1800;  // forcing (checking) sacrifices get the few root slots first
        if (dist <= 2)
            pot += 220;
        else if (dist <= 3)
            pot += 100;
    }
    else if (!capture)
    {
        int att = cheapest_attacker_value(pos, to, ~us);
        if (att > 0)
        {
            int mv = piece_value(mpt);
            if (att < mv)
                pot += (mv - att) + (mpt == QUEEN ? 500 : (mpt == ROOK ? 180 : 80));
            else if (mpt != PAWN
                     && !(pos.attackers_to(to) & (pos.pieces(us) ^ square_bb(move.from_sq()))))
                pot += mv / 2 + (mpt == QUEEN ? 350 : 60);

            if (givesCheck)
                pot += 200;
            if (dist <= 2)
                pot += 150;
        }
    }

    return pot;
}

std::vector<Move> enumerate_root_sacrifice_candidates(const Position& pos, size_t maxCount) {
    std::vector<std::pair<int, Move>> scored;
    for (const auto& m : MoveList<ALL>(pos))
    {
        if (!pos.legal(m))
            continue;
        int p = root_sacrifice_potential(pos, m);
        if (p >= SacrificePawnValue)
            scored.push_back({p, m});
    }

    std::sort(scored.begin(), scored.end(),
              [](const auto& a, const auto& b) { return a.first > b.first; });

    std::vector<Move> out;
    out.reserve(std::min(maxCount, scored.size()));
    for (size_t i = 0; i < scored.size() && i < maxCount; ++i)
        out.push_back(scored[i].second);
    return out;
}

Analysis analyze_pv_inplace(Position&                 pos,
                            const std::vector<Move>&  pv,
                            Value                     objectiveScore,
                            Value                     bestObjectiveScore,
                            const std::array<int, 3>& bestWdl,
                            const Config&             cfg) {
    Analysis a;
    a.objScoreStr = format_objective_score(objectiveScore, pos);

    auto candWdl = compute_wdl(objectiveScore, pos);
    a.wdlWin     = candWdl[0];
    a.wdlDraw    = candWdl[1];
    a.wdlLoss    = candWdl[2];
    a.wdlDrop    = std::max(0, expected_wdl_permille(bestWdl) - expected_wdl_permille(candWdl));

    if (is_mate(objectiveScore))
    {
        a.mateDistance = (VALUE_MATE - objectiveScore + 1) / 2;
        a.flags |= SAC_MATE_CHAIN;
    }
    else if (is_mated(objectiveScore))
    {
        a.mateDistance = -((VALUE_MATE + objectiveScore + 1) / 2);
    }

    int objCp  = to_approx_cp(objectiveScore, pos);
    int bestCp = to_approx_cp(bestObjectiveScore, pos);
    a.evalLossCp = std::max(0, bestCp - objCp);

    if (is_mate(objectiveScore))
        a.riskLevel = "low";
    else if (is_mated(objectiveScore) || a.wdlDrop >= 150 || (bestCp >= 0 && objCp <= -180))
        a.riskLevel = "extreme";
    else if (a.evalLossCp <= 30 && a.wdlDrop <= 35)
        a.riskLevel = "low";
    else if (a.evalLossCp <= 75 && a.wdlDrop <= 85)
        a.riskLevel = "medium";
    else if (a.evalLossCp <= 150)
        a.riskLevel = "high";
    else
        a.riskLevel = "extreme";

    if (pv.empty())
    {
        a.defenseStatus    = "none";
        a.chainDescription = "none";
        a.reason           = "no_moves";
        return a;
    }

    const bool isMaxSac       = cfg.max_style();
    const int  horizon        = cfg.effective_horizon();
    Color      rootSide       = pos.side_to_move();
    int        rootMaterial   = material_balance(pos, rootSide);
    int        maxDeficit     = 0;
    int        prevDeficit    = 0;
    int        currentConsec  = 0;
    int        weightedSac    = 0;
    int        kingAtkPeak    = 0;
    int        minEscape      = 8;
    int        maxOfferPly0   = 0;
    bool       ply0IsKing     = false;
    bool       ply0WasCand    = false;
    bool       ply0WasForcing = false;
    int        ply0ImmDeficit = 0;
    PieceType  ply0LostType   = NO_PIECE_TYPE;

    int               maxPlies = std::min<int>(int(pv.size()), std::max(2, horizon));
    std::vector<Move> playedStack;
    playedStack.reserve(maxPlies);
    std::vector<Square> ply0OfferedSquares;

    for (int ply = 0; ply < maxPlies; ++ply)
    {
        Move m = pv[ply];
        if (!pos.legal(m))
            break;

        a.depthReached = ply + 1;

        Color mover      = pos.side_to_move();
        bool  isCapture  = pos.capture(m);
        bool  givesCheck = pos.gives_check(m);
        Piece movedPc    = pos.moved_piece(m);
        Piece capPc      = pos.piece_on(m.to_sq());

        if (ply == 0)
        {
            ply0IsKing     = (type_of(movedPc) == KING);
            ply0WasForcing = (isCapture || givesCheck);
            if (!ply0IsKing && is_sacrifice_candidate(pos, m, givesCheck, isCapture))
            {
                ply0WasCand = true;
                ply0OfferedSquares.push_back(m.to_sq());
                if (!isCapture && !givesCheck)
                {
                    int attVal   = cheapest_attacker_value(pos, m.to_sq(), ~rootSide);
                    int mvVal    = piece_value(type_of(movedPc));
                    maxOfferPly0 = std::max(maxOfferPly0, attVal > 0 ? std::max(0, mvVal - attVal) : 0);
                }
            }
        }
        else if (ply == 1)
        {
            a.defenseOptions = count_strong_defenses(pos);
            a.bestDefense    = UCIEngine::move(m, pos.is_chess960());
            if (isCapture && (color_of(capPc) == rootSide))
            {
                a.defenseStatus = "accepted";
            }
            else if (!ply0OfferedSquares.empty())
            {
                bool couldCapture = false;
                for (const auto& lm : MoveList<ALL>(pos))
                {
                    if (pos.legal(lm) && pos.capture(lm)
                        && std::find(ply0OfferedSquares.begin(), ply0OfferedSquares.end(),
                                     lm.to_sq())
                             != ply0OfferedSquares.end())
                    {
                        couldCapture = true;
                        break;
                    }
                }
                if (couldCapture)
                {
                    a.defenseStatus = "declined";
                    a.flags |= SAC_DECLINED;
                }
                else
                    a.defenseStatus = "forced";
            }
            else
            {
                a.defenseStatus = isCapture ? "accepted" : "quiet_defense";
            }
        }

        bool isQuietOffer = (mover == rootSide && !isCapture && !givesCheck);

        pos.do_move(m);
        playedStack.push_back(m);

        if (ply == 0 && mover == rootSide)
        {
            a.setupScore = evaluate_attack_setup(pos, rootSide) * cfg.setupWeight / 100;
            if (!ply0IsKing)
            {
                int qOffer = quiet_offered_piece_value(pos, rootSide, m);
                if (qOffer >= SacrificePawnValue)
                {
                    maxOfferPly0 = std::max(maxOfferPly0, qOffer);
                    if (isQuietOffer)
                    {
                        a.quietOffers++;
                        a.flags |= SAC_QUIET;
                        ply0WasCand = true;
                        ply0OfferedSquares.push_back(m.to_sq());
                    }
                }
            }
        }
        else if (isQuietOffer && mover == rootSide && ply >= 2)
        {
            int qOffer = quiet_offered_piece_value(pos, rootSide, m);
            if (qOffer >= SacrificeKnightValue)
            {
                a.quietOffers++;
                a.flags |= SAC_QUIET;
            }
        }

        if (mover == rootSide)
        {
            int esc = 8;
            int ka  = evaluate_king_attack(pos, rootSide, esc);
            if (givesCheck)
                ka += isMaxSac ? 75 : 45;
            kingAtkPeak = std::max(kingAtkPeak, ka);
            minEscape   = std::min(minEscape, esc);
        }

        int curBalance = material_balance(pos, rootSide);
        int deficit    = rootMaterial - curBalance;

        if (mover == ~rootSide && isCapture && deficit > maxDeficit && deficit >= SacrificePawnValue)
        {
            int  prevBalance             = rootMaterial - prevDeficit;
            bool immediateEqualRecapture = false;
            if (ply + 1 < maxPlies && pos.legal(pv[ply + 1]))
            {
                Move nextM = pv[ply + 1];
                if (pos.capture(nextM))
                {
                    Piece recPc  = pos.piece_on(nextM.to_sq());
                    int   recVal = (recPc != NO_PIECE) ? piece_value(type_of(recPc)) : 0;
                    // Exclude ordinary equal trades regardless of prior material balance
                    if (curBalance + recVal >= prevBalance - 30)
                        immediateEqualRecapture = true;
                }
            }

            if (!immediateEqualRecapture)
            {
                int       delta    = deficit - maxDeficit;
                PieceType lostType = (capPc != NO_PIECE) ? type_of(capPc) : PAWN;

                if (ply <= 3 && !ply0IsKing && (ply == 1 || ply0WasCand || ply0WasForcing))
                {
                    if (deficit > ply0ImmDeficit)
                    {
                        ply0ImmDeficit = deficit;
                        ply0LostType   = lostType;
                    }
                }

                bool allowChainCredit = !isMaxSac
                                     || (!ply0IsKing
                                         && (ply0WasCand || ply0ImmDeficit >= SacrificePawnValue
                                             || is_mate(objectiveScore)));

                if (allowChainCredit)
                {
                    if (delta >= 750 || (lostType == QUEEN && delta >= 350))
                    {
                        a.flags |= SAC_QUEEN;
                        a.queenSacs++;
                    }
                    else if (lostType == ROOK && delta >= 350)
                    {
                        a.flags |= SAC_ROOK;
                        a.rookSacs++;
                    }
                    else if (lostType == ROOK && delta >= 150)
                    {
                        a.flags |= SAC_EXCHANGE;
                        a.exchangeSacs++;
                    }
                    else if (delta >= 250 || lostType == KNIGHT || lostType == BISHOP)
                    {
                        a.flags |= SAC_MINOR;
                        a.minorSacs++;
                    }
                    else if (delta >= SacrificePawnValue)
                    {
                        a.flags |= SAC_PAWN;
                        a.pawnSacs++;
                    }

                    int mult = piece_weight_multiplier(lostType, cfg);
                    weightedSac += delta * mult / 100;
                    a.sacrificeEvents++;

                    if (deficit > prevDeficit)
                    {
                        currentConsec++;
                        a.consecutiveEvents = std::max(a.consecutiveEvents, currentConsec);
                    }
                }

                maxDeficit = deficit;
            }
        }
        else if (mover == ~rootSide)
        {
            currentConsec = 0;
        }

        prevDeficit = deficit;
    }

    int endBalance = material_balance(pos, rootSide) - rootMaterial;

    for (int i = int(playedStack.size()) - 1; i >= 0; --i)
        pos.undo_move(playedStack[i]);

    if (!ply0IsKing)
    {
        if (ply0ImmDeficit >= SacrificePawnValue && (ply0WasCand || ply0ImmDeficit >= 150))
        {
            a.isPlayedSacrifice = true;
            a.playedMaterial    = ply0ImmDeficit;
            a.playedSacType     = classify_type_name(ply0ImmDeficit, ply0LostType);
        }
        else if (ply0WasCand && (a.flags & SAC_DECLINED) && maxOfferPly0 >= SacrificePawnValue)
        {
            a.isPlayedSacrifice = true;
            a.playedMaterial    = maxOfferPly0;
            a.playedSacType     = classify_type_name(maxOfferPly0, NO_PIECE_TYPE);
            weightedSac += maxOfferPly0 * (isMaxSac ? 80 : 60) / 100;
            a.sacrificeEvents = std::max(a.sacrificeEvents, 1);
            if (maxOfferPly0 >= 750)
            {
                a.flags |= SAC_QUEEN;
                a.queenSacs++;
            }
            else if (maxOfferPly0 >= 400)
            {
                a.flags |= SAC_ROOK;
                a.rookSacs++;
            }
            else if (maxOfferPly0 >= 250)
            {
                a.flags |= SAC_MINOR;
                a.minorSacs++;
            }
            else
            {
                a.flags |= SAC_PAWN;
                a.pawnSacs++;
            }
        }
    }

    a.netMaterialEnd     = endBalance;
    a.rawMaterialLoss    = (isMaxSac && !a.isPlayedSacrifice && !is_mate(objectiveScore)) ? 0 : maxDeficit;
    a.recoveredMaterial  = std::max(0, a.rawMaterialLoss + endBalance);
    a.kingAttackScore    = kingAtkPeak * cfg.kingAttackWeight / 100;
    a.enemyEscapeSquares = minEscape;
    a.complexityScore =
      a.kingAttackScore + a.defenseOptions * 15 + a.sacrificeEvents * 80 + (8 - minEscape) * 20;

    if (a.sacrificeEvents >= 4)
        a.flags |= SAC_MEGA | SAC_TRIPLE;
    else if (a.sacrificeEvents >= 3)
        a.flags |= SAC_TRIPLE;
    else if (a.sacrificeEvents >= 2)
        a.flags |= SAC_DOUBLE;

    if (a.consecutiveEvents >= 2)
        a.flags |= SAC_CONSECUTIVE;

    if (a.rawMaterialLoss >= SacrificePawnValue && endBalance <= -SacrificePawnValue && !is_mate(objectiveScore))
        a.flags |= SAC_POSITIONAL;

    if (a.isPlayedSacrifice || (is_mate(objectiveScore) && a.rawMaterialLoss >= SacrificePawnValue))
    {
        if (is_mate(objectiveScore))
            a.sacKind = "mate_chain";
        else if (a.flags & SAC_DECLINED)
            a.sacKind = "declined";
        else if (endBalance <= -SacrificePawnValue)
            a.sacKind = "permanent";
        else
            a.sacKind = "temporary";
    }

    bool hasRealSacMaterial = isMaxSac
                                ? (a.isPlayedSacrifice || (is_mate(objectiveScore) && a.rawMaterialLoss >= SacrificePawnValue))
                                : ((maxDeficit >= SacrificePawnValue)
                                   || ((a.flags & SAC_DECLINED) && maxOfferPly0 >= SacrificePawnValue));

    bool losingBadly = is_mated(objectiveScore) || (bestCp >= -50 && objCp <= -200);

    if (hasRealSacMaterial && is_mated(objectiveScore) && a.kingAttackScore < 100
        && a.recoveredMaterial == 0)
        a.isAimless = true;
    else if (hasRealSacMaterial && objCp <= bestCp - 250 && a.kingAttackScore < 80
             && a.recoveredMaterial == 0 && !(a.flags & (SAC_MATE_CHAIN | SAC_DECLINED)))
        a.isAimless = true;

    if (hasRealSacMaterial)
    {
        if (a.isAimless)
        {
            a.isBlunder          = true;
            a.isGenuineSacrifice = false;
        }
        else if (losingBadly && !cfg.allows_losing())
        {
            a.isBlunder          = true;
            a.isGenuineSacrifice = false;
        }
        else
        {
            a.isGenuineSacrifice = true;
            if (bestCp < -50 && objCp >= bestCp - 45)
                a.flags |= (a.kingAttackScore >= 80 ? SAC_COUNTERPLAY : SAC_DEFENSIVE);
        }
    }

    // 4-Category Risk Classification (Section 4)
    if (a.isGenuineSacrifice)
    {
        if (is_mate(objectiveScore) || (a.evalLossCp <= 30 && a.wdlDrop <= 35 && a.rawMaterialLoss < 350 && objCp >= -40))
            a.riskCategory = RiskCategory::SoundSafe;
        else if (a.evalLossCp <= 65 && a.wdlDrop <= 75 && objCp >= -75)
            a.riskCategory = RiskCategory::SoundRisky;
        else if (a.evalLossCp <= 130 && objCp >= -150)
            a.riskCategory = RiskCategory::Speculative;
        else
            a.riskCategory = RiskCategory::Unsound;
    }
    else if (a.isBlunder)
    {
        a.riskCategory = RiskCategory::Unsound;
    }

    // External Brilliant-Candidate Criteria (Chess.com Article 8572705 approximation)
    // - Good piece sacrifice (>= 250 cp offered at root)
    // - Best or nearly the best objective move (evalLoss <= 25 cp, wdlDrop <= 25)
    // - Not in a bad position after move (objCp >= -35 or forced mate)
    // - Not already trivially crushing without it (bestCp <= 450)
    if (a.isGenuineSacrifice && a.isPlayedSacrifice && a.playedMaterial >= 250
        && a.evalLossCp <= 25 && a.wdlDrop <= 25 && (objCp >= -35 || is_mate(objectiveScore))
        && (bestCp <= 450 || is_mate(objectiveScore)))
    {
        a.isBrilliantCandidate = true;
    }

    int score = 0;
    if (a.isGenuineSacrifice)
    {
        score = weightedSac;
        if (isMaxSac)
        {
            int multiMult = cfg.multiSacBonus;
            if (a.flags & SAC_QUEEN)
                score += 1100 * cfg.queenWeight / 100;
            if (a.flags & SAC_ROOK)
                score += 480 * cfg.rookWeight / 100 * std::max(1, a.rookSacs);
            if (a.flags & SAC_EXCHANGE)
                score += 220 * cfg.rookWeight / 100;
            if (a.flags & SAC_QUIET)
                score += 260;
            if (a.flags & SAC_MEGA)
                score += 1400 * multiMult / 100;
            else if (a.flags & SAC_TRIPLE)
                score += 850 * multiMult / 100;
            else if (a.flags & SAC_DOUBLE)
                score += 420 * multiMult / 100;
            if (a.flags & SAC_CONSECUTIVE)
                score += 320 * multiMult / 100;
            if (a.flags & SAC_POSITIONAL)
                score += 200;
            if (a.flags & SAC_DECLINED)
                score += 120;
            if (a.flags & (SAC_COUNTERPLAY | SAC_DEFENSIVE))
                score += 300;
            if (a.flags & SAC_MATE_CHAIN)
                score += 1200 + 600 * a.sacrificeEvents;
            if (a.riskCategory == RiskCategory::SoundRisky)
                score += 220 * cfg.riskyWeight / 100;
            if (a.isBrilliantCandidate)
                score += 900 * cfg.brilliantWeight / 100 + (a.sacrificeEvents >= 2 ? 500 : 0);
            score += a.kingAttackScore * 3 / 2;
        }
        else
        {
            if (a.flags & SAC_QUEEN)
                score += 350 * cfg.queenWeight / 100;
            if (a.flags & SAC_ROOK)
                score += 180 * cfg.rookWeight / 100;
            if (a.flags & SAC_EXCHANGE)
                score += 90 * cfg.rookWeight / 100;
            if (a.flags & SAC_QUIET)
                score += 140;
            if (a.flags & SAC_DOUBLE)
                score += 220;
            if (a.flags & SAC_TRIPLE)
                score += 420;
            if (a.flags & SAC_CONSECUTIVE)
                score += 160;
            if (a.flags & SAC_POSITIONAL)
                score += 100;
            if (a.flags & SAC_DECLINED)
                score += 60;
            if (a.flags & SAC_MATE_CHAIN)
                score += 500;
            score += a.kingAttackScore;
        }
    }

    a.sacrificeScore   = score * std::clamp(cfg.intensity, 0, 100) / 100;
    a.utilityScore     = a.sacrificeScore - 12 * a.evalLossCp - 8 * a.wdlDrop;
    a.chainDescription = build_chain_description(a.flags, a.sacrificeEvents, a.rawMaterialLoss);

    if (a.isGenuineSacrifice && (a.flags & SAC_MATE_CHAIN))
        a.reason = "sacrificial_mate_chain";
    else if (a.isBrilliantCandidate)
        a.reason = "brilliant_candidate_sacrifice";
    else if (a.isGenuineSacrifice && (a.flags & SAC_COUNTERPLAY))
        a.reason = "counterplay_sacrifice";
    else if (a.isGenuineSacrifice && (a.flags & SAC_DEFENSIVE))
        a.reason = "defensive_sacrifice";
    else if (a.isGenuineSacrifice)
        a.reason = "highest_verified_sacrifice";
    else if (a.isAimless)
        a.reason = "rejected_aimless_blunder";
    else if (a.isBlunder)
        a.reason = "rejected_losing_sacrifice";
    else
        a.reason = "objective_best";

    if (a.bestDefense.empty())
        a.defenseStatus = "none";

    return a;
}

Analysis analyze_pv(const Position&          rootPos,
                    const std::vector<Move>& pv,
                    Value                    objectiveScore,
                    Value                    bestObjectiveScore,
                    const Config&            cfg) {
    Position scratch;
    (void) scratch.set(rootPos.fen(), rootPos.is_chess960());
    auto bestWdl = compute_wdl(bestObjectiveScore, scratch);
    return analyze_pv_inplace(scratch, pv, objectiveScore, bestObjectiveScore, bestWdl, cfg);
}

SelectionResult select_best_move(const Position&                      rootPos,
                                 const std::vector<Search::RootMove>& rootMoves,
                                 size_t                               searchedCount,
                                 const Config&                        cfg) {
    SelectionResult result;
    if (rootMoves.empty() || searchedCount == 0)
        return result;

    searchedCount = std::min(searchedCount, rootMoves.size());

    size_t bestObjIdx   = 0;
    Value  bestObjScore = rootMoves[0].score;
    for (size_t i = 1; i < searchedCount; ++i)
    {
        if (rootMoves[i].score != -VALUE_INFINITE && rootMoves[i].score > bestObjScore)
        {
            bestObjScore = rootMoves[i].score;
            bestObjIdx   = i;
        }
    }

    Position scratch;
    (void) scratch.set(rootPos.fen(), rootPos.is_chess960());
    const auto bestWdl = compute_wdl(bestObjScore, scratch);

    auto to_pv = [](const Search::RootMove& rm) {
        std::vector<Move> v;
        v.reserve(rm.pv.size());
        for (Move m : rm.pv)
            v.push_back(m);
        return v;
    };

    // A root score is trusted only if it is exact and did not collapse between iterations.
    auto is_stable = [](const Search::RootMove& rm) {
        return !rm.inexactUpper && !rm.inexactLower && rm.scoreDropAcrossDepths <= 35
            && rm.depthStableCount >= 1;
    };

    const int bestObjCp = to_approx_cp(bestObjScore, scratch);

    // Pass 1: analyse every searched root line once and find the best non-sacrificial alternative.
    std::vector<Analysis> analyses(searchedCount);
    std::vector<bool>     valid(searchedCount, false);
    int                   altCp = -30000;
    for (size_t i = 0; i < searchedCount; ++i)
    {
        const auto& rm = rootMoves[i];
        if (i != bestObjIdx && (rm.score == -VALUE_INFINITE || rm.pv.empty()))
            continue;
        if (i != bestObjIdx && !cfg.active())
            continue;
        Analysis a = analyze_pv_inplace(scratch, to_pv(rm), rm.score, bestObjScore, bestWdl, cfg);
        a.scoreDropAcrossDepths = rm.scoreDropAcrossDepths;
        a.depthStableCount      = rm.depthStableCount;
        if (!a.isPlayedSacrifice)
            altCp = std::max(altCp, to_approx_cp(rm.score, scratch));
        analyses[i] = std::move(a);
        valid[i]    = true;
    }

    // A sacrifice is not Brilliant when a non-sacrificial alternative already wins clearly.
    if (altCp >= 500)
        for (size_t i = 0; i < searchedCount; ++i)
            if (valid[i])
                analyses[i].isBrilliantCandidate = false;

    Analysis bestObjAnalysis = analyses[bestObjIdx];
    if (bestObjAnalysis.isPlayedSacrifice || bestObjAnalysis.isGenuineSacrifice)
    {
        bestObjAnalysis.sacClass =
          is_mate(bestObjScore)
            ? (altCp > -30000 && altCp < 20000 ? SacClass::Forced : SacClass::Sound)
            : classify_sacrifice(bestObjCp, bestObjCp, altCp, 0, is_stable(rootMoves[bestObjIdx]));
        bestObjAnalysis.altGapCp = altCp > -30000 ? bestObjCp - altCp : 0;
        if (bestObjAnalysis.isBrilliantCandidate
            && !(bestObjAnalysis.sacClass == SacClass::Sound
                 || bestObjAnalysis.sacClass == SacClass::Forced))
            bestObjAnalysis.isBrilliantCandidate = false;
    }

    result.selectedIndex      = bestObjIdx;
    result.selectedAnalysis   = bestObjAnalysis;
    result.maxDepthReached    = bestObjAnalysis.depthReached;
    result.candidatesExamined = 1;
    result.candidatesVerified = bestObjAnalysis.isGenuineSacrifice ? 1 : 0;

    if (!cfg.active() || searchedCount == 1 || cfg.mode == Mode::Normal)
        return result;

    const bool isMaxSac      = cfg.max_style();
    const bool spectacular   = (cfg.mode == Mode::Spectacular);
    const bool bestIsMate    = is_mate(bestObjScore);
    const int  bestMatePlies = bestIsMate ? (VALUE_MATE - bestObjScore) : 0;
    // Never trade a short mate for a longer one once the 50-move counter gets relevant.
    const int  mateTolPlies  =
      rootPos.rule50_count() >= 40 || bestMatePlies <= 1 ? 0 : cfg.mate_tolerance_plies();
    const int  maxLossCp     = cfg.effective_max_eval_loss(bestObjScore);

    auto metric_of = [&](const Analysis& a) {
        if (spectacular)
            return a.utilityScore + a.complexityScore / 2 + 150 * a.sacrificeEvents;
        return isMaxSac ? a.utilityScore : a.sacrificeScore;
    };

    bool     foundSacChoice = bestObjAnalysis.isGenuineSacrifice && bestObjAnalysis.sacrificeScore > 0;
    int      chosenMetric   = metric_of(bestObjAnalysis);
    Value    chosenObjScore = bestObjScore;
    size_t   chosenIdx      = bestObjIdx;
    Analysis chosenAnalysis = bestObjAnalysis;
    int      chosenTier     = bestObjAnalysis.isBrilliantCandidate ? 2 : 1;

    size_t   bestSetupIdx      = bestObjIdx;
    int      bestSetupMetric   = bestObjAnalysis.setupScore;
    Analysis bestSetupAnalysis = bestObjAnalysis;

    for (size_t i = 0; i < searchedCount; ++i)
    {
        if (i == bestObjIdx || !valid[i])
            continue;

        const auto& rm = rootMoves[i];
        result.candidatesExamined++;

        Analysis& candA = analyses[i];
        candA.utilityScore -= 3 * rm.scoreDropAcrossDepths;
        result.maxDepthReached = std::max(result.maxDepthReached, candA.depthReached);

        const bool stable = is_stable(rm);
        const int  candCp = to_approx_cp(rm.score, scratch);
        const int  lossCp = std::max(0, bestObjCp - candCp);

        if (bestIsMate)
        {
            if (!is_mate(rm.score))
                continue;
            int candMatePlies = VALUE_MATE - rm.score;
            if (candMatePlies > bestMatePlies + mateTolPlies)
                continue;
            candA.sacClass = SacClass::Sound;
        }
        else
        {
            candA.sacClass = classify_sacrifice(bestObjCp, candCp, altCp, candA.wdlDrop, stable,
                                                 cfg.soundLossTol, cfg.riskyLossTol, cfg.wdlTol);
            candA.altGapCp = altCp > -30000 ? candCp - altCp : 0;
        }

        // Unstable or bound-only scores can never be claimed Sound/Brilliant.
        if (!stable)
        {
            candA.isBrilliantCandidate = false;
            if (candA.riskCategory == RiskCategory::SoundSafe
                || candA.riskCategory == RiskCategory::SoundRisky)
                candA.riskCategory = RiskCategory::Speculative;
        }
        if (candA.isBrilliantCandidate
            && !(candA.sacClass == SacClass::Sound || candA.sacClass == SacClass::Forced))
            candA.isBrilliantCandidate = false;

        // Proactive attack-setup (quiet preparation) among practically equal moves.
        if (isMaxSac && !bestIsMate && lossCp <= 12 && candA.wdlDrop <= 12 && !candA.isAimless
            && !candA.isPlayedSacrifice && stable)
        {
            int setupMetric = candA.setupScore - 6 * lossCp;
            if (setupMetric > bestSetupMetric + 20)
            {
                bestSetupMetric   = setupMetric;
                bestSetupIdx      = i;
                bestSetupAnalysis = candA;
            }
        }

        // Risk gates (objective value protection)
        if (!bestIsMate)
        {
            if (!mode_allows_override(cfg, candA.sacClass, bestObjCp, lossCp, candA.wdlDrop))
                continue;

            if (cfg.wdl_gated() && !cfg.allows_losing() && candA.sacClass != SacClass::Desperado
                && candA.wdlDrop > phase_wdl_tolerance(rootPos, cfg))
                continue;

            if (cfg.mode == Mode::MaximumSacrifice)
            {
                // A sacrifice may cost up to maxSacLoss centipawns (half that for a mere pawn),
                // but a win stays a win and a level game is not turned into a lost one.
                const int cap = candA.playedMaterial < 250 ? cfg.maxSacLoss / 2 : cfg.maxSacLoss;
                if (!cfg.allowLosingSacrifices)
                {
                    if (is_mated(rm.score) || rm.inexactUpper
                        || rm.scoreDropAcrossDepths > std::max(45, cap / 2))
                        continue;

                    if (bestObjCp >= 200)
                    {
                        if (candCp < std::max(150, bestObjCp - 2 * cap))
                            continue;
                    }
                    else if (bestObjCp >= -50)
                    {
                        if (lossCp > cap || candCp < -std::max(40, cap))
                            continue;
                    }
                    else if (lossCp > cap / 2)
                        continue;
                }
            }
            else if (isMaxSac)
            {
                if (!cfg.allowLosingSacrifices)
                {
                    if (rm.scoreDropAcrossDepths > 45 || rm.inexactUpper)
                        continue;

                    if (bestObjCp >= 200)
                    {
                        // Winning: keep the win clearly (1.x allowed dropping to +1.30).
                        if (candCp < std::max(150, bestObjCp - 60) || candA.wdlDrop > 15)
                            continue;
                    }
                    else if (bestObjCp >= -50)
                    {
                        if (candA.playedMaterial < 250)
                        {
                            if (lossCp > 18 || candA.wdlDrop > 22 || candCp < -40
                                || rm.depthStableCount < 1)
                                continue;
                        }
                        else
                        {
                            bool strongStableSac =
                              ((candA.flags & SAC_QUEEN) || candA.sacrificeEvents >= 2)
                              && candA.kingAttackScore >= 190 && rm.depthStableCount >= 2
                              && rm.scoreDropAcrossDepths <= 15;
                            int allowedLoss = strongStableSac ? 45 : 35;
                            if (lossCp > allowedLoss || candA.wdlDrop > 40 || candCp < -40)
                                continue;
                        }
                    }
                    else
                    {
                        if (lossCp > 30 || candA.wdlDrop > 40)
                            continue;
                    }
                }
            }
            else if (!cfg.allows_losing())
            {
                if (bestObjCp >= 250 && candCp < 120)
                    continue;
                if (bestObjCp >= 100 && candCp < 20)
                    continue;
                if (bestObjCp >= -30 && candCp < -60)
                    continue;
                if (bestObjCp < -30 && lossCp > 30)
                    continue;

                int posAwareMaxLoss = maxLossCp;
                if (cfg.mode == Mode::Chaos)
                {
                    if (bestObjCp >= 300)
                        posAwareMaxLoss = maxLossCp;
                    else if (bestObjCp >= 100)
                        posAwareMaxLoss = std::min(maxLossCp, 110);
                    else
                        posAwareMaxLoss = std::min(maxLossCp, 45);
                }

                if (lossCp > posAwareMaxLoss)
                    continue;
            }
        }

        if (!candA.isGenuineSacrifice || candA.isAimless || candA.sacrificeScore <= 0)
            continue;

        result.candidatesVerified++;

        int candMetric = metric_of(candA);
        // Sacrifices beyond the safety classes are ranked by cost, behind all the others.
        const bool costly = cfg.mode == Mode::MaximumSacrifice
                         && (candA.sacClass == SacClass::Unsound
                             || candA.sacClass == SacClass::Speculative);
        // Brilliant candidates come first, then other acceptable sacrifices, then costly ones.
        const int  tier   = costly ? 0 : candA.isBrilliantCandidate ? 2 : 1;
        const bool better = !foundSacChoice || tier > chosenTier
                         || (tier == chosenTier
                             && (costly ? rm.score > chosenObjScore
                                        : candMetric > chosenMetric
                                            || (candMetric == chosenMetric
                                                && rm.score > chosenObjScore)));
        if (better)
        {
            chosenTier     = tier;
            foundSacChoice = true;
            chosenIdx      = i;
            chosenObjScore = rm.score;
            chosenMetric   = candMetric;
            chosenAnalysis = candA;
        }
    }

    if (isMaxSac && !foundSacChoice && bestSetupIdx != bestObjIdx)
    {
        chosenIdx             = bestSetupIdx;
        chosenAnalysis        = bestSetupAnalysis;
        chosenAnalysis.reason = "attack_setup_creation";
    }

    result.selectedIndex    = chosenIdx;
    result.selectedAnalysis = chosenAnalysis;
    result.overrodeBest     = (chosenIdx != bestObjIdx);
    if (result.overrodeBest && result.selectedAnalysis.reason != "attack_setup_creation")
    {
        if (bestIsMate)
            result.selectedAnalysis.reason = "sacrificial_mate_chain";
        else if (result.selectedAnalysis.isBrilliantCandidate)
            result.selectedAnalysis.reason = "brilliant_candidate_sacrifice";
        else if (result.selectedAnalysis.sacClass == SacClass::Desperado)
            result.selectedAnalysis.reason = "desperado_sacrifice";
        else if (result.selectedAnalysis.flags & SAC_COUNTERPLAY)
            result.selectedAnalysis.reason = "counterplay_sacrifice";
        else if (result.selectedAnalysis.flags & SAC_DEFENSIVE)
            result.selectedAnalysis.reason = "defensive_sacrifice";
        else
            result.selectedAnalysis.reason = "sacrifice_override";
    }

    return result;
}

std::string describe_candidate(const Position&          rootPos,
                               const std::vector<Move>& pv,
                               Value                    score,
                               Value                    bestScore,
                               Value                    altScore,
                               const std::string&       moveStr,
                               const Config&            cfg) {
    const auto a      = analyze_pv(rootPos, pv, score, bestScore, cfg);
    const int  candCp = to_approx_cp(score, rootPos);
    const int  bestCp = to_approx_cp(bestScore, rootPos);
    const int  altCp  = altScore == -VALUE_INFINITE ? -30000 : to_approx_cp(altScore, rootPos);
    const bool sac    = a.isPlayedSacrifice || a.isGenuineSacrifice;
    SacClass   cls    = SacClass::None;
    if (sac)
        cls = is_mate(score) ? SacClass::Sound
                             : classify_sacrifice(bestCp, candCp, altCp, a.wdlDrop, true,
                                                  cfg.soundLossTol, cfg.riskyLossTol, cfg.wdlTol);
    const bool brilliant = a.isBrilliantCandidate && altCp > -30000 && altCp < 500
                        && (cls == SacClass::Sound || cls == SacClass::Forced);

    std::ostringstream os;
    os << "candidate " << moveStr << " sac " << (sac ? "true" : "false") << " type "
       << a.playedSacType << " mat " << a.playedMaterial << " class " << sac_class_to_string(cls)
       << " score " << a.objScoreStr << " loss " << std::max(0, bestCp - candCp) << " wdl "
       << a.wdlWin << "/" << a.wdlDraw << "/" << a.wdlLoss << " brilliant "
       << (brilliant ? "true" : "false") << " attack " << a.kingAttackScore << " setup "
       << a.setupScore << " events " << a.sacrificeEvents;
    return os.str();
}

std::string format_info_string(const SelectionResult& sel,
                               const std::string&     chosenMove,
                               const NodeStats&       nodeStats) {
    const Analysis& a = sel.selectedAnalysis;
    std::ostringstream os;
    os << "sacrifice"
       << " move " << chosenMove
       << " override " << (sel.overrodeBest ? "true" : "false")
       << " played_sac " << (a.isPlayedSacrifice ? "true" : "false")
       << " played_type " << a.playedSacType
       << " played_mat " << a.playedMaterial
       << " sac_kind " << a.sacKind
       << " risk_cat " << risk_category_to_string(a.riskCategory)
       << " sac_class " << sac_class_to_string(a.sacClass)
       << " alt_gap " << a.altGapCp
       << " brilliant_cand " << (a.isBrilliantCandidate ? "true" : "false")
       << " obj_score " << a.objScoreStr
       << " wdl " << a.wdlWin << "/" << a.wdlDraw << "/" << a.wdlLoss
       << " wdl_drop " << a.wdlDrop
       << " sac_score " << a.sacrificeScore
       << " utility " << a.utilityScore
       << " setup_score " << a.setupScore
       << " complexity " << a.complexityScore
       << " def_opts " << a.defenseOptions
       << " depth_drop " << a.scoreDropAcrossDepths
       << " depth_stable " << a.depthStableCount
       << " sac_material " << a.rawMaterialLoss
       << " recovered " << a.recoveredMaterial
       << " sac_chain " << a.chainDescription
       << " best_defense " << (a.bestDefense.empty() ? "none" : a.bestDefense)
       << " defense_status " << (a.defenseStatus.empty() ? "none" : a.defenseStatus)
       << " risk " << a.riskLevel
       << " sac_depth " << a.depthReached
       << " escape_sq " << a.enemyEscapeSquares
       << " q_sac " << a.queenSacs
       << " r_sac " << a.rookSacs
       << " m_sac " << (a.minorSacs + a.exchangeSacs)
       << " p_sac " << a.pawnSacs
       << " cands_ex " << sel.candidatesExamined
       << " cands_ver " << sel.candidatesVerified
       << " std_nodes " << nodeStats.standardNodes
       << " sac_nodes " << nodeStats.sacrificeNodes
       << " total_nodes " << nodeStats.totalNodes();
    if (a.mateDistance != 0)
        os << " mate " << a.mateDistance;
    os << " reason " << a.reason;
    return os.str();
}

}  // namespace Stockfish::Sacrifice
