#!/usr/bin/env python3
"""Shared read-only helpers for hohum-readme scripts (Python 3.11+ stdlib only)."""
from __future__ import annotations

import os
import re
import subprocess
import unicodedata
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

MIN_PYTHON = (3, 11)

IGNORED_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".agent",
        ".next",
        ".nuxt",
        ".astro",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        "dist",
        "build",
        "out",
        "target",
        "coverage",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
    }
)

IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".avif", ".ico"})
ANIMATED_IMAGE_EXTS = frozenset({".gif", ".webp", ".avif"})

# GitHub-style custom anchor IDs in HTML tags: <a id="foo"> or <h2 id="foo"> or <a name="foo">
HTML_ID_RE = re.compile(
    r"""<(?:a|h[1-6]|div|span|section|p|summary)\b[^>]*?\b(?:id|name)\s*=\s*(?:"([^"]+)"|'([^']+)')""",
    re.IGNORECASE,
)

# Markdown ATX heading: 0-3 leading spaces, 1-6 '#', then space/tab or end-of-line
ATX_HEADING_RE = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*#*[ \t]*$")

# Fence opener: up to 3 leading spaces (or list-indented), 3+ backticks or tildes
FENCE_OPEN_RE = re.compile(r"^( {0,12})(`{3,}|~{3,})([^\r\n]*)$")

# Inline disable directives: <!-- readme-lint-disable-next-line rule-a, rule-b -->
DISABLE_NEXT_RE = re.compile(
    r"<!--\s*readme-lint-disable-next-line(?:\s+([a-z0-9_,\-\s]+))?\s*-->",
    re.IGNORECASE,
)
DISABLE_FILE_RE = re.compile(
    r"<!--\s*readme-lint-disable-file(?:\s+([a-z0-9_,\-\s]+))?\s*-->",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Heading:
    line: int
    level: int
    text: str
    slug: str


@dataclass(frozen=True)
class CodeFence:
    start_line: int
    end_line: int
    fence_char: str
    fence_len: int
    info: str
    lang: str
    content: str
    closed: bool


@dataclass(frozen=True)
class DisableDirective:
    line: int
    target_line: int | None  # None means whole-file directive
    rules: tuple[str, ...]
    raw: str


@dataclass
class ParsedMarkdown:
    lines: list[str]
    headings: list[Heading] = field(default_factory=list)
    fences: list[CodeFence] = field(default_factory=list)
    prose_lines: list[tuple[int, str]] = field(default_factory=list)  # (1-based line, text outside fences & comments)
    custom_anchors: set[str] = field(default_factory=set)
    anchors: set[str] = field(default_factory=set)
    disables: list[DisableDirective] = field(default_factory=list)
    unclosed_fence_lines: list[int] = field(default_factory=list)
    unclosed_comment_line: int | None = None


def check_python_version() -> None:
    import sys

    if sys.version_info < MIN_PYTHON:
        raise RuntimeError(
            f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+ is required; found {sys.version_info.major}.{sys.version_info.minor}"
        )


def redact_secret(value: str, keep_prefix: int = 4, keep_suffix: int = 2) -> str:
    """Redact potentially sensitive matched strings so reports never leak raw credentials."""
    clean = value.strip()
    if len(clean) <= keep_prefix + keep_suffix + 2:
        return "***REDACTED***"
    return f"{clean[:keep_prefix]}...***...{clean[-keep_suffix:]}"


def github_heading_slug(text: str, seen_counts: dict[str, int]) -> str:
    """Approximate GitHub's GFM heading anchor slug algorithm (supports CJK & duplicate -1 suffixes)."""
    # Strip inline markdown links [label](url) -> label and inline code backticks
    s = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("`", "").strip().lower()

    out: list[str] = []
    for ch in s:
        if ch == " " or ch == "-":
            out.append("-")
        elif ch == "_":
            out.append("_")
        else:
            cat = unicodedata.category(ch)
            # Keep letters (including CJK Lo), marks, and numbers
            if cat[0] in ("L", "M", "N"):
                out.append(ch)
    base = "".join(out)
    # GitHub preserves repeated hyphens from spaces around punctuation in many cases,
    # while stripping leading/trailing spaces already done above. Keep exact GitHub-like behavior
    # without collapsing internal hyphens aggressively unless spaces were adjacent.
    base = base.strip()
    if not base:
        base = "section"
    count = seen_counts.get(base, 0)
    seen_counts[base] = count + 1
    if count == 0:
        return base
    return f"{base}-{count}"


def strip_inline_code(line: str) -> str:
    """Replace inline backtick code spans with spaces of equal length so regexes skip inline code."""
    result: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        if line[i] == "`":
            j = i
            while j < n and line[j] == "`":
                j += 1
            tick_len = j - i
            close_idx = line.find("`" * tick_len, j)
            if close_idx != -1:
                end = close_idx + tick_len
                result.append(" " * (end - i))
                i = end
                continue
            result.append(line[i:j])
            i = j
        else:
            result.append(line[i])
            i += 1
    return "".join(result)


def parse_markdown(text: str) -> ParsedMarkdown:
    """State-machine Markdown parser for the supported GFM subset.

    Tracks fenced code blocks (char + length per GFM spec), HTML comments, headings/anchors,
    and inline lint disable directives.
    """
    lines = text.splitlines()
    parsed = ParsedMarkdown(lines=lines)
    seen_slugs: dict[str, int] = {}

    in_fence = False
    fence_char = ""
    fence_len = 0
    fence_start = 0
    fence_info = ""
    fence_buf: list[str] = []

    in_comment = False
    comment_start: int | None = None

    for idx, raw_line in enumerate(lines, start=1):
        if in_fence:
            close_re = re.match(rf"^ {{0,12}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$", raw_line)
            if close_re:
                lang = fence_info.strip().split()[0].lower() if fence_info.strip() else ""
                parsed.fences.append(
                    CodeFence(
                        start_line=fence_start,
                        end_line=idx,
                        fence_char=fence_char,
                        fence_len=fence_len,
                        info=fence_info.strip(),
                        lang=lang,
                        content="\n".join(fence_buf),
                        closed=True,
                    )
                )
                in_fence = False
                fence_buf = []
                continue
            fence_buf.append(raw_line)
            continue

        # Check disable directives before stripping HTML comments
        if not in_comment:
            m_next = DISABLE_NEXT_RE.search(raw_line)
            if m_next:
                rules_raw = (m_next.group(1) or "").strip()
                rules = tuple(r.strip().lower() for r in re.split(r"[\s,]+", rules_raw) if r.strip())
                parsed.disables.append(
                    DisableDirective(line=idx, target_line=idx + 1, rules=rules, raw=m_next.group(0))
                )
            m_file = DISABLE_FILE_RE.search(raw_line)
            if m_file:
                rules_raw = (m_file.group(1) or "").strip()
                rules = tuple(r.strip().lower() for r in re.split(r"[\s,]+", rules_raw) if r.strip())
                parsed.disables.append(
                    DisableDirective(line=idx, target_line=None, rules=rules, raw=m_file.group(0))
                )

        # Strip HTML comments while tracking multi-line comments
        work = raw_line
        if in_comment:
            end_pos = work.find("-->")
            if end_pos == -1:
                continue
            work = work[end_pos + 3 :]
            in_comment = False
            comment_start = None

        while "<!--" in work:
            start_pos = work.find("<!--")
            end_pos = work.find("-->", start_pos + 4)
            if end_pos == -1:
                work = work[:start_pos]
                in_comment = True
                comment_start = idx
                break
            work = work[:start_pos] + work[end_pos + 3 :]

        # Check fence opening (per GFM: backtick info string cannot contain backticks)
        m_open = FENCE_OPEN_RE.match(work)
        if m_open:
            cand_char = m_open.group(2)[0]
            cand_len = len(m_open.group(2))
            cand_info = m_open.group(3)
            if not (cand_char == "`" and "`" in cand_info):
                in_fence = True
                fence_char = cand_char
                fence_len = cand_len
                fence_start = idx
                fence_info = cand_info
                fence_buf = []
                continue

        parsed.prose_lines.append((idx, work))

        # Collect explicit HTML anchors
        for m_id in HTML_ID_RE.finditer(work):
            anchor_val = (m_id.group(1) or m_id.group(2) or "").strip()
            if anchor_val:
                parsed.custom_anchors.add(anchor_val)
                parsed.anchors.add(anchor_val.lower())

        # Collect ATX headings
        m_h = ATX_HEADING_RE.match(work)
        if m_h:
            level = len(m_h.group(1))
            title = (m_h.group(2) or "").strip()
            slug = github_heading_slug(title, seen_slugs)
            parsed.headings.append(Heading(line=idx, level=level, text=title, slug=slug))
            parsed.anchors.add(slug)

    if in_fence:
        lang = fence_info.strip().split()[0].lower() if fence_info.strip() else ""
        parsed.fences.append(
            CodeFence(
                start_line=fence_start,
                end_line=len(lines),
                fence_char=fence_char,
                fence_len=fence_len,
                info=fence_info.strip(),
                lang=lang,
                content="\n".join(fence_buf),
                closed=False,
            )
        )
        parsed.unclosed_fence_lines.append(fence_start)

    if in_comment:
        parsed.unclosed_comment_line = comment_start

    return parsed


class RepoPathIndex:
    """Case-sensitive, repo-root-confined path existence verifier.

    Prevents `../` and symlink/junction escapes outside repo_root, and detects
    Windows case-mismatch errors by preferring `git ls-files` and falling back
    to exact directory-entry matching on disk.
    """

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = repo_root.resolve()
        self.git_files: set[str] | None = self._load_git_files()
        self.git_dirs: set[str] = set()
        if self.git_files is not None:
            for rel in self.git_files:
                parts = rel.split("/")
                for i in range(1, len(parts)):
                    self.git_dirs.add("/".join(parts[:i]))
        self._dir_cache: dict[Path, dict[str, str]] = {}

    def _load_git_files(self) -> set[str] | None:
        try:
            inside = subprocess.run(
                ["git", "rev-parse", "--is-inside-work-tree"],
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=8,
            )
            if inside.returncode != 0 or inside.stdout.strip() != "true":
                return None
            top = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=8,
            )
            if top.returncode != 0:
                return None
            if Path(top.stdout.strip()).resolve() != self.repo_root:
                return None
            ls = subprocess.run(
                ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                cwd=str(self.repo_root),
                capture_output=True,
                timeout=10,
            )
            if ls.returncode != 0:
                return None
            raw = ls.stdout.decode("utf-8", errors="replace")
            return {p.replace("\\", "/") for p in raw.split("\x00") if p}
        except Exception:
            return None

    def _exact_fs_lookup(self, rel_posix: str) -> tuple[str, Path | None, str | None]:
        """Walk disk segments checking exact case and forbidding symlink escapes."""
        parts = [p for p in rel_posix.split("/") if p and p != "."]
        cur = self.repo_root
        actual_parts: list[str] = []
        case_mismatch = False

        for part in parts:
            if part == "..":
                return ("outside_root", None, None)
            if cur not in self._dir_cache:
                try:
                    entries = {entry: entry for entry in os.listdir(cur)}
                except OSError:
                    return ("missing", None, None)
                self._dir_cache[cur] = entries
            entries = self._dir_cache[cur]
            if part in entries:
                chosen = part
            else:
                lower_map = {k.lower(): k for k in entries}
                if part.lower() in lower_map:
                    chosen = lower_map[part.lower()]
                    case_mismatch = True
                else:
                    return ("missing", None, None)

            nxt = cur / chosen
            # Guard against symlink / junction escaping outside repo_root
            try:
                resolved = nxt.resolve()
                resolved.relative_to(self.repo_root)
            except Exception:
                return ("outside_root", None, None)
            actual_parts.append(chosen)
            cur = nxt

        actual_rel = "/".join(actual_parts)
        if case_mismatch:
            return ("case_mismatch", cur, actual_rel)
        return ("ok", cur, actual_rel)

    def resolve_link_path(self, source_file: Path, raw_path: str) -> tuple[str, Path | None, str | None]:
        """Resolve a local link path relative to source_file (or repo root if leading '/').

        Returns (status, resolved_path, detail):
          status in {'ok', 'missing', 'case_mismatch', 'outside_root', 'empty'}
        """
        decoded = urllib.parse.unquote(raw_path.strip())
        if not decoded:
            return ("empty", None, None)

        # Normalize path separators
        norm = decoded.replace("\\", "/")
        if norm.startswith("/"):
            # On GitHub, leading '/' in a README resolves from repository root.
            rel_candidate = norm.lstrip("/")
            base_dir = self.repo_root
        else:
            rel_candidate = norm
            base_dir = source_file.resolve().parent

        # Compute normalized posix relative path from repo_root without touching disk yet
        try:
            base_rel = base_dir.relative_to(self.repo_root).as_posix()
        except ValueError:
            return ("outside_root", None, None)

        combined = f"{base_rel}/{rel_candidate}" if base_rel and base_rel != "." else rel_candidate
        stack: list[str] = []
        for seg in combined.split("/"):
            if seg in ("", "."):
                continue
            if seg == "..":
                if not stack:
                    return ("outside_root", None, None)
                stack.pop()
            else:
                stack.append(seg)

        rel_posix = "/".join(stack)
        if not rel_posix:
            return ("ok", self.repo_root, ".")

        # Always run exact disk walk for symlink escape protection and real size access
        fs_status, fs_path, actual_rel = self._exact_fs_lookup(rel_posix)
        if fs_status == "outside_root":
            return ("outside_root", None, None)
        if fs_status == "case_mismatch":
            return ("case_mismatch", fs_path, actual_rel)
        if fs_status == "ok":
            # Cross-check with git file list when available for tracked case guarantees
            if self.git_files is not None and fs_path and fs_path.is_file():
                if rel_posix not in self.git_files:
                    lower_git = {g.lower(): g for g in self.git_files}
                    if rel_posix.lower() in lower_git and lower_git[rel_posix.lower()] != rel_posix:
                        return ("case_mismatch", fs_path, lower_git[rel_posix.lower()])
            return ("ok", fs_path, rel_posix)
        return ("missing", None, rel_posix)


def walk_repo_files(repo_root: Path, max_files: int = 5000) -> Iterable[Path]:
    """Safely walk files inside repo_root without following symlinks outside the repo."""
    root = repo_root.resolve()
    count = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        cur_dir = Path(dirpath)
        for fname in sorted(filenames):
            fpath = cur_dir / fname
            if fpath.is_symlink():
                try:
                    fpath.resolve().relative_to(root)
                except ValueError:
                    continue
            yield fpath
            count += 1
            if count >= max_files:
                return


def split_url_parts(raw_target: str) -> tuple[str, str, str]:
    """Return (scheme, path_without_query_or_fragment, fragment)."""
    t = raw_target.strip()
    if t.startswith("<") and t.endswith(">"):
        t = t[1:-1].strip()
    parsed = urllib.parse.urlsplit(t)
    scheme = parsed.scheme.lower()
    return (scheme, parsed.path, parsed.fragment)
