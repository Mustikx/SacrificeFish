#!/usr/bin/env python3
"""
SacrificeFish 2.0 beta2 — Hafif Yerel Satranç Arayüzü Sunucusu
Hiçbir ağır bağımlılık gerektirmez (Python stdlib + python-chess).
src/ dizinine veya motor çalıştırılabilir dosyalarına dokunmaz.
"""

from __future__ import annotations

import argparse
import atexit
from datetime import datetime
import json
import os
from pathlib import Path
import random
import re
import signal
import subprocess
import sys
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
import webbrowser

import chess
import chess.pgn

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analysis

ROOT_DIR = Path(__file__).resolve().parent.parent
GUI_DIR = Path(__file__).resolve().parent
INDEX_PATH = GUI_DIR / "index.html"
MANIFEST_PATH = ROOT_DIR / "opponents" / "manifest.json"

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

STRENGTH_PRESETS: List[Dict[str, Any]] = [
    {"id": "max", "label": "Maksimum — Tam Güç", "limit_strength": False, "elo": None, "skill": 20},
    {"id": "2600", "label": "Usta — ~2600 Elo", "limit_strength": True, "elo": 2600, "skill": 20},
    {"id": "2200", "label": "Güçlü — ~2200 Elo", "limit_strength": True, "elo": 2200, "skill": 15},
    {"id": "1800", "label": "Orta — ~1800 Elo", "limit_strength": True, "elo": 1800, "skill": 10},
    {"id": "1500", "label": "Kolay — ~1500 Elo", "limit_strength": True, "elo": 1500, "skill": 5},
    {"id": "1350", "label": "Başlangıç — ~1350 Elo", "limit_strength": True, "elo": 1350, "skill": 1},
]
STRENGTH_MAP = {p["id"]: p for p in STRENGTH_PRESETS}

SACRIFICE_MODES: List[Dict[str, str]] = [
    {"id": "Balanced", "label": "Balanced (Dengeli — 2.0 Varsayılan)"},
    {"id": "Analysis", "label": "Analysis (En iyi hamle + feda raporu) — beta2"},
    {"id": "MaximumSacrifice", "label": "Maximum Sacrifice (Maksimum Feda)"},
    {"id": "Spectacular", "label": "Spectacular (Gösterişli, doğrulanmış) — 2.0"},
    {"id": "Experimental", "label": "Experimental (Deneysel) — 2.0"},
    {"id": "Chaos", "label": "Chaos (Kaos — 1.x varsayılanı)"},
    {"id": "Aggressive", "label": "Aggressive (Saldırgan)"},
    {"id": "Tal", "label": "Tal (Yaratıcı & Sağlam)"},
    {"id": "Normal", "label": "Normal (Standart Güç)"},
]
VALID_SAC_MODES = {m["id"] for m in SACRIFICE_MODES}

REJECTED_REASONS = {"rejected_losing_sacrifice", "rejected_aimless_blunder"}

_TWO_TOKEN_KEYS = {"obj_score"}
_OPTIONAL_TWO_TOKEN = {"mate"}


def discover_engines() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Mevcut SacrificeFish ve Stockfish EXE dosyalarını keşfeder."""
    sac_engines: List[Dict[str, Any]] = []
    opp_engines: List[Dict[str, Any]] = []
    all_map: Dict[str, Dict[str, Any]] = {}

    def add_engine(eid: str, name: str, path: Path, family: str) -> None:
        if not path.is_file():
            return
        entry = {
            "id": eid,
            "name": name,
            "exe": str(path),
            "family": family,
            "size_mb": round(path.stat().st_size / (1024 * 1024), 1),
        }
        all_map[eid] = entry
        if family == "sacrificefish":
            sac_engines.append(entry)
        else:
            opp_engines.append(entry)

    add_engine("sf_200b2", "SacrificeFish 2.0.0-beta2", ROOT_DIR / "SacrificeFish-2.0.0-beta2.exe",
               "sacrificefish")
    add_engine("sf_200b1", "SacrificeFish 2.0.0-beta1", ROOT_DIR / "SacrificeFish-2.0.0-beta1.exe",
               "sacrificefish")
    add_engine("sf_120", "SacrificeFish 1.2.0", ROOT_DIR / "SacrificeFish-1.2.0.exe", "sacrificefish")
    sf110 = ROOT_DIR / "SacrificeFish-1.1.0.exe"
    if not sf110.is_file():
        sf110 = ROOT_DIR / "backups" / "v1.1.0" / "SacrificeFish-1.1.0.exe"
    add_engine("sf_110", "SacrificeFish 1.1.0", sf110, "sacrificefish")

    sf101 = ROOT_DIR / "SacrificeFish-1.0.1.exe"
    if not sf101.is_file():
        sf101 = ROOT_DIR / "backups" / "v1.0.1" / "SacrificeFish-1.0.1.exe"
    add_engine("sf_101", "SacrificeFish 1.0.1", sf101, "sacrificefish")

    if MANIFEST_PATH.is_file():
        try:
            manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            for key in ["sf19", "sf18", "sf17", "sf16"]:
                info = manifest.get(key)
                if not info:
                    continue
                rel_exe = info.get("exe", "")
                p = Path(rel_exe)
                if not p.is_absolute():
                    p = ROOT_DIR / p
                add_engine(key, info.get("id_name", key.upper()), p, "stockfish")
        except Exception:
            pass

    return sac_engines, opp_engines, all_map


def parse_uci_option_line(line: str) -> Optional[Dict[str, Any]]:
    """`option name ... type ...` satırını ayrıştırır."""
    m = re.match(r"^option name (.+?) type (\S+)(.*)$", line.strip())
    if not m:
        return None
    name, otype, rest = m.group(1), m.group(2), m.group(3)
    meta: Dict[str, Any] = {"name": name, "type": otype}
    if otype == "spin":
        mn = re.search(r"\bmin (-?\d+)", rest)
        mx = re.search(r"\bmax (-?\d+)", rest)
        if mn:
            meta["min"] = int(mn.group(1))
        if mx:
            meta["max"] = int(mx.group(1))
    return meta


def parse_sacrifice_info(line: str) -> Dict[str, str]:
    """`info string sacrifice ...` satırını güvenli biçimde sözlüğe çevirir."""
    prefix = "info string sacrifice "
    if not line.startswith(prefix):
        return {}
    tokens = line[len(prefix):].strip().split()
    out: Dict[str, str] = {}
    i = 0
    while i < len(tokens):
        key = tokens[i]
        i += 1
        if key in _TWO_TOKEN_KEYS and i + 1 < len(tokens):
            out[key] = f"{tokens[i]} {tokens[i + 1]}"
            i += 2
        elif key in _OPTIONAL_TWO_TOKEN and i < len(tokens):
            out[key] = tokens[i]
            i += 1
        elif i < len(tokens):
            out[key] = tokens[i]
            i += 1
    return out


def format_score_label(score_type: Optional[str], score_val: Optional[int]) -> str:
    if score_type is None or score_val is None:
        return "0.00"
    if score_type == "mate":
        if score_val > 0:
            return f"Mat {score_val}"
        return f"Mat {score_val}"
    cp = score_val / 100.0
    return f"{cp:+.2f}"


class UCIProcess:
    """Tek bir UCI motor sürecini güvenli şekilde yönetir."""

    def __init__(self, engine_info: Dict[str, Any]):
        self.info = engine_info
        self.name = engine_info["name"]
        self.exe = engine_info["exe"]
        self.options: Dict[str, Dict[str, Any]] = {}
        self.id_name = self.name
        self._io_lock = threading.Lock()
        self._alive = True
        self.proc = subprocess.Popen(
            [self.exe],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            cwd=str(ROOT_DIR),
            creationflags=CREATE_NO_WINDOW,
        )
        self._handshake()

    def _send(self, cmd: str) -> None:
        if not self._alive or self.proc.poll() is not None or self.proc.stdin is None:
            return
        try:
            self.proc.stdin.write(cmd + "\n")
            self.proc.stdin.flush()
        except OSError:
            self._alive = False

    def _readline(self) -> str:
        if self.proc.stdout is None:
            return ""
        try:
            return self.proc.stdout.readline()
        except OSError:
            return ""

    def _handshake(self) -> None:
        with self._io_lock:
            self._send("uci")
            deadline = time.monotonic() + 20.0
            while time.monotonic() < deadline:
                ln = self._readline()
                if not ln:
                    break
                ln = ln.strip()
                if ln.startswith("id name "):
                    self.id_name = ln[len("id name "):].strip()
                elif ln.startswith("option name "):
                    opt = parse_uci_option_line(ln)
                    if opt:
                        self.options[opt["name"]] = opt
                elif ln == "uciok":
                    break
            self._send("isready")
            deadline = time.monotonic() + 20.0
            while time.monotonic() < deadline:
                ln = self._readline()
                if not ln:
                    break
                if ln.strip() == "readyok":
                    break

    def set_option(self, name: str, value: Any) -> bool:
        meta = self.options.get(name)
        if not meta:
            return False
        if meta["type"] == "spin":
            ival = int(value)
            if "min" in meta:
                ival = max(meta["min"], ival)
            if "max" in meta:
                ival = min(meta["max"], ival)
            val_str = str(ival)
        elif meta["type"] == "check":
            val_str = "true" if (value is True or str(value).lower() == "true") else "false"
        else:
            val_str = str(value)
        with self._io_lock:
            self._send(f"setoption name {name} value {val_str}")
        return True

    def configure(
        self,
        threads: int,
        hash_mb: int = 128,
        sac_mode: Optional[str] = None,
        sac_intensity: int = 100,
        strength_id: str = "max",
        apply_strength: bool = False,
    ) -> None:
        threads = max(1, min(8, int(threads)))
        self.set_option("Threads", threads)
        self.set_option("Hash", max(16, min(1024, int(hash_mb))))
        self.set_option("MultiPV", 1)

        if sac_mode and "SacrificeMode" in self.options:
            mode_val = sac_mode if sac_mode in VALID_SAC_MODES else "MaximumSacrifice"
            self.set_option("SacrificeMode", mode_val)
            self.set_option("SacrificeIntensity", max(0, min(100, int(sac_intensity))))

        if apply_strength:
            preset = STRENGTH_MAP.get(strength_id, STRENGTH_MAP["max"])
            if preset["limit_strength"]:
                self.set_option("UCI_LimitStrength", True)
                if preset["elo"] is not None:
                    self.set_option("UCI_Elo", preset["elo"])
                self.set_option("Skill Level", preset["skill"])
            else:
                self.set_option("UCI_LimitStrength", False)
                self.set_option("Skill Level", 20)
        else:
            if "UCI_LimitStrength" in self.options:
                self.set_option("UCI_LimitStrength", False)
            if "Skill Level" in self.options:
                self.set_option("Skill Level", 20)

        with self._io_lock:
            self._send("isready")
            deadline = time.monotonic() + 20.0
            while time.monotonic() < deadline:
                ln = self._readline()
                if not ln or ln.strip() == "readyok":
                    break

    def new_game(self) -> None:
        with self._io_lock:
            self._send("ucinewgame")
            self._send("isready")
            deadline = time.monotonic() + 20.0
            while time.monotonic() < deadline:
                ln = self._readline()
                if not ln or ln.strip() == "readyok":
                    break

    def go_movetime(
        self,
        start_fen: str,
        moves_uci: List[str],
        movetime_ms: int,
        on_info,
    ) -> Tuple[str, Dict[str, Any]]:
        movetime_ms = max(100, min(30000, int(movetime_ms)))
        pos_cmd = (
            "position startpos"
            if start_fen == chess.STARTING_FEN
            else f"position fen {start_fen}"
        )
        if moves_uci:
            pos_cmd += " moves " + " ".join(moves_uci)

        last_stats: Dict[str, Any] = {
            "depth": 0,
            "seldepth": 0,
            "nps": 0,
            "nodes": 0,
            "score_type": "cp",
            "score_val": 0,
            "pv_uci": [],
            "sac_info": {},
        }

        with self._io_lock:
            self._send(pos_cmd)
            self._send(f"go movetime {movetime_ms}")

        bestmove = "(none)"
        while self._alive:
            ln = self._readline()
            if not ln:
                break
            ln = ln.strip()
            if ln.startswith("info string sacrifice "):
                sac = parse_sacrifice_info(ln)
                if sac:
                    last_stats["sac_info"] = sac
            elif ln.startswith("info depth "):
                if " upperbound" in ln or " lowerbound" in ln:
                    continue
                md = re.search(r"\bdepth (\d+)", ln)
                msd = re.search(r"\bseldepth (\d+)", ln)
                mn = re.search(r"\bnodes (\d+)", ln)
                mnps = re.search(r"\bnps (\d+)", ln)
                ms = re.search(r"\bscore (cp|mate) (-?\d+)", ln)
                mpv = re.search(r"\bpv (.+)$", ln)

                if md:
                    last_stats["depth"] = int(md.group(1))
                if msd:
                    last_stats["seldepth"] = int(msd.group(1))
                if mn:
                    last_stats["nodes"] = int(mn.group(1))
                if mnps:
                    last_stats["nps"] = int(mnps.group(1))
                if ms:
                    last_stats["score_type"] = ms.group(1)
                    last_stats["score_val"] = int(ms.group(2))
                if mpv:
                    last_stats["pv_uci"] = mpv.group(1).split()[:8]
                if on_info:
                    on_info(last_stats)
            elif ln.startswith("bestmove "):
                parts = ln.split()
                if len(parts) >= 2:
                    bestmove = parts[1]
                break

        return bestmove, last_stats

    def stop(self) -> None:
        self._send("stop")

    def close(self) -> None:
        if not self._alive and self.proc.poll() is not None:
            return
        self._alive = False
        try:
            if self.proc.poll() is None and self.proc.stdin is not None:
                try:
                    self.proc.stdin.write("stop\nquit\n")
                    self.proc.stdin.flush()
                except OSError:
                    pass
                try:
                    self.proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(timeout=1.0)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass


class GameController:
    """Thread-safe maç, motor ve canlı telemetri yöneticisi."""

    def __init__(self) -> None:
        self.sac_engines, self.opp_engines, self.engine_map = discover_engines()
        self.lock = threading.Lock()
        self.epoch = 0

        self.board = chess.Board()
        self.start_fen = chess.STARTING_FEN
        self.moves_uci: List[str] = []
        self.history: List[Dict[str, Any]] = []
        self.sac_feed: List[Dict[str, Any]] = []

        self.status = "idle"  # idle, running, stopped, finished
        self.result = "*"
        self.termination = "Hazır — Yeni maç başlatabilirsiniz."
        self.error_msg: Optional[str] = None

        self.white_name = "Beyaz"
        self.black_name = "Siyah"
        self.white_is_human = False
        self.black_is_human = False

        self.config: Dict[str, Any] = {
            "mode": "engine_vs_engine",
            "sac_engine": "sf_120" if "sf_120" in self.engine_map else (self.sac_engines[0]["id"] if self.sac_engines else ""),
            "sac_side": "white",
            "human_color": "white",
            "opponent": "random",
            "resolved_opponent": "",
            "strength": "max",
            "sac_mode": "MaximumSacrifice",
            "sac_intensity": 100,
            "threads": 2,
            "movetime_ms": 1000,
        }

        self.live: Dict[str, Any] = self._empty_live()
        self._white_proc: Optional[UCIProcess] = None
        self._black_proc: Optional[UCIProcess] = None
        self._active_proc: Optional[UCIProcess] = None
        self._worker: Optional[threading.Thread] = None

    @staticmethod
    def _empty_live() -> Dict[str, Any]:
        return {
            "depth": 0,
            "seldepth": 0,
            "nps": 0,
            "nodes": 0,
            "score_type": "cp",
            "score_val": 0,
            "score_white_cp": 0,
            "score_label": "0.00",
            "pv_uci": [],
            "thinking_side": None,
            "thinking_engine": None,
        }

    def pick_random_opponent(self) -> Dict[str, Any]:
        pool = list(self.opp_engines)
        if not pool:
            pool = list(self.engine_map.values())
        if not pool:
            raise RuntimeError("Kullanılabilir rakip motor bulunamadı.")
        chosen = random.choice(pool)
        return chosen

    def _stop_and_close_procs_locked(self) -> Tuple[Optional[UCIProcess], Optional[UCIProcess]]:
        wp, bp = self._white_proc, self._black_proc
        self._white_proc = None
        self._black_proc = None
        self._active_proc = None
        if wp:
            wp.stop()
        if bp:
            bp.stop()
        return wp, bp

    @staticmethod
    def _close_procs(wp: Optional[UCIProcess], bp: Optional[UCIProcess]) -> None:
        if wp:
            wp.close()
        if bp and bp is not wp:
            bp.close()

    def shutdown(self) -> None:
        with self.lock:
            self.epoch += 1
            self.status = "stopped"
            wp, bp = self._stop_and_close_procs_locked()
        self._close_procs(wp, bp)

    def stop_game(self) -> Dict[str, Any]:
        with self.lock:
            self.epoch += 1
            if self.status == "running":
                self.status = "stopped"
                self.termination = "Maç kullanıcı tarafından durduruldu."
            self.live["thinking_side"] = None
            self.live["thinking_engine"] = None
            wp, bp = self._stop_and_close_procs_locked()
        self._close_procs(wp, bp)
        return self.get_state()

    def _normalize_config(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        cfg = dict(self.config)
        mode = raw.get("mode", cfg["mode"])
        cfg["mode"] = mode if mode in ("engine_vs_engine", "human_vs_engine") else "engine_vs_engine"

        sac_eng = raw.get("sac_engine", cfg["sac_engine"])
        if sac_eng not in self.engine_map and self.sac_engines:
            sac_eng = self.sac_engines[0]["id"]
        cfg["sac_engine"] = sac_eng

        cfg["sac_side"] = "black" if raw.get("sac_side", cfg["sac_side"]) == "black" else "white"
        cfg["human_color"] = "black" if raw.get("human_color", cfg["human_color"]) == "black" else "white"

        opp = raw.get("opponent", cfg["opponent"])
        if opp != "random" and opp not in self.engine_map:
            opp = "random"
        cfg["opponent"] = opp

        strength = raw.get("strength", cfg["strength"])
        cfg["strength"] = strength if strength in STRENGTH_MAP else "max"

        sac_mode = raw.get("sac_mode", cfg["sac_mode"])
        cfg["sac_mode"] = sac_mode if sac_mode in VALID_SAC_MODES else "MaximumSacrifice"

        try:
            cfg["sac_intensity"] = max(0, min(100, int(raw.get("sac_intensity", cfg["sac_intensity"]))))
        except (TypeError, ValueError):
            cfg["sac_intensity"] = 100

        try:
            cfg["threads"] = max(1, min(8, int(raw.get("threads", cfg["threads"]))))
        except (TypeError, ValueError):
            cfg["threads"] = 2

        try:
            cfg["movetime_ms"] = max(100, min(30000, int(raw.get("movetime_ms", cfg["movetime_ms"]))))
        except (TypeError, ValueError):
            cfg["movetime_ms"] = 1000

        return cfg

    def start_game(self, raw_cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        cfg = self._normalize_config(raw_cfg or {})
        custom_fen = (raw_cfg or {}).get("fen", "").strip() if raw_cfg else ""

        if custom_fen:
            try:
                test_board = chess.Board(custom_fen)
                start_fen = test_board.fen()
            except ValueError as exc:
                return {"ok": False, "error": f"Geçersiz FEN: {exc}"}
        else:
            start_fen = chess.STARTING_FEN

        # Önceki maçı güvenle kapat
        with self.lock:
            self.epoch += 1
            my_epoch = self.epoch
            old_wp, old_bp = self._stop_and_close_procs_locked()
            self.status = "running"
            self.error_msg = None
            self.board = chess.Board(start_fen)
            self.start_fen = start_fen
            self.moves_uci = []
            self.history = []
            self.sac_feed = []
            self.result = "*"
            self.termination = "Motorlar hazırlanıyor..."
            self.live = self._empty_live()
        self._close_procs(old_wp, old_bp)

        # Rakip seçimi
        opp_id = cfg["opponent"]
        if opp_id == "random":
            chosen_opp = self.pick_random_opponent()
            opp_id = chosen_opp["id"]
        else:
            chosen_opp = self.engine_map[opp_id]
        cfg["resolved_opponent"] = opp_id

        wp_info: Optional[Dict[str, Any]] = None
        bp_info: Optional[Dict[str, Any]] = None
        wp_is_sac = False
        bp_is_sac = False
        wp_apply_strength = False
        bp_apply_strength = False

        if cfg["mode"] == "engine_vs_engine":
            sac_info = self.engine_map[cfg["sac_engine"]]
            self.white_is_human = False
            self.black_is_human = False
            if cfg["sac_side"] == "white":
                wp_info, bp_info = sac_info, chosen_opp
                wp_is_sac, bp_is_sac = True, (chosen_opp["family"] == "sacrificefish")
                bp_apply_strength = True
            else:
                wp_info, bp_info = chosen_opp, sac_info
                wp_is_sac, bp_is_sac = (chosen_opp["family"] == "sacrificefish"), True
                wp_apply_strength = True
            self.white_name = wp_info["name"]
            self.black_name = bp_info["name"]
            if wp_is_sac:
                self.white_name += f" ({cfg['sac_mode']})"
            if bp_is_sac:
                self.black_name += f" ({cfg['sac_mode']})"
            if wp_apply_strength and cfg["strength"] != "max":
                self.white_name += f" [{cfg['strength']}]"
            if bp_apply_strength and cfg["strength"] != "max":
                self.black_name += f" [{cfg['strength']}]"
        else:
            # İnsan vs Motor
            if cfg["human_color"] == "white":
                self.white_is_human = True
                self.black_is_human = False
                bp_info = chosen_opp
                bp_is_sac = (chosen_opp["family"] == "sacrificefish")
                bp_apply_strength = (not bp_is_sac) or (cfg["strength"] != "max")
                self.white_name = "İnsan (Beyaz)"
                self.black_name = bp_info["name"]
                if bp_is_sac:
                    self.black_name += f" ({cfg['sac_mode']})"
                if bp_apply_strength and cfg["strength"] != "max":
                    self.black_name += f" [{cfg['strength']}]"
            else:
                self.white_is_human = False
                self.black_is_human = True
                wp_info = chosen_opp
                wp_is_sac = (chosen_opp["family"] == "sacrificefish")
                wp_apply_strength = (not wp_is_sac) or (cfg["strength"] != "max")
                self.white_name = wp_info["name"]
                self.black_name = "İnsan (Siyah)"
                if wp_is_sac:
                    self.white_name += f" ({cfg['sac_mode']})"
                if wp_apply_strength and cfg["strength"] != "max":
                    self.white_name += f" [{cfg['strength']}]"

        with self.lock:
            if my_epoch != self.epoch:
                return {"ok": False, "error": "Başlatma iptal edildi."}
            self.config = cfg

        try:
            new_wp: Optional[UCIProcess] = None
            new_bp: Optional[UCIProcess] = None
            if wp_info is not None:
                new_wp = UCIProcess(wp_info)
                new_wp.configure(
                    threads=cfg["threads"],
                    hash_mb=128,
                    sac_mode=cfg["sac_mode"] if wp_is_sac else None,
                    sac_intensity=cfg["sac_intensity"],
                    strength_id=cfg["strength"],
                    apply_strength=wp_apply_strength,
                )
                new_wp.new_game()
            if bp_info is not None:
                new_bp = UCIProcess(bp_info)
                new_bp.configure(
                    threads=cfg["threads"],
                    hash_mb=128,
                    sac_mode=cfg["sac_mode"] if bp_is_sac else None,
                    sac_intensity=cfg["sac_intensity"],
                    strength_id=cfg["strength"],
                    apply_strength=bp_apply_strength,
                )
                new_bp.new_game()
        except Exception as exc:
            with self.lock:
                if my_epoch == self.epoch:
                    self.status = "stopped"
                    self.error_msg = f"Motor başlatılamadı: {exc}"
                    self.termination = self.error_msg
            return {"ok": False, "error": str(exc)}

        with self.lock:
            if my_epoch != self.epoch:
                self._close_procs(new_wp, new_bp)
                return {"ok": False, "error": "Başlatma iptal edildi."}
            self._white_proc = new_wp
            self._black_proc = new_bp
            self.termination = "Maç devam ediyor."
            need_engine_move = self._is_engine_turn_locked()

        if need_engine_move:
            self._spawn_engine_worker(my_epoch)
        else:
            with self.lock:
                if my_epoch == self.epoch:
                    self.termination = "Sıra sizde — hamlenizi yapın."

        return {"ok": True, "state": self.get_state()}

    def restart_game(self) -> Dict[str, Any]:
        with self.lock:
            cfg = dict(self.config)
        return self.start_game(cfg)

    def _is_engine_turn_locked(self) -> bool:
        if self.status != "running" or self.board.is_game_over(claim_draw=True):
            return False
        if self.board.turn == chess.WHITE:
            return not self.white_is_human
        return not self.black_is_human

    def _check_game_over_locked(self) -> bool:
        if self.board.is_checkmate():
            self.result = "0-1" if self.board.turn == chess.WHITE else "1-0"
            winner = "Siyah" if self.board.turn == chess.WHITE else "Beyaz"
            self.termination = f"Şah Mat! {winner} kazandı."
            self.status = "finished"
            return True
        if self.board.is_stalemate():
            self.result = "1/2-1/2"
            self.termination = "Berabere (Pat)."
            self.status = "finished"
            return True
        if self.board.is_insufficient_material():
            self.result = "1/2-1/2"
            self.termination = "Berabere (Yetersiz materyal)."
            self.status = "finished"
            return True
        if self.board.is_fivefold_repetition() or self.board.can_claim_threefold_repetition():
            self.result = "1/2-1/2"
            self.termination = "Berabere (Üç kez konum tekrarı)."
            self.status = "finished"
            return True
        if self.board.is_seventyfive_moves() or self.board.can_claim_fifty_moves():
            self.result = "1/2-1/2"
            self.termination = "Berabere (50 hamle kuralı)."
            self.status = "finished"
            return True
        return False

    def submit_human_move(self, uci: str) -> Dict[str, Any]:
        uci = (uci or "").strip().lower()
        with self.lock:
            if self.status != "running":
                return {"ok": False, "error": "Aktif bir maç yok."}
            is_human_turn = (
                (self.board.turn == chess.WHITE and self.white_is_human)
                or (self.board.turn == chess.BLACK and self.black_is_human)
            )
            if not is_human_turn:
                return {"ok": False, "error": "Şu anda insan hamlesi sırası değil."}
            try:
                mv = chess.Move.from_uci(uci)
            except ValueError:
                return {"ok": False, "error": "Geçersiz hamle biçimi."}
            if mv not in self.board.legal_moves:
                return {"ok": False, "error": "Yasal olmayan hamle."}

            move_num = self.board.fullmove_number
            side_str = "white" if self.board.turn == chess.WHITE else "black"
            san = self.board.san(mv)
            self.board.push(mv)
            self.moves_uci.append(mv.uci())
            ply = len(self.moves_uci)
            entry = {
                "ply": ply,
                "move_num": move_num,
                "side": side_str,
                "uci": mv.uci(),
                "san": san,
                "fen_after": self.board.fen(),
                "from_sq": chess.square_name(mv.from_square),
                "to_sq": chess.square_name(mv.to_square),
                "depth": 0,
                "nps": 0,
                "nodes": 0,
                "score_white_cp": self.live.get("score_white_cp", 0),
                "score_label": self.live.get("score_label", "0.00"),
                "is_sacrifice": False,
                "sac_type": "none",
                "sac_material": 0,
                "risk_cat": "none",
                "is_brilliant_cand": False,
                "sac_chain": "none",
                "reason": "human_move",
                "engine_name": "İnsan",
            }
            self.history.append(entry)
            game_over = self._check_game_over_locked()
            my_epoch = self.epoch
            need_engine = (not game_over) and self._is_engine_turn_locked()

        if need_engine:
            self._spawn_engine_worker(my_epoch)
        return {"ok": True, "state": self.get_state()}

    def _spawn_engine_worker(self, my_epoch: int) -> None:
        t = threading.Thread(target=self._run_engine_loop, args=(my_epoch,), daemon=True)
        self._worker = t
        t.start()

    def _run_engine_loop(self, my_epoch: int) -> None:
        while True:
            with self.lock:
                if my_epoch != self.epoch or self.status != "running":
                    return
                if self._check_game_over_locked():
                    self.live["thinking_side"] = None
                    self.live["thinking_engine"] = None
                    return
                if not self._is_engine_turn_locked():
                    self.live["thinking_side"] = None
                    self.live["thinking_engine"] = None
                    self.termination = "Sıra sizde — hamlenizi yapın."
                    return

                turn = self.board.turn
                side_str = "white" if turn == chess.WHITE else "black"
                proc = self._white_proc if turn == chess.WHITE else self._black_proc
                eng_label = self.white_name if turn == chess.WHITE else self.black_name
                start_fen = self.start_fen
                moves_copy = list(self.moves_uci)
                movetime_ms = self.config["movetime_ms"]
                self._active_proc = proc

                self.live["thinking_side"] = side_str
                self.live["thinking_engine"] = eng_label
                self.live["depth"] = 0
                self.live["seldepth"] = 0
                self.live["nps"] = 0
                self.live["nodes"] = 0

            if proc is None:
                return

            def on_info(stats: Dict[str, Any]) -> None:
                with self.lock:
                    if my_epoch != self.epoch or self.status != "running":
                        return
                    st = stats["score_type"]
                    sv = stats["score_val"]
                    white_cp = (
                        (20000 - abs(sv) * 10 if sv > 0 else -20000 + abs(sv) * 10)
                        if st == "mate"
                        else sv
                    )
                    if turn == chess.BLACK:
                        white_cp = -white_cp
                        sv_disp = -sv
                    else:
                        sv_disp = sv
                    self.live["depth"] = stats["depth"]
                    self.live["seldepth"] = stats["seldepth"]
                    self.live["nps"] = stats["nps"]
                    self.live["nodes"] = stats["nodes"]
                    self.live["score_type"] = st
                    self.live["score_val"] = sv_disp
                    self.live["score_white_cp"] = white_cp
                    self.live["score_label"] = format_score_label(st, sv_disp)
                    self.live["pv_uci"] = stats["pv_uci"]

            bestmove, stats = proc.go_movetime(start_fen, moves_copy, movetime_ms, on_info)

            with self.lock:
                if my_epoch != self.epoch or self.status != "running":
                    return
                self._active_proc = None

                if bestmove in ("(none)", "0000", ""):
                    if not self._check_game_over_locked():
                        self.result = "0-1" if turn == chess.WHITE else "1-0"
                        self.termination = "Motor yasal hamle üretemedi."
                        self.status = "finished"
                    self.live["thinking_side"] = None
                    self.live["thinking_engine"] = None
                    return

                try:
                    mv = chess.Move.from_uci(bestmove)
                except ValueError:
                    self.status = "stopped"
                    self.termination = f"Geçersiz motor hamlesi: {bestmove}"
                    return

                if mv not in self.board.legal_moves:
                    self.status = "stopped"
                    self.termination = f"Yasal olmayan motor hamlesi: {bestmove}"
                    return

                move_num = self.board.fullmove_number
                san = self.board.san(mv)
                self.board.push(mv)
                self.moves_uci.append(mv.uci())
                ply = len(self.moves_uci)

                sac = stats.get("sac_info") or {}
                reason = sac.get("reason", "")
                played_mat = 0
                try:
                    played_mat = int(sac.get("played_mat", "0"))
                except ValueError:
                    played_mat = 0
                is_sac = (
                    sac.get("played_sac") == "true"
                    and played_mat >= 100
                    and reason not in REJECTED_REASONS
                )
                is_bril = (sac.get("brilliant_cand") == "true") and is_sac
                sac_type = sac.get("played_type", "none")
                risk_cat = sac.get("risk_cat", "none")
                sac_chain = sac.get("sac_chain", "none")

                st = stats.get("score_type", "cp")
                sv = stats.get("score_val", 0)
                white_cp = (
                    (20000 - abs(sv) * 10 if sv > 0 else -20000 + abs(sv) * 10)
                    if st == "mate"
                    else sv
                )
                if turn == chess.BLACK:
                    white_cp = -white_cp
                    sv_disp = -sv
                else:
                    sv_disp = sv
                score_label = format_score_label(st, sv_disp)

                entry = {
                    "ply": ply,
                    "move_num": move_num,
                    "side": side_str,
                    "uci": mv.uci(),
                    "san": san,
                    "fen_after": self.board.fen(),
                    "from_sq": chess.square_name(mv.from_square),
                    "to_sq": chess.square_name(mv.to_square),
                    "depth": stats.get("depth", 0),
                    "nps": stats.get("nps", 0),
                    "nodes": stats.get("nodes", 0),
                    "score_white_cp": white_cp,
                    "score_label": score_label,
                    "is_sacrifice": is_sac,
                    "sac_type": sac_type if is_sac else "none",
                    "sac_material": played_mat if is_sac else 0,
                    "risk_cat": risk_cat if is_sac else "none",
                    "is_brilliant_cand": is_bril,
                    "sac_chain": sac_chain if is_sac else "none",
                    "reason": reason,
                    "engine_name": eng_label,
                }
                self.history.append(entry)

                if is_sac:
                    self.sac_feed.append(
                        {
                            "ply": ply,
                            "move_num": move_num,
                            "side": side_str,
                            "san": san,
                            "uci": mv.uci(),
                            "sac_type": sac_type,
                            "sac_material": played_mat,
                            "risk_cat": risk_cat,
                            "is_brilliant_cand": is_bril,
                            "sac_chain": sac_chain,
                            "sac_score": sac.get("sac_score", "0"),
                            "sac_depth": sac.get("sac_depth", "0"),
                            "defense_status": sac.get("defense_status", "none"),
                            "best_defense": sac.get("best_defense", "none"),
                            "score_label": score_label,
                            "engine_name": eng_label,
                            "reason": reason,
                        }
                    )

                self.live["depth"] = stats.get("depth", 0)
                self.live["seldepth"] = stats.get("seldepth", 0)
                self.live["nps"] = stats.get("nps", 0)
                self.live["nodes"] = stats.get("nodes", 0)
                self.live["score_white_cp"] = white_cp
                self.live["score_label"] = score_label

                if self._check_game_over_locked():
                    self.live["thinking_side"] = None
                    self.live["thinking_engine"] = None
                    return

                if not self._is_engine_turn_locked():
                    self.live["thinking_side"] = None
                    self.live["thinking_engine"] = None
                    self.termination = "Sıra sizde — hamlenizi yapın."
                    return

            # Motor vs motor modunda arayüze nefes aldır
            time.sleep(0.03)

    def build_clean_pgn(self) -> str:
        with self.lock:
            game = chess.pgn.Game()
            game.headers["Event"] = "SacrificeFish Yerel Arayüz Maçı"
            game.headers["Site"] = "Yerel Bilgisayar"
            game.headers["Date"] = datetime.now().strftime("%Y.%m.%d")
            game.headers["White"] = self.white_name
            game.headers["Black"] = self.black_name
            game.headers["Result"] = self.result
            if self.start_fen != chess.STARTING_FEN:
                game.setup(chess.Board(self.start_fen))
            node = game
            board = chess.Board(self.start_fen)
            for uci in self.moves_uci:
                mv = chess.Move.from_uci(uci)
                if mv not in board.legal_moves:
                    break
                node = node.add_variation(mv)
                board.push(mv)
            exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=False)
            return game.accept(exporter) + "\n"

    def _legal_moves_map_locked(self) -> Dict[str, List[Dict[str, Optional[str]]]]:
        is_human_turn = (
            self.status == "running"
            and (
                (self.board.turn == chess.WHITE and self.white_is_human)
                or (self.board.turn == chess.BLACK and self.black_is_human)
            )
        )
        if not is_human_turn:
            return {}
        out: Dict[str, List[Dict[str, Optional[str]]]] = {}
        for mv in self.board.legal_moves:
            frm = chess.square_name(mv.from_square)
            to = chess.square_name(mv.to_square)
            promo = chess.piece_symbol(mv.promotion) if mv.promotion else None
            out.setdefault(frm, []).append({"to": to, "uci": mv.uci(), "promotion": promo})
        return out

    def get_state(self) -> Dict[str, Any]:
        with self.lock:
            in_check_sq = None
            if self.board.is_check():
                ksq = self.board.king(self.board.turn)
                if ksq is not None:
                    in_check_sq = chess.square_name(ksq)
            last_move = self.history[-1] if self.history else None
            bril_count = sum(1 for e in self.sac_feed if e["is_brilliant_cand"])
            return {
                "fen": self.board.fen(),
                "start_fen": self.start_fen,
                "turn": "white" if self.board.turn == chess.WHITE else "black",
                "status": self.status,
                "result": self.result,
                "termination": self.termination,
                "error": self.error_msg,
                "white_name": self.white_name,
                "black_name": self.black_name,
                "white_is_human": self.white_is_human,
                "black_is_human": self.black_is_human,
                "in_check_sq": in_check_sq,
                "last_move": last_move,
                "config": dict(self.config),
                "live": dict(self.live),
                "moves": list(self.history),
                "sacrifices": list(self.sac_feed),
                "sacrifice_count": len(self.sac_feed),
                "brilliant_count": bril_count,
                "legal_moves": self._legal_moves_map_locked(),
            }


CONTROLLER = GameController()


class RequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return  # Sessiz HTTP günlüğü

    def _send_bytes(self, body: bytes, content_type: str, status: int = 200, extra_headers: Optional[Dict[str, str]] = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, payload: Any, status: int = 200) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(data, "application/json; charset=utf-8", status=status)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _local_request(self) -> bool:
        """Refuse foreign Host/Origin headers (DNS rebinding and cross-site requests)."""
        local = ("127.0.0.1", "localhost", "[::1]")
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        origin = self.headers.get("Origin")
        if host in local and (not origin or urlparse(origin).hostname in ("127.0.0.1", "localhost", "::1")):
            return True
        self._send_json({"error": "Yalnızca yerel erişim"}, status=403)
        return False

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            html = INDEX_PATH.read_bytes()
            self._send_bytes(html, "text/html; charset=utf-8")
            return

        if not self._local_request():
            return

        if path == "/analysis":
            self._send_bytes((GUI_DIR / "analysis.html").read_bytes(), "text/html; charset=utf-8")
            return

        if path == "/api/tournaments":
            self._send_json(analysis.tournaments())
            return

        if path == "/api/engines":
            self._send_json(
                {
                    "sac_engines": CONTROLLER.sac_engines,
                    "opp_engines": CONTROLLER.opp_engines,
                    "all_engines": list(CONTROLLER.engine_map.values()),
                    "strength_presets": STRENGTH_PRESETS,
                    "sac_modes": SACRIFICE_MODES,
                }
            )
            return

        if path == "/api/state":
            self._send_json(CONTROLLER.get_state())
            return

        if path == "/api/pgn":
            pgn = CONTROLLER.build_clean_pgn()
            extra = {}
            if qs.get("download", ["0"])[0] == "1":
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                extra["Content-Disposition"] = f'attachment; filename="sacrificefish_{ts}.pgn"'
            self._send_bytes(pgn.encode("utf-8"), "text/plain; charset=utf-8", extra_headers=extra)
            return

        self._send_json({"error": "Bulunamadı"}, status=404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if not self._local_request():
            return
        try:
            body = self._read_json()
        except Exception as exc:
            self._send_json({"ok": False, "error": f"JSON hatası: {exc}"}, status=400)
            return

        if path in ("/api/analyze", "/api/report", "/api/import_pgn"):
            exe = next((e["exe"] for e in CONTROLLER.sac_engines if e["id"] == "sf_200b2"), None)
            if exe is None:
                self._send_json({"ok": False, "error": "2.0.0-beta2 motoru bulunamadı"}, status=400)
                return
            res = analysis.handle_post(path, body, exe)
            self._send_json(res, status=200 if res.get("ok") else 400)
            return

        if path == "/api/start":
            res = CONTROLLER.start_game(body)
            self._send_json(res, status=200 if res.get("ok") else 400)
            return

        if path == "/api/stop":
            state = CONTROLLER.stop_game()
            self._send_json({"ok": True, "state": state})
            return

        if path == "/api/restart":
            res = CONTROLLER.restart_game()
            self._send_json(res, status=200 if res.get("ok") else 400)
            return

        if path == "/api/human_move":
            res = CONTROLLER.submit_human_move(str(body.get("uci", "")))
            self._send_json(res, status=200 if res.get("ok") else 400)
            return

        if path == "/api/random_opponent":
            try:
                chosen = CONTROLLER.pick_random_opponent()
                self._send_json({"ok": True, "opponent": chosen})
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=500)
            return

        self._send_json({"error": "Bulunamadı"}, status=404)


def main() -> int:
    ap = argparse.ArgumentParser(description="SacrificeFish 2.0 beta Yerel Satranç Arayüzü")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="Tarayıcıyı otomatik aç")
    ap.add_argument("--no-browser", action="store_true", help="Tarayıcı açma")
    args = ap.parse_args()

    atexit.register(CONTROLLER.shutdown)

    def _sig_handler(_signum, _frame) -> None:
        CONTROLLER.shutdown()
        sys.exit(0)

    for sig_name in ("SIGINT", "SIGTERM"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _sig_handler)
            except Exception:
                pass

    # The GUI controls local engine processes: only loopback addresses are allowed.
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        print("Güvenlik: arayüz yalnızca yerel adreste (127.0.0.1) çalışır.", file=sys.stderr)
        return 2

    server = ThreadingHTTPServer((args.host, args.port), RequestHandler)
    url = f"http://{args.host}:{args.port}/"
    print(f"SacrificeFish 2.0 beta2 Yerel Arayüz çalışıyor: {url}", flush=True)
    print("Kapatmak için Ctrl+C tuşlayın.", flush=True)

    if args.open and not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        CONTROLLER.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
