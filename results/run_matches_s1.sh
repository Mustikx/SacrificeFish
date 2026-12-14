#!/bin/bash
cd "."
O=opponents
declare -A EX=([sf16]=$O/sf16/stockfish/stockfish-windows-x86-64-avx2.exe [sf17]=$O/sf17/stockfish/stockfish-windows-x86-64-avx2.exe [sf18]=$O/sf18/stockfish/stockfish-windows-x86-64-avx2.exe [sf19]=$O/sf19/stockfish/stockfish-windows-x86-64-universal.exe)
if [ "$1" = A ]; then
  for s in sf16 sf17 sf18 sf19; do timeout 2400 python scripts/match_v2.py --a results/sf2dev.exe --a-mode Balanced --b ${EX[$s]} --games 10 --tc 5+0.05 --out results/matches/balanced_vs_$s.json > results/matches/balanced_vs_$s.log 2>&1; done
else
  timeout 2400 python scripts/match_v2.py --a results/sf2dev.exe --a-mode MaximumSacrifice --b ${EX[sf19]} --games 10 --tc 5+0.05 --out results/matches/maxsac_vs_sf19.json > results/matches/maxsac_vs_sf19.log 2>&1
  timeout 2400 python scripts/match_v2.py --a SacrificeFish-1.2.0.exe --a-mode MaximumSacrifice --a-name "SacrificeFish 1.2.0 [MaximumSacrifice]" --b ${EX[sf19]} --games 10 --tc 5+0.05 --out results/matches/v120_maxsac_vs_sf19.json > results/matches/v120_maxsac_vs_sf19.log 2>&1
  timeout 2400 python scripts/match_v2.py --a results/sf2dev.exe --a-mode Spectacular --b ${EX[sf19]} --games 10 --tc 5+0.05 --out results/matches/spectacular_vs_sf19.json > results/matches/spectacular_vs_sf19.log 2>&1
  timeout 2400 python scripts/match_v2.py --a results/sf2dev.exe --a-mode Normal --b ${EX[sf19]} --games 10 --tc 5+0.05 --out results/matches/normal_vs_sf19.json > results/matches/normal_vs_sf19.log 2>&1
fi
echo STREAM_$1_DONE
