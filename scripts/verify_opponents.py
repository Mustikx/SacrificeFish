#!/usr/bin/env python3
"""
Verify official unmodified Stockfish 16, 17, 18, 19 binaries via UCI
and record exact path, size, id name, and NNUE EvalFile metadata.
"""

import glob
import json
import os
import subprocess
import sys


def inspect_engine(exe_path: str) -> dict:
    p = subprocess.Popen(
        [exe_path],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    assert p.stdin is not None and p.stdout is not None
    p.stdin.write("uci\n")
    p.stdin.flush()
    lines = []
    while True:
        ln = p.stdout.readline()
        if not ln:
            break
        ln = ln.strip()
        lines.append(ln)
        if ln == "uciok":
            break

    p.stdin.write("isready\n")
    p.stdin.flush()
    ready = False
    while True:
        ln = p.stdout.readline()
        if not ln:
            break
        if ln.strip() == "readyok":
            ready = True
            break

    p.stdin.write("quit\n")
    p.stdin.flush()
    p.wait(timeout=5)

    id_name = ""
    eval_file = ""
    eval_file_small = ""
    for ln in lines:
        if ln.startswith("id name "):
            id_name = ln[len("id name "):]
        elif ln.startswith("option name EvalFile "):
            eval_file = ln
        elif ln.startswith("option name EvalFileSmall "):
            eval_file_small = ln

    return {
        "exe": exe_path,
        "size_bytes": os.path.getsize(exe_path),
        "id_name": id_name,
        "eval_file": eval_file,
        "eval_file_small": eval_file_small,
        "readyok": ready,
    }


def main() -> int:
    manifest = {}
    for k in ["sf16", "sf17", "sf18", "sf19"]:
        exes = glob.glob(os.path.join("opponents", k, "**", "*.exe"), recursive=True)
        if not exes:
            print(f"MISSING: {k}")
            return 1
        info = inspect_engine(exes[0])
        manifest[k] = info
        print(f"{k}: {info['id_name']} | {info['size_bytes']:,} bytes | ready={info['readyok']}")
        if info["eval_file"]:
            print(f"   {info['eval_file']}")
        if info["eval_file_small"]:
            print(f"   {info['eval_file_small']}")

    with open(os.path.join("opponents", "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print("\nSaved opponents/manifest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
