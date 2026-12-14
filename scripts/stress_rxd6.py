#!/usr/bin/env python3
"""Repeat the Rxd6+ regression search under controlled engine state.

usage: stress_rxd6.py EXE [--runs N] [--threads T] [--depth D] [--nodes N]
                          [--state cold|warm|dirty] [--mode NAME]
cold : fresh ucinewgame before every run
warm : no ucinewgame (hash/history carry over)
dirty: unrelated searches before the position (mimics the legacy test order)
"""
import argparse, collections, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests"))
from test_sacrificefish import UCIClient

FEN = "r4bnr/pQ3ppp/3pk3/2p5/4PB2/2N5/P1q2PPP/3RK2R w K - 2 16"
DIRTY = ["r2q1rk1/ppp2ppp/2n1bn2/2bpp3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 8",
         "r5rk/5p1p/5R2/4B3/8/8/7P/7K w - - 0 1"]

p = argparse.ArgumentParser()
p.add_argument("exe"); p.add_argument("--runs", type=int, default=20)
p.add_argument("--threads", type=int, default=2); p.add_argument("--depth", type=int, default=11)
p.add_argument("--nodes", type=int, default=0); p.add_argument("--hash", type=int, default=64)
p.add_argument("--state", default="cold"); p.add_argument("--mode", default="Maximum Sacrifice")
p.add_argument("--opt", action="append", default=[])
a = p.parse_args()
c = UCIClient(os.path.abspath(a.exe))
for k, v in [("SacrificeMode", a.mode), ("SacrificeIntensity", 100), ("SacrificeDepth", 100),
             ("Threads", a.threads), ("Hash", a.hash)] + [tuple(o.split("=", 1)) for o in a.opt]:
    c.set_option(k, str(v))
c.isready()
go = f"go nodes {a.nodes}" if a.nodes else f"go depth {a.depth}"
res = collections.Counter(); reasons = collections.Counter()
for i in range(a.runs):
    if a.state != "warm":
        c.send("ucinewgame"); c.isready()
    if a.state == "dirty":
        for f in DIRTY:
            c.send(f"position fen {f}"); c.send("go depth 10"); c.read_until("bestmove ", 120)
    c.send(f"position fen {FEN}"); c.send(go)
    lines = c.read_until("bestmove ", 120)
    bm = lines[-1].split()[1]
    info = next((l for l in lines if l.startswith("info string sacrifice ")), "")
    m = re.search(r" reason (\S+)", info)
    res[bm] += 1; reasons[m.group(1) if m else "-"] += 1
c.close()
print(f"{a.state} t={a.threads} {go}: ok={res['d1d6']}/{a.runs} moves={dict(res)} reasons={dict(reasons)}")
