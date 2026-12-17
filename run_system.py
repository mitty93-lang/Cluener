#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
  CLUENER — Unified Replicator System
================================================================================
  Created by Adam Joseph Rivers, Founder & CEO of Synthicsoft Labs
  https://synthicsoftlabs.com

  Open-source free enterprise tool.
  Attribution to Synthicsoft Labs and Adam Joseph Rivers MUST be retained
  and remain publicly prominent in all use, distribution, and derivatives.
================================================================================
"""
from __future__ import annotations

import runpy
import sys
import os
import traceback
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Tuple

ROOT = Path(__file__).resolve().parent

# ---------------------------------------------------------------------------
# Attribution (required, always visible)
# ---------------------------------------------------------------------------
ATTRIBUTION = """
--------------------------------------------------------------------------------
  CLUENER  ·  Synthicsoft Labs  ·  https://synthicsoftlabs.com
  Created by Adam Joseph Rivers, Founder & CEO
  Open-source free enterprise tool — attribution required and must remain
  publicly prominent in all use, copies, and derivative works.
--------------------------------------------------------------------------------
"""

BANNER = r"""
   ____  _                             
  / ___| | _   _  ___ _ __   ___ _ __  
 | |    | | | | |/ _ \ '_ \ / _ \ '__| 
 | |___ | | |_| |  __/ | | |  __/ |    
  \____|_| \__,_|\___|_| |_|\___|_|    
                                       
  Get a clue. Clone with care.
  Unified Replicator System
"""

COMPONENTS = {
    "clue-ner": ROOT / "Clue-ner.py",
    "clue-ner-v2": ROOT / "Clue-ner-v2.py",
    "cluener": ROOT / "CluenerTest.py",
    "cluener-test": ROOT / "CluenerTest.py",
}

# Prefer CluenerTest for multi-format; fall back to Clue-ner-v2 for GGUF-only paths
PRIMARY_LOCAL = "cluener"
FALLBACK_LOCAL = "clue-ner-v2"


def _print_attribution() -> None:
    print(ATTRIBUTION)


def _print_banner() -> None:
    print(BANNER)
    _print_attribution()


def _help_short() -> None:
    _print_banner()
    print(
        """
QUICK START (pick one)

  1) Copy a model file you already have on your computer
       python run_system.py copy  path/to/model.gguf

  2) Copy into a folder you choose
       python run_system.py copy  path/to/model.gguf  path/to/output_folder

  3) Download from a public URL, then copy locally
       python run_system.py download  https://example.com/model.gguf

  4) Inspect a file (no copy written)
       python run_system.py inspect  path/to/model.gguf

  5) Advanced / component-level control
       python run_system.py --help-full

Need more detail?  Run:  python run_system.py --help
                       or python run_system.py --help-full
""".strip()
    )


def _help_full() -> None:
    _print_banner()
    print(
        """
WHAT THIS TOOL DOES
  Cluener makes an exact copy of supported AI model files (byte-for-byte when
  possible) and can report what is inside them. It is built for reliability:
  more than one internal engine can do the work, so a single failure does not
  stop the job.

SUPPORTED FORMS (via CluenerTest / multi-format engine)
  • GGUF          • SafeTensors     • PyTorch zip (.pt/.pth/.bin)
  • NumPy .npy    • NumPy .npz      • Keras zip
  • ONNX / protobuf                 • Generic zip / binary fallback

THE THREE ENGINES (original scripts — not modified by this launcher)
  clue-ner       Clue-ner.py       Live in-memory model → GGUF writer
  clue-ner-v2    Clue-ner-v2.py    GGUF extract / extrapolate / clone / remote
  cluener        CluenerTest.py    Multi-format ModelReplicator (preferred)

FRIENDLY COMMANDS
  copy <file> [out]         Exact local replication (redundant engines)
  download <url> [out]      Remote fetch + local replication
  inspect <file>            Structure report only (no output file)
  all-local <file> [out]    Run clue-ner-v2 and cluener back-to-back
  menu                      Interactive menu for less technical users

COMPONENT COMMANDS (pass-through to each original script)
  python run_system.py clue-ner
  python run_system.py clue-ner-v2 <model.gguf> [output.gguf]
  python run_system.py clue-ner-v2 --remote <url> [output]
  python run_system.py clue-ner-v2 --autonomous <model.gguf> [output_dir]
  python run_system.py cluener <model-file> [output]
  python run_system.py cluener --remote <url> [output]
  python run_system.py cluener --autonomous <model-file> [output_dir]
  python run_system.py cluener --inspect <model-file>

HELP
  --help / -h / help        Short guide
  --help-full               This full guide
  --version                 Version and attribution
  --attribution             Print required attribution only

EXIT CODES
  0   Success (continuity preserved where applicable)
  1   Usage / user error
  2   Replication attempted but continuity not verified
  3   All engines failed (see log messages)

ATTRIBUTION (REQUIRED)
  Cluener is an open-source free enterprise tool from Synthicsoft Labs.
  Creator: Adam Joseph Rivers, Founder & CEO — https://synthicsoftlabs.com
  You must keep this attribution visible in all use, distribution, and
  derivative works. Removing or obscuring attribution is not permitted.
""".strip()
    )


def _version() -> None:
    _print_attribution()
    print("Cluener Unified Replicator System")
    print("Engines: Clue-ner.py | Clue-ner-v2.py | CluenerTest.py")
    print("Launcher: run_system.py (wiring only; engines unmodified)")
    print(f"Root: {ROOT}")


def _ensure_component(name: str) -> Path:
    path = COMPONENTS.get(name)
    if path is None or not path.is_file():
        raise FileNotFoundError(
            f"Component '{name}' is missing at {path}. "
            f"Restore the original file next to run_system.py and try again."
        )
    return path


def _run(script: Path, argv_tail: List[str]) -> int:
    """Run one original script as __main__ with the given args."""
    old_argv = sys.argv[:]
    sys.argv = [str(script)] + argv_tail
    try:
        runpy.run_path(str(script), run_name="__main__")
        return 0
    except SystemExit as e:
        code = e.code
        if code is None:
            return 0
        if isinstance(code, int):
            return code
        return 1
    except Exception as e:
        print(f"\n[SYSTEM] Engine error while running {script.name}:")
        print(f"  {type(e).__name__}: {e}")
        traceback.print_exc()
        return 3
    finally:
        sys.argv = old_argv


def _resolve_out_file(source: Path, output: Optional[str], tag: str) -> Path:
    """Build a concrete output file path (never a bare directory)."""
    if output is None:
        dest_dir = ROOT / "output"
        dest_dir.mkdir(parents=True, exist_ok=True)
        return dest_dir / f"{source.stem}_{tag}_replica{source.suffix}"
    p = Path(output)
    if p.is_dir() or str(output).endswith(("/", "\\")) or p.suffix == "":
        p.mkdir(parents=True, exist_ok=True)
        return p / f"{source.stem}_{tag}_replica{source.suffix}"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _copy_redundant(model: str, output: Optional[str]) -> int:
    """
    Zero single-point-of-failure local copy:
      1) Prefer CluenerTest (multi-format)
      2) On failure, fall back to Clue-ner-v2 (GGUF-oriented)
    Both may also be run in all-local mode for dual verification.
    """
    src = Path(model)
    if not src.is_file():
        print(f"[SYSTEM] File not found: {model}")
        print("  Check the path and try again. Example:")
        print("    python run_system.py copy my_model.gguf")
        return 1

    _print_attribution()
    print(f"[SYSTEM] Source: {src}")
    print(f"[SYSTEM] Starting redundant replication at {datetime.now().isoformat()}")

    results: List[Tuple[str, int, Path]] = []

    # Engine 1 — multi-format
    try:
        eng1 = _ensure_component(PRIMARY_LOCAL)
        out1 = _resolve_out_file(src, output, "cluener")
        print("=" * 72)
        print(f"[SYSTEM] Engine 1/2: {eng1.name} → {out1.name}")
        print("=" * 72)
        code1 = _run(eng1, [str(src), str(out1)])
        results.append((eng1.name, code1, out1))
    except Exception as e:
        print(f"[SYSTEM] Engine 1 could not start: {e}")
        results.append((PRIMARY_LOCAL, 3, Path(".")))

    # Engine 2 — GGUF-focused fallback / redundancy
    try:
        eng2 = _ensure_component(FALLBACK_LOCAL)
        out2 = _resolve_out_file(src, output, "v2")
        print("=" * 72)
        print(f"[SYSTEM] Engine 2/2: {eng2.name} → {out2.name}")
        print("=" * 72)
        code2 = _run(eng2, [str(src), str(out2)])
        results.append((eng2.name, code2, out2))
    except Exception as e:
        print(f"[SYSTEM] Engine 2 could not start: {e}")
        results.append((FALLBACK_LOCAL, 3, Path(".")))

    ok = [r for r in results if r[1] == 0]
    print("=" * 72)
    print("[SYSTEM] Redundant run summary")
    for name, code, path in results:
        status = "OK" if code == 0 else f"FAILED (code {code})"
        print(f"  {name}: {status}  →  {path}")
    print("=" * 72)

    if ok:
        print("[SYSTEM] At least one engine succeeded. Continuity path available.")
        _print_attribution()
        return 0
    print("[SYSTEM] All engines failed. See messages above for details.")
    print("  Tips: confirm the file is a supported model format; try --inspect;")
    print("        ensure you have write permission to the output location.")
    _print_attribution()
    return 3


def _all_local(model: str, output_dir: Optional[str]) -> int:
    return _copy_redundant(model, output_dir)


def _download(url: str, output: Optional[str]) -> int:
    """Remote path with redundancy: CluenerTest first, then Clue-ner-v2."""
    _print_attribution()
    print(f"[SYSTEM] Remote source: {url}")

    codes = []
    # Engine 1
    try:
        eng1 = _ensure_component(PRIMARY_LOCAL)
        args = ["--remote", url]
        if output:
            args.append(output)
        print("=" * 72)
        print(f"[SYSTEM] Remote engine 1/2: {eng1.name}")
        print("=" * 72)
        codes.append(_run(eng1, args))
        if codes[-1] == 0:
            _print_attribution()
            return 0
    except Exception as e:
        print(f"[SYSTEM] Remote engine 1 failed to start: {e}")
        codes.append(3)

    # Engine 2
    try:
        eng2 = _ensure_component(FALLBACK_LOCAL)
        args = ["--remote", url]
        if output:
            args.append(output)
        print("=" * 72)
        print(f"[SYSTEM] Remote engine 2/2: {eng2.name}")
        print("=" * 72)
        codes.append(_run(eng2, args))
        if codes[-1] == 0:
            _print_attribution()
            return 0
    except Exception as e:
        print(f"[SYSTEM] Remote engine 2 failed to start: {e}")
        codes.append(3)

    print("[SYSTEM] Remote replication failed on all engines.")
    _print_attribution()
    return 3


def _inspect(path: str) -> int:
    _print_attribution()
    if not Path(path).is_file():
        print(f"[SYSTEM] File not found: {path}")
        return 1
    try:
        eng = _ensure_component("cluener")
        return _run(eng, ["--inspect", path])
    except Exception as e:
        print(f"[SYSTEM] Inspect failed: {e}")
        return 3


def _menu() -> int:
    """Simple interactive menu for less technical users."""
    _print_banner()
    print(
        """
What would you like to do?

  [1]  Copy a model file on this computer
  [2]  Download a model from a URL, then copy it
  [3]  Inspect a model file (no copy)
  [4]  Show full help
  [5]  Show attribution
  [0]  Exit
"""
    )
    try:
        choice = input("Enter a number: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\n[SYSTEM] Cancelled.")
        return 1

    if choice == "0":
        return 0
    if choice == "4":
        _help_full()
        return 0
    if choice == "5":
        _print_attribution()
        return 0
    if choice == "1":
        path = input("Path to model file: ").strip().strip('"')
        out = input("Output folder or file (leave blank for ./output): ").strip().strip('"')
        return _copy_redundant(path, out or None)
    if choice == "2":
        url = input("URL: ").strip()
        out = input("Output folder or file (leave blank for default): ").strip().strip('"')
        return _download(url, out or None)
    if choice == "3":
        path = input("Path to model file: ").strip().strip('"')
        return _inspect(path)
    print("[SYSTEM] Unknown choice. Run again and pick 0–5.")
    return 1


def main() -> int:
    # No-arg or help → friendly short help (not a hard failure for explorers)
    if len(sys.argv) < 2:
        _help_short()
        return 0

    cmd = sys.argv[1].lower()
    tail = sys.argv[2:]

    if cmd in ("-h", "--help", "help"):
        _help_short()
        return 0
    if cmd in ("--help-full", "help-full"):
        _help_full()
        return 0
    if cmd in ("--version", "version"):
        _version()
        return 0
    if cmd in ("--attribution", "attribution"):
        _print_attribution()
        return 0
    if cmd == "menu":
        return _menu()

    if cmd in ("copy", "replicate", "clone"):
        if not tail:
            print("[SYSTEM] Usage: python run_system.py copy <model-file> [output]")
            return 1
        return _copy_redundant(tail[0], tail[1] if len(tail) > 1 else None)

    if cmd in ("download", "remote"):
        if not tail:
            print("[SYSTEM] Usage: python run_system.py download <url> [output]")
            return 1
        return _download(tail[0], tail[1] if len(tail) > 1 else None)

    if cmd == "inspect":
        if not tail:
            print("[SYSTEM] Usage: python run_system.py inspect <model-file>")
            return 1
        return _inspect(tail[0])

    if cmd == "all-local":
        if not tail:
            print("[SYSTEM] Usage: python run_system.py all-local <model-file> [output_dir]")
            return 1
        return _all_local(tail[0], tail[1] if len(tail) > 1 else None)

    if cmd in COMPONENTS:
        try:
            script = _ensure_component(cmd)
        except FileNotFoundError as e:
            print(f"[SYSTEM] {e}")
            return 3
        _print_attribution()
        return _run(script, tail)

    # Path dropped on the launcher → treat as copy
    if Path(sys.argv[1]).exists():
        return _copy_redundant(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)

    print(f"[SYSTEM] Unknown command: {sys.argv[1]}")
    print("  Try:  python run_system.py --help")
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n[SYSTEM] Interrupted by user.")
        _print_attribution()
        sys.exit(1)
    except Exception as e:
        print(f"\n[SYSTEM] Unexpected error: {type(e).__name__}: {e}")
        traceback.print_exc()
        print("  The system tried to recover and report clearly. If this persists,")
        print("  run: python run_system.py --help-full")
        _print_attribution()
        sys.exit(3)
