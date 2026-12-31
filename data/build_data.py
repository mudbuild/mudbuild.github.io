#!/usr/bin/env python3
"""Writes what the pages are made from into .data/, before Astro builds them.

  python3 data/build_data.py

  .data/libraries/<name>.json   what the site says of a library; also served beside its page
  .data/search.json             the index of the library search
  .data/docs.json               the user documents, in the order of the navigation
  .data/facts.json              what the landing page and the foot of the pages state: the number of
                                libraries, the version, the install commands, the licence
  .data/build.json              the commits all of it comes from; served as /build.json
  .data/llms.txt                the list of pages, served as /llms.txt
"""

from __future__ import annotations

from datetime import UTC, datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any

from settings import INDEX, INDEX_URL, SITE, SITE_URL, TOOL, TOOL_URL, WHOLE  # first: it finds the checkouts
import build  # the tool's site/build.py, which lists the user documents
from library_data import Registry

OUT = SITE / ".data"

# The documents, in the order of the sidebar. Those of the group "" stand after the others.
NAVIGATION = {
    "Start here": ["index", "getting-started", "new-project", "dependencies", "examples"],
    "Guides": [
        "adding-libraries", "from-machine", "library-settings", "build-cmake", "editors", "workspaces", "cross-platform", "cross-compile",
        "continuous-integration", "library-authors",
    ],
    "CMake": ["adopting", "cmake-projects"],
    "Troubleshooting": ["troubleshooting", "troubleshooting-libraries", "troubleshooting-cmake"],
    "Reference": ["manifest", "recipes", "commands", "environment", "lockfile", "platforms", "compilers", "install", "contributing-to-index"],
    "": ["how-it-works", "limits", "for-contributors"],
}


def navigation() -> list[dict[str, str]]:
    """The documents of the tool's own list. One that NAVIGATION does not have yet goes to the end of
    its group there, so that a new document does not stop the site."""
    pages = {slug: {"slug": slug, "title": title, "description": about} for slug, title, about, _ in build.USER_PAGES}
    groups = {group: [slug for slug in slugs if slug in pages] for group, slugs in NAVIGATION.items()}
    placed = {slug for slugs in NAVIGATION.values() for slug in slugs}
    for slug, _, _, group in build.USER_PAGES:
        if slug not in placed:
            groups[group if group in groups else ""].append(slug)
    return [{**pages[slug], "group": group} for group, slugs in groups.items() for slug in slugs]


def read_tool(name: str) -> str:
    return (TOOL / name).read_text(encoding="utf-8")


def newest_version() -> str:
    """The newest version in the tool's changelog."""
    found = re.search(r"^## (\d+\.\d+\.\d+)$", read_tool("CHANGELOG.md"), re.M)
    if not found:
        raise SystemExit("error: mudskipper's CHANGELOG.md has no heading like `## 0.1.0`, which the site takes the version from")
    return found.group(1)


def install_commands() -> dict[str, Any]:
    """The commands that install `mud`, wherever the tool's README.md has them."""
    readme = read_tool("README.md")

    def commands(start: str) -> list[str]:
        found = list(dict.fromkeys(re.findall(rf"(?:^|`)({start}[^`\n]*)", readme, re.M)))
        if not found:
            raise SystemExit(f"error: mudskipper's README.md has no command that begins with `{start}`, which the landing page shows")
        return found

    return {
        "unix": {"script": commands("curl ")[0], "manager": "Homebrew", "commands": commands("brew install ")},
        "windows": {"script": commands("irm ")[0], "manager": "Scoop", "commands": commands("scoop bucket add ") + commands("scoop install ")},
    }


def licence() -> dict[str, str]:
    if not read_tool("LICENSE").startswith("MIT License\n"):
        raise SystemExit("error: mudskipper's LICENSE does not begin with `MIT License`, and the foot of every page says that it is")
    return {"name": "MIT", "url": f"{TOOL_URL}/blob/main/LICENSE"}


def sources() -> dict[str, Any]:
    """The commits the site is made from, which the workflow compares with the newest ones, and the
    time: SOURCE_DATE_EPOCH, or else that of the newest commit, so that the same sources always
    give the same files."""
    def head(folder: Path) -> list[str]:
        return subprocess.run(["git", "log", "-1", "--format=%H %ct"], cwd=folder, check=True, capture_output=True, text=True).stdout.split()

    found = {name: (url, *head(folder)) for name, url, folder in (("site", SITE_URL, SITE), ("tool", TOOL_URL, TOOL), ("index", INDEX_URL, INDEX))}
    time = int(os.environ.get("SOURCE_DATE_EPOCH") or max(int(seconds) for _, _, seconds in found.values()))
    return {
        "built": datetime.fromtimestamp(time, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **{name: {"repository": url, "commit": commit} for name, (url, commit, _) in found.items()},
    }


def llms_text(libraries: list[dict[str, Any]]) -> str:
    lines = [
        "# mudskipper (mud)", "",
        "> Build tool for C and C++. A project is a short mud.toml that names its libraries; no CMake to write.", "",
        "## Documentation", "",
    ]
    lines += [f"- [{title}]({WHOLE}docs/{'' if slug == 'index' else slug + '/'}): {about}" for slug, title, about, _ in build.USER_PAGES]
    lines += [
        "", "## Libraries", "",
        "Each file is JSON: the lines to type, the names the library answers to, what the default build has, "
        "what to add for more, the systems it works on, its versions and its recipe. "
        "The page for a person is at the same address with `/` in place of `.json`.", "",
    ]
    for data in libraries:
        works = [p["name"] for p in data["platforms"] if p["state"] == "pass"]
        said = f"{data['version']}; {data['description'].rstrip('.')}; " + (f"works on {', '.join(works)}" if works else "not known to work on any system")
        lines.append(f"- [{data['name']}]({WHOLE}lib/{data['name']}.json): {said}")
    return "\n".join(lines) + "\n"


def write_json(name: str, value: Any, indent: int | None = 1) -> None:
    separators = None if indent else (",", ":")
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=indent, separators=separators) + "\n", encoding="utf-8")


def main() -> int:
    shutil.rmtree(OUT / "libraries", ignore_errors=True)
    (OUT / "libraries").mkdir(parents=True)
    registry = Registry()
    libraries = [registry.library(name) for name in registry.libraries]
    for data in libraries:
        write_json(f"libraries/{data['name']}.json", data)
    write_json("search.json", [registry.search_record(data) for data in libraries], indent=None)
    write_json("docs.json", navigation())
    write_json("facts.json", {"libraries": len(libraries), "version": newest_version(), "install": install_commands(), "licence": licence()})
    write_json("build.json", sources())
    (OUT / "llms.txt").write_text(llms_text(libraries), encoding="utf-8")
    print(f"{len(libraries)} libraries, {sum(len(data['versions']) for data in libraries)} versions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
