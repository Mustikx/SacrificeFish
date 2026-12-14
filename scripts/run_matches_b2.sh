#!/usr/bin/env bash
# Beta2 match series (resumable through match_v2.py checkpoints). Run from the repository root.
set -u
B2=SacrificeFish-2.0.0-beta2.exe
B1=SacrificeFish-2.0.0-beta1.exe
sf() { if [ "$1" = 19 ]; then echo opponents/sf19/stockfish/stockfish-windows-x86-64-universal.exe
       else echo "opponents/sf$1/stockfish/stockfish-windows-x86-64-avx2.exe"; fi; }
run() { # name games a-mode b-exe b-name [b-mode]
  local out=results/matches/$1.json
  python scripts/match_v2.py --a $B2 --a-mode "$3" --a-name "b2-$3" --b "$4" --b-name "$5" \
    ${6:+--b-mode $6} --games "$2" --tc 5+0.05 --out "$out" > "${out%.json}.log" 2>&1
  python -c "import json,sys;d=json.load(open('$out'));print('$1',d['wins'],d['draws'],d['losses'],d['elo']['score_pct'],d['elo']['lo95'],d['elo']['hi95'],'sac',d['sac_played'])"
}
# stage 1: 10 games per mode and opponent
for m in Balanced MaximumSacrifice Spectacular; do
  for v in 16 17 18 19; do run s1_${m}_vs_sf$v 10 $m "$(sf $v)" SF$v; done
  run s1_${m}_vs_v120 10 $m SacrificeFish-1.2.0.exe v1.2.0 $m
  run s1_${m}_vs_b1 10 $m $B1 b1 $m
done
# stage 2: 40 games against the strongest reference and the previous beta
for m in Balanced MaximumSacrifice; do
  run s2_${m}_vs_sf19 40 $m "$(sf 19)" SF19
  run s2_${m}_vs_b1 40 $m $B1 b1 $m
done
# stage 3: 100 games, Balanced against SF19
run s3_Balanced_vs_sf19 100 Balanced "$(sf 19)" SF19
