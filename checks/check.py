#!/usr/bin/env python3
"""Checks the built site in dist/ and exits with 1 when something is wrong.

  python3 checks/check.py

- Every link of every page, and of llms.txt, leads to a file and an anchor that exist, under the
  base path the site was built for; nothing is loaded from elsewhere.
- Every library has its page, its JSON and its line in llms.txt, with a description, a category of
  the fixed list and a licence, and the JSON says of each system what the mud index says.
- Every `mud` command shown is one (the check of site/build.py), and `mud add <name>` on the site's
  own pages names a library of the mud index, and a version that is not withdrawn.
- What the landing page shows of a terminal and of a program is in the tool's documents, its
  libraries are in the mud index, and no number is typed into its text.
- A command that installs `mud` is one of the tool's README.md.
- The site's own pages use no word of how the tool is tested.
- Pages: one h1, headings in order, ids once, a name for every control; colours with contrast.
"""

from __future__ import annotations

from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shlex
import sys
import tomllib
from urllib.parse import unquote, urlsplit

SITE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SITE / "data"))
from settings import BASE, INDEX, WHOLE  # noqa: E402  (first: it finds the checkouts)
import library as index_reader  # noqa: E402  (the mud index's own reader)
import build  # noqa: E402
from notes import CATEGORIES  # noqa: E402
from status import REPO_ROOT, SYSTEMS, digest, load_status, load_tree  # noqa: E402

DIST = SITE / "dist"


APART = {"code", "pre", "script", "style"}


class Page(HTMLParser):
    def __init__(self, path: Path) -> None:
        super().__init__()
        self.path = path
        self.name = path.relative_to(DIST).as_posix()
        self.ids: list[str] = []
        self.links: list[str] = []
        self.loads: list[str] = []
        self.headings: list[int] = []
        self.unnamed: list[str] = []
        self.code: list[str] = []
        self.open: list[list] = []  # controls and code being read: [tag, text, named]
        self.depth_label = 0
        self.words: list[str] = []  # the text that is not code
        self.apart = 0
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = {k: v or "" for k, v in attrs}
        self.apart += tag in APART
        if given.get("id"):
            self.ids.append(given["id"])
        if tag == "a" and "href" in given:
            self.links.append(given["href"])
        if tag == "link" and given.get("rel") not in ("canonical",) and "href" in given:
            self.loads.append(given["href"])
        if tag in ("script", "img", "iframe", "source") and "src" in given:
            self.loads.append(given["src"])
        if re.fullmatch(r"h[1-6]", tag):
            self.headings.append(int(tag[1]))
        if tag == "img" and "alt" not in given:
            self.unnamed.append("img")
        if tag == "label":
            self.depth_label += 1
        named = bool(given.get("aria-label") or given.get("aria-labelledby") or given.get("title"))
        if tag in ("input", "select") and given.get("type") != "hidden" and not named and not self.depth_label:
            self.unnamed.append(tag)
        if tag in ("a", "button", "code", "pre"):
            self.open.append([tag, "", named])
        if tag == "div" and "ec-line" in given.get("class", ""):
            for item in self.open:
                item[1] += "\n"

    def handle_endtag(self, tag: str) -> None:
        self.apart -= tag in APART
        if tag == "label":
            self.depth_label -= 1
        if self.open and self.open[-1][0] == tag:
            _, text, named = self.open.pop()
            if tag in ("a", "button") and not named and not text.strip():
                self.unnamed.append(tag)
            if tag == "code":
                self.code.append(text)

    def handle_data(self, data: str) -> None:
        if not self.apart:
            self.words.append(data)
        for item in self.open:
            item[1] += data


def check_links(pages: dict[Path, Page]) -> list[str]:
    errors, count = [], 0
    ids = {path: set(page.ids) for path, page in pages.items()}

    def resolve(where: str, folder: Path, ref: str) -> None:
        if ref.startswith(WHOLE):
            ref = BASE + ref[len(WHOLE):]
        parts = urlsplit(ref)
        if parts.scheme or parts.netloc:
            return
        if parts.path.startswith("/"):
            if not parts.path.startswith(BASE):
                errors.append(f"{where}: `{ref}` is outside the base path {BASE}")
                return
            target = DIST / unquote(parts.path[len(BASE):])
        else:
            target = folder / unquote(parts.path) if parts.path else None
        if target is None:
            target = DIST / where
        elif parts.path.endswith("/") or target.resolve() == DIST:
            target = target / "index.html"
        target = target.resolve()
        if not target.is_relative_to(DIST) or not target.is_file():
            errors.append(f"{where}: `{ref}` leads nowhere")
        elif parts.fragment and target in ids and unquote(parts.fragment) not in ids[target]:
            errors.append(f"{where}: `{ref}`: no such anchor")

    for path, page in pages.items():
        for ref in page.links + page.loads:
            count += 1
            if page.name != "404.html" and ref.startswith("/"):
                errors.append(f"{page.name}: `{ref}` is not relative")
            resolve(page.name, path.parent, ref)
        for ref in page.loads:
            if urlsplit(ref).netloc:
                errors.append(f"{page.name}: loads {ref} from elsewhere")
    for ref in re.findall(r"\]\(([^)]+)\)", (DIST / "llms.txt").read_text(encoding="utf-8")):
        count += 1
        if not ref.startswith(WHOLE):
            errors.append(f"llms.txt: `{ref}` is not an address of the site")
        resolve("llms.txt", DIST, ref)
    for css in DIST.glob("_astro/*.css"):
        if re.search(r"url\(\s*[\"']?https?:|@import", css.read_text(encoding="utf-8")):
            errors.append(f"{css.name}: loads something from elsewhere")
    print(f"{len(pages)} pages, {count} links")
    return errors


def check_libraries() -> list[str]:
    errors = []
    status, tree, known = load_status()["libraries"], load_tree(REPO_ROOT), index_reader.load_index(INDEX)
    llms = (DIST / "llms.txt").read_text(encoding="utf-8")
    index = json.loads((DIST / "library-index.js").read_text(encoding="utf-8").removeprefix("mudLibraries=").strip().rstrip(";"))
    if sorted(r["n"] for r in index) != sorted(tree):
        errors.append("library-index.js: its names are not those of the mud index")
    letters = {r["n"]: r["s"] for r in index}
    for name, (entry, program) in tree.items():
        if not (DIST / "lib" / name / "index.html").is_file():
            errors.append(f"lib/{name}/: no page")
        try:
            data = json.loads((DIST / "lib" / f"{name}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            errors.append(f"lib/{name}.json: {exc}")
            continue
        if not data["description"]:
            errors.append(f"{name}: no description in its library.toml")
        if not data["categories"] or set(data["categories"]) - set(CATEGORIES):
            errors.append(f"{name}: no category of the list in data/notes.py")
        if not data["licence"]:
            errors.append(f"{name}: no licence in its library.toml")
        if {v["version"]: v["withdrawn"] for v in data["versions"]} != {v.version: v.withdrawn for v in known[name].versions}:
            errors.append(f"lib/{name}: its versions, or why one is withdrawn, are not those of the mud index")
        for i, system in enumerate(SYSTEMS):
            found = status.get(name, {}).get(str(entry["version"]), {}).get(system)
            works = bool(
                found and found["result"] == "pass" and found["of"] == digest(entry, program, system)
                and system in entry.get("systems", SYSTEMS)
            )
            if (data["platforms"][i]["state"] == "pass") != works or (letters[name][i] == "p") != works:
                errors.append(f"lib/{name}: what it says of {system} is not what was measured")
        if f"({WHOLE}lib/{name}.json)" not in llms:
            errors.append(f"llms.txt: does not name {name}")
    print(f"{len(tree)} libraries")
    return errors


def check_commands(pages: dict[Path, Page]) -> list[str]:
    errors, count = build.check_mud_sessions(), 0
    real, known = build.parse_real_mud_commands(), index_reader.load_index(INDEX)
    for page in pages.values():
        ours = not page.name.startswith("docs/")
        for code in page.code:
            # In a session the lines after `$` are commands; other code is one when it begins with it.
            lines = [line.strip()[2:] for line in code.splitlines() if line.strip().startswith("$ ")]
            if not lines and "\n" not in code.strip() and code.startswith("mud "):
                lines = [code]
            for line in lines:
                for part in re.split(r"\|\||&&|[|;]", line):
                    try:
                        words = shlex.split(re.sub(r"<[^>]*>", "PLACEHOLDER", part), comments=True)
                    except ValueError:
                        words = part.split()
                    if words[:1] != ["mud"]:
                        continue
                    count += 1
                    # The documents also have `mud <command> --help`, a pattern of commands, and
                    # `mud store 1.4`, which `mud status` prints.
                    if words[1:2] == ["PLACEHOLDER"] or (not ours and words[1:2] == ["store"]):
                        continue
                    error = build._validate_mud_tokens(words[1:], real)
                    if error:
                        errors.append(f"{page.name}: {error} (in `{line}`)")
                    if ours and words[1:2] == ["add"] and len(words) == 3 and words[2] != "PLACEHOLDER":
                        name, _, version = words[2].partition("@")
                        found = known.get(name) and (known[name].find(version) if version else known[name].newest)
                        if not found or found.withdrawn:
                            errors.append(f"{page.name}: `{line}`: the mud index has no such library or version to add")
    print(f"{count} mud commands on the pages")
    return errors


def check_landing() -> list[str]:
    """What the landing page shows, against the tool's documents and the mud index."""
    errors = []
    source = (SITE / "src" / "pages" / "index.astro").read_text(encoding="utf-8")
    documents = {path.name: path.read_text(encoding="utf-8") for path in [REPO_ROOT / "README.md", *sorted((REPO_ROOT / "docs").glob("*.md"))]}

    def template(name: str) -> str:
        return re.search(rf"\b{name}(?: =|:) `((?:[^`\\]|\\.)*)`", source).group(1).replace("\\`", "`").replace("\\\\", "\\")

    # A session leaves lines out: those it has are in one document, in the same order.
    names = re.findall(r"^\t(\w+): `", source, re.M)
    if not names:
        errors.append("index.astro: no terminal session found: is `sessions` still where they are?")
    for name in names:
        lines = template(name).splitlines()

        def shown_in(text: str) -> bool:
            rest = iter(text.splitlines())
            return all(line in rest for line in lines)

        if not any(shown_in(text) for text in documents.values()):
            errors.append(f"index.astro: no document has the lines of `{name}`, in this order:\n    " + "\n    ".join(lines))
    if not any(template("program") in text for text in documents.values()):
        errors.append("index.astro: no document has the program of the landing page")

    known = index_reader.load_index(INDEX)
    for name, version in tomllib.loads(template("manifest"))["dependencies"].items():
        found = known.get(name) and known[name].find(version)
        if not found or found.withdrawn:
            errors.append(f"index.astro: its mud.toml has {name} {version}, which the mud index does not offer")

    # A number would go stale, unless it is part of a name or of the version that changes nothing any more.
    markup = re.sub(r"\{[^{}]*\}", "", source.split("---", 2)[2])
    for text in re.findall(r">([^<>{}]+)<", markup):
        if re.search(r"\d", re.sub(r"C\+\+20|before 1\.0", "", text)):
            errors.append(f"index.astro: a number is typed in `{' '.join(text.split())}`: take it from .data/facts.json")
    return errors


def check_install(pages: dict[Path, Page]) -> list[str]:
    """The commands that install mud on the site's own pages are those of the tool's README.md."""
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    errors = []
    for page in pages.values():
        if page.name.startswith("docs/"):
            continue
        codes = [re.sub(r"^(PS>|\$) ", "", " ".join(code.split())) for code in page.code]
        shown = {code for code in codes if "/install." in code or re.match(r"(brew|scoop) .*\bmud\b", code)}
        errors += [f"{page.name}: installs mud with `{code}`, which mudskipper's README.md does not have" for code in sorted(shown) if code not in readme]
        if page.name == "index.html" and not shown:
            errors.append("index.html: does not say how to install mud")
    return errors


# Words of how the tool is tested, which say nothing to somebody who comes to use it.
INSIDE = re.compile(r"\b(corpus|measured|unseen|never seen|held[- ]out|trials?|sweeps?|from the notes)\b", re.I)


def check_words(pages: dict[Path, Page]) -> list[str]:
    errors, known = [], index_reader.load_index(INDEX)
    for page in pages.values():
        if page.name.startswith("docs/"):
            continue
        text = " ".join(" ".join(page.words).split())
        # The words of a note are the mud index's own.
        library = re.fullmatch(r"lib/([^/]+)/index\.html", page.name)
        if library and any(INSIDE.search(version.notes) for version in known[library.group(1)].versions):
            continue
        for found in INSIDE.finditer(text):
            near = text[max(0, found.start() - 40):found.end() + 40]
            errors.append(f"{page.name}: `{found.group(0)}` is a word of how mud is tested: `{near}`")
    return errors


def luminance(colour: str) -> float:
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def check_pages(pages: dict[Path, Page]) -> list[str]:
    errors = []
    for page in pages.values():
        if page.headings.count(1) != 1:
            errors.append(f"{page.name}: {page.headings.count(1)} h1")
        for before, after in zip(page.headings, page.headings[1:]):
            if after > before + 1:
                errors.append(f"{page.name}: h{after} after h{before}")
        twice = {i for i in page.ids if page.ids.count(i) > 1}
        if twice:
            errors.append(f"{page.name}: ids used twice: {', '.join(sorted(twice))}")
        if page.unnamed:
            errors.append(f"{page.name}: without a name: {', '.join(sorted(set(page.unnamed)))}")
    css = (SITE / "src" / "styles" / "site.css").read_text(encoding="utf-8")
    # The first blocks: the colours of the dark theme, of the light one, and of both.
    blocks = re.findall(r"^:root[^{]*\{\n(.*?)\n\}", css, re.S | re.M)[:3]
    dark, light, both = (dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6});", block)) for block in blocks)
    for theme, own in (("dark", dark), ("light", light)):
        colours = both | own
        texts = ["sl-color-white", "sl-color-gray-1", "sl-color-gray-2", "sl-color-gray-3", "sl-color-accent-high", "good", "bad"]
        pairs = [(text, on) for text in texts for on in ("sl-color-black", "sl-color-gray-6", "control")]
        pairs += [(text, "band") for text in ("sl-color-white", "sl-color-gray-2", "sl-color-accent-high")]
        pairs += [(text, on) for text in ("terminal-text", "terminal-typed", "terminal-accent") for on in ("terminal", "terminal-raised")]
        pairs += [("ink", "clay"), ("ink", "clay-pale")]
        for front, back in pairs:
            lower, higher = sorted((luminance(colours[front]), luminance(colours[back])))
            ratio = (higher + 0.05) / (lower + 0.05)
            if ratio < 4.5:
                errors.append(f"site.css, {theme}: {front} on {back} has contrast {ratio:.1f}, less than 4.5")
    return errors


def main() -> int:
    if not (DIST / "index.html").is_file():
        print("error: no site in dist/: npm run build", file=sys.stderr)
        return 1
    pages = {path.resolve(): Page(path) for path in sorted(DIST.rglob("*.html"))}
    errors = check_links(pages) + check_libraries() + check_commands(pages) + check_landing() + check_install(pages) + check_words(pages) + check_pages(pages)
    for error in errors[:60]:
        print(f"error: {error}", file=sys.stderr)
    if errors:
        print(f"{len(errors)} errors", file=sys.stderr)
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
