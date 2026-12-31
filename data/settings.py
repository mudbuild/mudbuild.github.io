"""The settings of site.json, and the two checkouts the site is made from.

  tool   mudskipper: the documents, and the code that reads an entry, a build result and a `mud` command
  index  the mud index: the libraries, with their versions, notes and example programs (libraries/),
         the results of their builds (measured/), and its own reader (tools/library.py)

MUDSKIPPER and INDEX replace the two paths for one build, SITE_BASE the path the site is served under.
Importing this module makes the Python modules of both checkouts importable.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys

SITE = Path(__file__).resolve().parent.parent
_file = json.loads((SITE / "site.json").read_text(encoding="utf-8"))

TOOL = (SITE / os.environ.get("MUDSKIPPER", _file["tool"]["path"])).resolve()
INDEX = (SITE / os.environ.get("INDEX", _file["index"]["path"])).resolve()
SITE_URL, TOOL_URL, INDEX_URL = _file["url"], _file["tool"]["url"], _file["index"]["url"]

BASE = os.environ.get("SITE_BASE", _file["base"]).rstrip("/") + "/"
ORIGIN = _file["origin"]
WHOLE = ORIGIN + BASE


def require(checkout: Path, url: str, variable: str, *needed: str) -> None:
    missing = [name for name in needed if not (checkout / name).exists()]
    if missing:
        raise SystemExit(
            f"error: {checkout} is not a checkout of {url}: it has no {', '.join(missing)}\n"
            f"  help: clone it, and set {variable} to the folder"
        )


def one_tree() -> Path:
    """The two checkouts laid out as the tool's own generator (site/*.py) expects one, which has a
    copy of the index in index/. Its modules are copied, because each takes the folder above
    itself for the root; all else is linked."""
    tree = SITE / ".data" / "tree"
    if tree.exists():
        shutil.rmtree(tree)
    (tree / "site").mkdir(parents=True)
    for name in ("build.py", "libraries.py", "status.py"):
        shutil.copyfile(TOOL / "site" / name, tree / "site" / name)
    (tree / "index").symlink_to(INDEX)
    for name in ("src", "docs", "examples", "corpus", "README.md"):
        (tree / name).symlink_to(TOOL / name)
    return tree


require(TOOL, TOOL_URL, "MUDSKIPPER", "docs", "site/build.py", "site/libraries.py", "site/status.py", "README.md", "CHANGELOG.md", "LICENSE")
require(INDEX, INDEX_URL, "INDEX", "libraries", "measured/results.json", "tools/library.py")
sys.path[:0] = [str(one_tree() / "site"), str(INDEX / "tools")]
