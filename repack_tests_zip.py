#!/usr/bin/env python3
"""Rebuild RC2/app/tests.zip from RC2 copy 3/app/tests (exclude node_modules)."""
from __future__ import annotations

import zipfile
from pathlib import Path

# This file lives in Outlier/RC2/; test sources live in sibling Outlier/RC2 copy 3/app/tests.
RC2 = Path(__file__).resolve().parent
WORKSPACE = RC2.parent
SRC = WORKSPACE / "RC2 copy 3" / "app" / "tests"
OUT = RC2 / "app" / "tests.zip"
SKIP = {"node_modules", ".DS_Store"}


def main() -> None:
    if not SRC.is_dir():
        raise SystemExit(f"Missing source tests dir: {SRC}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in SRC.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(SRC)
            if any(p in SKIP for p in rel.parts):
                continue
            arc = Path("tests") / rel
            zf.write(path, arc.as_posix())
    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
