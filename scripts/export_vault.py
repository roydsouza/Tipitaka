#!/usr/bin/env python3
"""Export the Tipitaka Obsidian vault into content/ for the public Quartz site.

Usage: python3 scripts/export_vault.py [VAULT_DIR]

Everything is published except the vault's working files (inbox, drop folder,
the AI assistants' rules, scratch work, internal logs, templates, the archive,
Roy's practice logs) and the data and code that build it. On the way out: the
dashboard becomes the home page, the Directory breadcrumb is dropped, links into
vaults with public sites point at those sites, other obsidian:// links become
plain text, and the Conclave's internal words for its assistants become "AI
assistant". The script refuses to publish if anything private is left.
"""

from __future__ import annotations

import os
import re
import shutil
from urllib.parse import unquote
import sys
from pathlib import Path

DEFAULT_VAULT = Path.home() / "Library/Mobile Documents/iCloud~md~obsidian/Documents/Tipitaka"
HUB = "Tipitaka"
REPO = Path(__file__).resolve().parent.parent
CONTENT = REPO / "content"
PUBLIC_ABOUT = REPO / "site" / "About.md"
SITE_PATH = "/"  # Quartz treats a leading / as the site root and makes it relative

EXCLUDE_NAMES = {"Update Log.md",  # the nightly Sibyl-written log is private working notes (2026-12-12)
                 ".git", ".obsidian", ".trash", ".coven-vault", ".gitignore", ".DS_Store", "__pycache__",
                 # Working files: inbox, drop folder, the AI assistants' rules, the private repo's README,
                 # scratch work, internal logs and specs, templates, the archive.
                 "Incoming", "Inbox.md", "About This Vault.md", "README.md", "CLAUDE.md",
                 "scratch", "meta", "templates", "archive",
                 # Roy's own practice logs (tracking pages stay private, Roy 2026-12-06).
                 "memorization_log.md", "vocabulary_cards.md"}
# The commentaries and sub-commentaries are published (Roy, 2026-12-06: "These are the words of
# The Buddha, and for all to benefit.").
# Data and code that build the vault, not pages.
EXCLUDE_SUFFIXES = {".json", ".jsonl", ".py", ".pyc", ".xml", ".txt", ".log"}
EXCLUDED_PAGES = ("Inbox", "Incoming", "About This Vault", "README", "CLAUDE")

# In this vault lower-case tika / Tika-Index are the Pali sub-commentaries; only the company forms are forbidden.
FORBIDDEN = [r"obsidian://", r"\[\[(Inbox|Incoming|About This Vault|README|CLAUDE)(\]|\||#)", r"Incoming/",
             r"/Users/[A-Za-z]", r"~/(conclave|companions|factory|consulting|\.claude)", r"\bSibyls?\b", r"\bSirens?\b",
             r"Megha vault", r"Megha/", r"vault=Megha", r"vault=Memories", r"Tika Security", r"\bTika's\b", r"advisory[- ]lane"]

# Links into vaults that have public sites become links to those sites.
PUBLISHED = {
    "Armageddon": "https://roydsouza.github.io/armageddon/",
    "Biology": "https://roydsouza.github.io/biology/",
    "Buddhism": "https://roydsouza.github.io/Buddhism/",
    "Collatz": "https://roydsouza.github.io/collatz/",
    "DeFi": "https://roydsouza.github.io/DeFi/",
    "Gardening": "https://roydsouza.github.io/gardening/",
    "Pali NLP": "https://roydsouza.github.io/Pali_NLP/",
    "Recursive Self-Improvement": "https://roydsouza.github.io/Recursive_Self-Improvement/",
    "Tipitaka": "https://roydsouza.github.io/Tipitaka/",
}
# Pages in those sites that turned out not to be published (checked after each build): plain text instead.
UNPUBLISHED_LINKS: set[str] = set()


# Exact edits to the exported home page, after the link clean-up. Each must apply exactly once.
HUB_EDITS = [
    ("*Inbox for new notes: Inbox. The canon's working rules: README · CLAUDE.*", ""),
]
# Exact edits to other exported pages: (vault path, old, new). Each must apply exactly once.
PAGE_EDITS = [
    ("tutorial/07_vocabulary_srs.md", "export PALI_VAULT=/Users/rds/pali_canon", "export PALI_VAULT=/path/to/your/vault"),
]
# Table rows on the home page naming an unpublished page are dropped; this many are expected.
PRIVATE_ROW = re.compile(r"^\|[^\n]*\*\*(About This Vault|Inbox|Incoming)\*\*[^\n]*\|\n", re.M)
PRIVATE_ROWS = 0


def sibling_has(base: str, page: str) -> bool:
    """For a site built from a sibling repo here, check the page was exported; other sites are trusted."""
    site = base.rstrip("/").rsplit("/", 1)[-1]
    content = REPO.parent / site / "content"
    if not content.is_dir():
        return True
    return (content / f"{page}.md").is_file()


def published_link(m: re.Match) -> str:
    """[label](obsidian://open?vault=V&file=F) into a published vault -> its public page."""
    from urllib.parse import parse_qs, unquote
    q = parse_qs(m.group(2))
    vault, page = q.get("vault", [""])[0], q.get("file", [""])[0]
    base = PUBLISHED.get(vault)
    if not base:
        return m.group(0)
    if page == vault:
        return f"[{m.group(1)}]({base})"
    slug = "/".join(part.replace(" ", "-") for part in unquote(page).split("/"))
    if f"{base}{slug}" in UNPUBLISHED_LINKS or not sibling_has(base, unquote(page)):
        return m.group(1)
    return f"[{m.group(1)}]({base}{slug})"


def excluded(rel: Path) -> bool:
    return any(part in EXCLUDE_NAMES for part in rel.parts) or rel.suffix in EXCLUDE_SUFFIXES


def unlink_missing(text: str, names: set[str]) -> str:
    """[[Page]] / [[Page|label]] whose page isn't published (e.g. it lives in
    another vault) -> plain text. Embeds (![[...]]) are left alone."""
    def repl(m: re.Match) -> str:
        target, label = m.group(1), m.group(2)
        page = target.split("#", 1)[0].strip()
        if not page or Path(page).name in names or page in names:
            return m.group(0)
        return label or Path(page).name
    return re.sub(r"(?<!!)\[\[([^]|]+)(?:\|([^]]+))?\]\]", repl, text)


def quote_frontmatter(text: str) -> str:
    """Quote frontmatter values that contain ': ' (invalid plain YAML, e.g. a title with a colon)."""
    if not text.startswith("---\n"):
        return text
    end = text.find("\n---", 4)
    if end < 0:
        return text
    lines = text[4:end].split("\n")
    for i, line in enumerate(lines):
        key, sep, value = line.partition(": ")
        v = value.strip()
        if (sep and key and not key.startswith((" ", "-", "#")) and ": " in v
                and not v.startswith(('"', "'", "[", "{", "|", ">"))):
            lines[i] = f'{key}: "' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return "---\n" + "\n".join(lines) + text[end:]


def resolve_links(text: str, rel: Path, paths: set[str], by_name: dict[str, list[str]]) -> str:
    """Make links resolve the way Obsidian resolves them, for Quartz's root-based resolution.

    - [[folder/Page]] written relative to the page's own folder -> the full path from the root.
    - [[Page]] whose name is shared by several pages -> the one in the page's own folder, if any.
    - [label](relative/path.md) -> [[full/path|label]], or the label alone if the page isn't published.
    paths: published page paths from the root, without .md; by_name: page name -> those paths.
    """
    here = rel.parent.as_posix()

    def find(target: str) -> str | None:
        target = target.removesuffix(".md")
        if target in paths:
            return target
        local = Path(os.path.normpath(Path(here) / target)).as_posix()
        if local in paths:
            return local
        hits = by_name.get(Path(target).name, [])
        if "/" in target:
            tail = [h for h in hits if h.endswith("/" + target)]
            return tail[0] if len(tail) == 1 else None
        if len(hits) > 1:
            same = [h for h in hits if Path(h).parent.as_posix() == here]
            return same[0] if same else target
        return target if hits else None

    def wiki(m: re.Match) -> str:
        bang, target, rest = m.group(1), m.group(2), m.group(3) or ""
        page, hash_, anchor = target.partition("#")
        found = find(page.strip()) if page.strip() else None
        if not found or found == page.strip():
            return m.group(0)
        return f"{bang}[[{found}{hash_}{anchor}{rest}]]"

    text = re.sub(r"(!?)\[\[([^]|]+?)((?:\|[^]]*)?)\]\]", wiki, text)

    def md(m: re.Match) -> str:
        label, target, anchor = m.group(1), unquote(m.group(2)), m.group(3) or ""
        found = find(target)
        if found is None:
            return label
        return f"[[{found}{anchor}|{label}]]"

    text = re.sub(r"(?<!!)\[([^\]\n]+)\]\((?!https?:|mailto:|#|obsidian:)([^)\s]+?\.md)(#[^)]*)?\)", md, text)

    def html(m: re.Match) -> str:
        found = find(unquote(m.group(2)))
        if found is None:
            return m.group(3)  # unpublished page: keep the link text only
        slug = "/".join(part.replace(" ", "-") for part in found.split("/"))
        return f'<a{m.group(1)}href="{SITE_PATH}{slug}">{m.group(3)}</a>'

    return re.sub(r'<a([^>]*?\s)href="(?!https?:|mailto:|#)([^"]+?)\.md"[^>]*>(.*?)</a>', html, text, flags=re.S)


def transform(text: str) -> str:
    # Directory breadcrumb (vault navigation only).
    text = re.sub(r"^📚 \[Directory ↗\]\(obsidian://[^)]*\) › [^\n]*\n\n?", "", text, flags=re.M)
    text = re.sub(r"^📝 \[\[Update Log\|What's new\]\][^\n]*\n?\n?", "", text, flags=re.M)
    # Links into published vaults -> their public pages.
    text = re.sub(r"\[([^\]]+)\]\(obsidian://open\?([^)]*)\)", published_link, text)
    # Other obsidian:// links -> their label.
    text = re.sub(r"\[([^\]]+)\]\(obsidian://[^)]*\)", r"\1", text)
    # Links to unpublished pages -> their label (or page name).
    pages = "|".join(map(re.escape, EXCLUDED_PAGES))
    text = re.sub(rf"\[\[(?:{pages})(?:#[^]|]*)?\|([^]]+)\]\]", r"\1", text)
    text = re.sub(rf"\[\[({pages})(?:#[^]|]*)?\]\]", r"\1", text)
    # Internal names for the assistants.
    text = re.sub(r"\b([Aa]) (Sibyl|Siren)\b",
                  lambda m: ("An" if m.group(1) == "A" else "an") + " AI assistant", text)
    text = re.sub(r"\b(Sibyl|Siren)s\b", "AI assistants", text)
    text = re.sub(r"\b(Sibyl|Siren)\b", "AI assistant", text)
    # The dashboard is the home page.
    text = re.sub(rf"\[\[{re.escape(HUB)}(#[^]|]*)?\|", r"[[index\1|", text)
    text = text.replace(f"[[{HUB}]]", f"[[index|{HUB}]]")
    return text


def main() -> int:
    vault = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else DEFAULT_VAULT
    if not (vault / f"{HUB}.md").is_file():
        sys.exit(f"not the {HUB} vault: {vault}")
    if CONTENT.exists():
        shutil.rmtree(CONTENT)
    CONTENT.mkdir()
    names = {p.stem for p in vault.rglob("*.md") if not excluded(p.relative_to(vault))}
    names |= {p.name for p in vault.rglob("*") if p.is_file() and p.suffix != ".md"}
    names |= {"index", "About"}
    paths = {p.relative_to(vault).with_suffix("").as_posix() for p in vault.rglob("*.md")
             if not excluded(p.relative_to(vault))}
    by_name: dict[str, list[str]] = {}
    for q in sorted(paths):
        by_name.setdefault(Path(q).name, []).append(q)
    copied = 0
    for src in sorted(vault.rglob("*")):
        rel = src.relative_to(vault)
        if src.is_dir() or excluded(rel):
            continue
        dst = CONTENT / ("index.md" if rel == Path(f"{HUB}.md") else rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix == ".md":
            text = transform(quote_frontmatter(src.read_text(encoding="utf-8")))
            text = unlink_missing(resolve_links(text, rel, paths, by_name), names)
            if rel == Path(f"{HUB}.md"):
                for a, b in HUB_EDITS:
                    if text.count(a) != 1:
                        sys.exit(f"home-page edit no longer matches, update the script: {a[:60]!r}")
                    text = text.replace(a, b)
                text, n = PRIVATE_ROW.subn("", text)
                if n != PRIVATE_ROWS:
                    sys.exit(f"expected {PRIVATE_ROWS} private rows on the home page, found {n}; update the script")
            for path, a, b in PAGE_EDITS:
                if rel == Path(path):
                    if text.count(a) != 1:
                        sys.exit(f"edit to {path} no longer matches, update the script: {a[:60]!r}")
                    text = text.replace(a, b)
            dst.write_text(text, encoding="utf-8")
        else:
            shutil.copy2(src, dst)
        copied += 1
    shutil.copy2(PUBLIC_ABOUT, CONTENT / "About.md")

    problems = []
    for page in CONTENT.rglob("*.md"):
        text = page.read_text(encoding="utf-8")
        for pattern in FORBIDDEN:
            for m in re.finditer(pattern, text):
                line = text.count("\n", 0, m.start()) + 1
                problems.append(f"{page.relative_to(CONTENT)}:{line}: {pattern}")
    if problems:
        print("refusing to publish; private references found:", *problems, sep="\n  ")
        shutil.rmtree(CONTENT)
        CONTENT.mkdir()
        return 1
    print(f"exported {copied} files from {vault.name} plus About.md into content/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
