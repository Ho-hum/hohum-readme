#!/usr/bin/env python3
"""Stage 4: Deterministic README quality & fact-integrity linter (Python 3.11+ stdlib only).

Three severity tiers + explicit UNVERIFIED bucket:
  - error    : Blocking factual/integrity defects (broken local links, case mismatch,
               path escape, local path/secret leaks, missing <picture> fallback,
               unclosed fences, missing bilingual pair/switcher).
  - warning  : High-signal structural/quality defects (H1 count, heading skip,
               missing fence lang, undeclared commands in root context, missing alt attr,
               oversized images, broken anchors, private IP leak, invalid/unused disables,
               bilingual key-fact drift).
  - advisory : Writing/presentation suggestions (heading emoji, badge count, AI slop,
               hardcoded volatile counts, text walls, Mermaid hardcoded theme, long README,
               bilingual structure diff). Never blocks CI by default.
  - unverified: Constructs outside the supported GFM subset or ambiguous execution context;
                reported transparently instead of false-positive errors.

Exit codes:
  0 = pass
  1 = lint gate failed (blocking error, or warning promoted via --fail-on / --fail-on-warning)
  3 = tool runtime error (bad arguments, missing files, invalid baseline, unsupported Python)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from _common import (
    ANIMATED_IMAGE_EXTS,
    IMAGE_EXTS,
    ParsedMarkdown,
    RepoPathIndex,
    check_python_version,
    parse_markdown,
    redact_secret,
    split_url_parts,
    strip_inline_code,
)

# Known rule IDs for validating inline disable directives
KNOWN_RULES = frozenset(
    {
        # error
        "broken-local-link",
        "local-path-leak",
        "secret-leak",
        "picture-missing-fallback",
        "bilingual-missing-pair",
        "bilingual-missing-switcher",
        "unclosed-fence",
        "svg-invalid-xml",
        "svg-unsafe-content",
        # warning
        "h1-count",
        "heading-skip",
        "fence-missing-lang",
        "command-not-declared",
        "img-missing-alt",
        "image-size-large",
        "broken-anchor",
        "private-network-leak",
        "invalid-disable-directive",
        "unused-disable-directive",
        "bilingual-fact-drift",
        "svg-missing-viewbox",
        "svg-embedded-raster-large",
        "svg-external-font",
        # advisory
        "heading-emoji",
        "badge-fatigue",
        "ai-slop-phrase",
        "hardcoded-count",
        "wall-of-text",
        "mermaid-hardcoded-theme",
        "mermaid-long-label",
        "long-readme",
        "bilingual-structure-diff",
    }
)

EXTERNAL_SCHEMES = frozenset({"http", "https", "mailto", "tel", "ftp", "data", "irc", "ssh", "git"})

# Local absolute path patterns (checked in both prose and code blocks)
LOCAL_PATH_PATTERNS = (
    ("windows-drive", re.compile(r"(?<![A-Za-z0-9_/:])([A-Za-z]:\\(?:Users|Windows|Program Files|hohum|Work|Projects|Documents|Desktop)[^\s\"'`<>|)]*)", re.IGNORECASE)),
    ("windows-drive-slash", re.compile(r"(?<![A-Za-z0-9_/:])([A-Za-z]:/(?:Users|hohum|Work|Projects|Documents|Desktop)[^\s\"'`<>|)]*)", re.IGNORECASE)),
    ("macos-users", re.compile(r"(?<![A-Za-z0-9_.:])(/Users/[A-Za-z0-9._-]+/[^\s\"'`<>|)]*)")),
    ("linux-home", re.compile(r"(?<![A-Za-z0-9_.:])(/home/[A-Za-z0-9._-]+/[^\s\"'`<>|)]*)")),
    ("file-uri", re.compile(r"(file:///[^\s\"'`<>|)]*)", re.IGNORECASE)),
)

# Generic placeholder usernames / paths allowed in documentation examples
SAFE_PATH_PLACEHOLDERS = (
    "/Users/you/",
    "/Users/username/",
    "/Users/<user>/",
    "/home/user/",
    "/home/username/",
    "/home/<user>/",
    "C:\\Users\\you\\",
    "C:\\Users\\username\\",
    "C:\\Users\\<user>\\",
)

# High-confidence credential patterns (checked in prose and code blocks, always redacted)
SECRET_PATTERNS = (
    ("github-pat", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,})\b")),
    ("openai-key", re.compile(r"\b(sk-(?:proj-)?[A-Za-z0-9_-]{24,})\b")),
    ("aws-access-key", re.compile(r"\b(AKIA[0-9A-Z]{16})\b")),
    ("private-key-header", re.compile(r"(-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----)")),
    ("slack-token", re.compile(r"\b(xox[baprs]-[A-Za-z0-9-]{16,})\b")),
)

PLACEHOLDER_SECRET_MARKERS = ("example", "placeholder", "dummy", "fake", "your_", "replace", "xxxx", "00000000")

# Private LAN IPv4 addresses (excluding localhost 127.x, 0.0.0.0, and RFC 5737 doc ranges)
PRIVATE_IP_RE = re.compile(
    r"\b((?:192\.168\.\d{1,3}\.\d{1,3})|(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3})|(?:172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}))\b"
)

# Decorative emoji range (BMP misc symbols/dingbats + astral emoji blocks)
EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0000FE0F"
    "]+"
)

BADGE_HOST_RE = re.compile(
    r"(?:img\.shields\.io|badgen\.net|badge\.fury\.io|codecov\.io/.+badge|coveralls\.io/repos|github\.com/.+/actions/workflows/.+/badge\.svg)",
    re.IGNORECASE,
)

AI_SLOP_PHRASES_EN = (
    "in today's fast-paced",
    "game-changer",
    "game changer",
    "revolutionize",
    "unlock the power of",
    "blazing fast",
    "blazingly fast",
    "seamless integration",
    "supercharge your",
    "delve into",
    "let's dive in",
)
AI_SLOP_PHRASES_ZH = (
    "赋能",
    "重塑",
    "颠覆性",
    "一站式全链路",
    "降维打击",
    "解锁潜能",
    "极致体验",
)

HARDCODED_COUNT_RE = re.compile(
    r"(?:\b\d{2,5}\s+(?:unit\s+|e2e\s+|integration\s+)?tests?\b|\d{2,5}\s*(?:条|个)\s*(?:单元|核心|回归|端到端|e2e)?\s*(?:测试|用例))",
    re.IGNORECASE,
)

MERMAID_THEME_RE = re.compile(r"%%\{\s*init\s*:[^}]*['\"]theme['\"]\s*:", re.IGNORECASE)
MERMAID_QUOTED_LABEL_RE = re.compile(r'\[\s*"([^"]+)"\s*\]|\(\s*"([^"]+)"\s*\)|\{\s*"([^"]+)"\s*\}')
SVG_DATA_URI_RE = re.compile(r"data:image/[a-z0-9.+-]+;base64,[A-Za-z0-9+/=\s]+", re.IGNORECASE)
SVG_EXT_FONT_RE = re.compile(r"(?:fonts\.googleapis\.com|fonts\.gstatic\.com|@import\s+url\s*\(|@font-face)", re.IGNORECASE)
SVG_EXT_HREF_RE = re.compile(r"^https?://", re.IGNORECASE)


def _lint_local_svg(resolved_path: Path, detail: str, line_no: int, add: Any) -> None:
    """Static safety & portability checks for local SVG diagrams rendered on GitHub."""
    try:
        raw = resolved_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return

    try:
        root_el = ET.fromstring(raw)
    except ET.ParseError as exc:
        add(
            line_no,
            "error",
            "svg-invalid-xml",
            f"Local SVG `{detail}` is not well-formed XML ({exc}); GitHub will fail to render it.",
            f"svg-xml:{detail}",
        )
        return

    root_tag = root_el.tag.split("}")[-1].lower()
    if root_tag != "svg":
        add(
            line_no,
            "error",
            "svg-invalid-xml",
            f"Local SVG `{detail}` root element is `<{root_tag}>`, expected `<svg>`.",
            f"svg-root:{detail}",
        )
        return

    if not root_el.attrib.get("viewBox"):
        add(
            line_no,
            "warning",
            "svg-missing-viewbox",
            f"Local SVG `{detail}` is missing a `viewBox` attribute; responsive scaling on GitHub may clip.",
            f"svg-vb:{detail}",
        )

    for el in root_el.iter():
        tag = el.tag.split("}")[-1].lower()
        if tag == "script":
            add(
                line_no,
                "error",
                "svg-unsafe-content",
                f"Local SVG `{detail}` contains `<script>`, which GitHub strips/blocks.",
                f"svg-script:{detail}",
            )
            break
        for attr_k, attr_v in el.attrib.items():
            ak = attr_k.split("}")[-1].lower()
            if ak.startswith("on"):
                add(
                    line_no,
                    "error",
                    "svg-unsafe-content",
                    f"Local SVG `{detail}` contains inline event handler `{ak}`.",
                    f"svg-event:{detail}:{ak}",
                )
            if tag in ("image", "use") and ak == "href" and SVG_EXT_HREF_RE.match(attr_v.strip()):
                add(
                    line_no,
                    "error",
                    "svg-unsafe-content",
                    f"Local SVG `{detail}` references external URL inside `<{tag}>` (blocked by GitHub `<img>` SVG sandbox).",
                    f"svg-exthref:{detail}",
                )

    total_b64 = sum(len(m.group(0)) for m in SVG_DATA_URI_RE.finditer(raw))
    if total_b64 > 64 * 1024:
        add(
            line_no,
            "warning",
            "svg-embedded-raster-large",
            f"Local SVG `{detail}` embeds ~{total_b64 // 1024} KiB of Base64 raster data; keep SVGs pure vector or use external PNG/WebP.",
            f"svg-b64:{detail}",
        )

    if SVG_EXT_FONT_RE.search(raw):
        add(
            line_no,
            "warning",
            "svg-external-font",
            f"Local SVG `{detail}` references external fonts/`@font-face` (ignored in GitHub `<img>` SVGs); use system font stacks.",
            f"svg-font:{detail}",
        )


def _visual_width(text: str) -> int:
    """Approximate monospace visual width (ASCII=1, CJK/wide=2) after decoding simple HTML entities."""
    s = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&nbsp;", " ")
    s = re.sub(r"<[^>]+>", "", s)
    width = 0
    for ch in s:
        width += 2 if ord(ch) > 0x7F else 1
    return width

# Explicit package script invocation (only unambiguous `run <script>` forms avoid false positives on `yarn add`, `pnpm install`, etc.)
EXPLICIT_PKG_RUN_RE = re.compile(
    r"(?:^|[;&|]\s*|\s)(npm|pnpm|yarn|bun)\s+run\s+([A-Za-z0-9:._-]+)(?=\s|$|[;&|])"
)
EXPLICIT_SCRIPT_RUN_RE = re.compile(
    r"(?:^|[;&|]\s*|\s)(?:python3?|node)\s+(?:\./)?((?:scripts|tools)/[A-Za-z0-9_./-]+\.(?:py|mjs|cjs|js))\b"
)
CD_CMD_RE = re.compile(r"(?:^|[;&|]\s*|\s)cd\s+\S+")

# Reference link definition: [label]: url
REF_DEF_RE = re.compile(r"^ {0,3}\[([^\]]+)\]:[ \t]*<?([^\s>]+)>?")

HTML_TAG_RE = re.compile(r"<(/?)(picture|img|source|a|h1)\b([^>]*)>", re.IGNORECASE | re.DOTALL)
HTML_ATTR_RE = re.compile(
    r"""([a-zA-Z_:][-a-zA-Z0-9_:.]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?"""
)


@dataclass
class Finding:
    file: str
    line: int
    severity: str  # error | warning | advisory | unverified
    rule: str
    message: str
    fingerprint: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _make_fingerprint(file_rel: str, rule: str, key: str) -> str:
    raw = f"{file_rel}|{rule}|{key}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def _extract_html_attrs(attr_text: str) -> dict[str, str | None]:
    attrs: dict[str, str | None] = {}
    for m in HTML_ATTR_RE.finditer(attr_text):
        name = m.group(1).lower()
        if m.group(2) is not None:
            val: str | None = m.group(2)
        elif m.group(3) is not None:
            val = m.group(3)
        elif m.group(4) is not None:
            val = m.group(4)
        else:
            val = None
        attrs[name] = val
    return attrs


def _scan_markdown_links(line: str) -> tuple[list[tuple[bool, str, str]], list[str]]:
    """Scan inline markdown links/images on a single prose line (outside inline code).

    Returns:
      - list of (is_image, label, target)
      - list of unverified_reasons (e.g., deeply nested parens or reference links)
    """
    clean = strip_inline_code(line)
    results: list[tuple[bool, str, str]] = []
    unverified: list[str] = []
    n = len(clean)
    i = 0

    while i < n:
        ch = clean[i]
        if ch == "\\":
            i += 2
            continue
        is_img = False
        if ch == "!" and i + 1 < n and clean[i + 1] == "[":
            is_img = True
            start_bracket = i + 1
        elif ch == "[":
            start_bracket = i
        else:
            i += 1
            continue

        # Find matching ']' allowing one level of nested brackets (e.g., [![badge](img)](url))
        depth = 0
        j = start_bracket
        end_bracket = -1
        while j < n:
            if clean[j] == "\\":
                j += 2
                continue
            if clean[j] == "[":
                depth += 1
            elif clean[j] == "]":
                depth -= 1
                if depth == 0:
                    end_bracket = j
                    break
            j += 1

        if end_bracket == -1:
            i += 1
            continue

        label = clean[start_bracket + 1 : end_bracket]
        after = end_bracket + 1
        if after < n and clean[after] == "(":
            # Parse destination up to balanced ')'
            k = after + 1
            while k < n and clean[k] in " \t":
                k += 1
            if k < n and clean[k] == "<":
                close_angle = clean.find(">", k + 1)
                close_paren = clean.find(")", close_angle + 1) if close_angle != -1 else -1
                if close_angle != -1 and close_paren != -1:
                    target = clean[k + 1 : close_angle].strip()
                    results.append((is_img, label, target))
                    # Also inspect nested image inside badge link label like [![alt](img)](url)
                    if not is_img and "![" in label:
                        nested_links, nested_unv = _scan_markdown_links(label)
                        results.extend(nested_links)
                        unverified.extend(nested_unv)
                    i = close_paren + 1
                    continue
                unverified.append(f"unparsed angle-bracket link near column {i + 1}")
                i = after + 1
                continue

            paren_depth = 1
            max_depth = 1
            k2 = k
            in_title_quote: str | None = None
            while k2 < n and paren_depth > 0:
                c = clean[k2]
                if c == "\\":
                    k2 += 2
                    continue
                if in_title_quote:
                    if c == in_title_quote:
                        in_title_quote = None
                else:
                    if c in ('"', "'"):
                        in_title_quote = c
                    elif c == "(":
                        paren_depth += 1
                        max_depth = max(max_depth, paren_depth)
                    elif c == ")":
                        paren_depth -= 1
                        if paren_depth == 0:
                            break
                k2 += 1

            if paren_depth != 0:
                unverified.append(f"unclosed or multi-line link target near column {i + 1}")
                i = after + 1
                continue

            inner = clean[k:k2].strip()
            # Separate optional title: target "title"
            target_part = inner
            m_title = re.match(r'^(\S+)(?:\s+(?:"[^"]*"|\'[^\']*\'|\([^)]*\)))?$', inner)
            if m_title:
                target_part = m_title.group(1)

            if max_depth > 2:
                unverified.append(f"deeply nested parentheses in link target `{target_part[:40]}`")
            else:
                results.append((is_img, label, target_part))
                if not is_img and "![" in label:
                    nested_links, nested_unv = _scan_markdown_links(label)
                    results.extend(nested_links)
                    unverified.extend(nested_unv)
            i = k2 + 1
            continue

        i = end_bracket + 1

    return results, unverified


def _extract_reference_definitions(prose_lines: list[tuple[int, str]]) -> dict[str, tuple[int, str]]:
    defs: dict[str, tuple[int, str]] = {}
    for line_no, text in prose_lines:
        m = REF_DEF_RE.match(text)
        if m:
            defs[m.group(1).strip().lower()] = (line_no, m.group(2).strip())
    return defs


def _load_root_package_scripts(repo_root: Path) -> tuple[set[str] | None, bool]:
    """Return (script_names_or_none, is_monorepo)."""
    p = repo_root / "package.json"
    is_mono = (repo_root / "pnpm-workspace.yaml").is_file() or (repo_root / "packages").is_dir() or (repo_root / "apps").is_dir()
    if not p.is_file():
        return (None, is_mono)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return (None, is_mono)
        if "workspaces" in data:
            is_mono = True
        scripts = data.get("scripts")
        if isinstance(scripts, dict):
            return (set(scripts.keys()), is_mono)
        return (set(), is_mono)
    except Exception:
        return (None, is_mono)


def _normalize_bilingual_target(rel_path: str) -> str:
    """Normalize standard locale path segments/suffixes so en vs zh-CN paired assets align."""
    s = re.sub(r"/(?:en|zh-cn)/", "/<locale>/", rel_path, flags=re.IGNORECASE)
    s = re.sub(r"^(?:en|zh-cn)/", "<locale>/", s, flags=re.IGNORECASE)
    s = re.sub(r"-(?:en|zh-cn)(?=\.[a-z0-9]+$)", "-<locale>", s, flags=re.IGNORECASE)
    s = re.sub(r"\.(?:en|zh-cn)(?=\.[a-z0-9]+$)", ".<locale>", s, flags=re.IGNORECASE)
    return s


def _extract_key_facts(parsed: ParsedMarkdown, file_path: Path, path_index: RepoPathIndex) -> dict[str, Any]:
    """Extract objective facts from a README for bilingual fact-sync comparison."""
    commands: set[str] = set()
    for fence in parsed.fences:
        if fence.lang in ("bash", "sh", "zsh", "shell", "powershell", "pwsh", "cmd", "console"):
            for raw_line in fence.content.splitlines():
                s = raw_line.strip()
                if not s or s.startswith("#"):
                    continue
                for m in EXPLICIT_PKG_RUN_RE.finditer(s):
                    commands.add(f"{m.group(1)} run {m.group(2)}")
                for m in EXPLICIT_SCRIPT_RUN_RE.finditer(s):
                    commands.add(m.group(1))
                # Also capture common install commands
                m_inst = re.match(r"^(npm|pnpm|yarn|bun|pip|uv|cargo)\s+(install|add|sync)\b.*", s)
                if m_inst:
                    commands.add(m_inst.group(0).split("#")[0].strip())

    local_targets: set[str] = set()
    ref_defs = _extract_reference_definitions(parsed.prose_lines)
    for _line_no, text in parsed.prose_lines:
        links, _ = _scan_markdown_links(text)
        for _is_img, _label, target in links:
            scheme, path_part, _frag = split_url_parts(target)
            if scheme or not path_part:
                continue
            status, _p, detail = path_index.resolve_link_path(file_path, path_part)
            if status == "ok" and detail:
                if detail.lower() not in ("readme.md", "readme.zh-cn.md"):
                    local_targets.add(_normalize_bilingual_target(detail))
    for _ref, (_ln, target) in ref_defs.items():
        scheme, path_part, _frag = split_url_parts(target)
        if not scheme and path_part:
            status, _p, detail = path_index.resolve_link_path(file_path, path_part)
            if status == "ok" and detail and detail.lower() not in ("readme.md", "readme.zh-cn.md"):
                local_targets.add(_normalize_bilingual_target(detail))

    h2_count = sum(1 for h in parsed.headings if h.level == 2)
    return {
        "commands": commands,
        "local_targets": local_targets,
        "h2_count": h2_count,
    }


def lint_single_readme(
    repo_root: Path,
    file_path: Path,
    path_index: RepoPathIndex,
    parsed_cache: dict[Path, ParsedMarkdown],
    pkg_scripts: set[str] | None,
    is_monorepo: bool,
    max_lines: int = 220,
) -> tuple[list[Finding], ParsedMarkdown]:
    rel_file = file_path.resolve().relative_to(repo_root.resolve()).as_posix()
    text = file_path.read_text(encoding="utf-8", errors="replace")
    parsed = parse_markdown(text)
    parsed_cache[file_path.resolve()] = parsed

    raw_findings: list[Finding] = []

    def add(line: int, severity: str, rule: str, message: str, fp_key: str) -> None:
        raw_findings.append(
            Finding(
                file=rel_file,
                line=line,
                severity=severity,
                rule=rule,
                message=message,
                fingerprint=_make_fingerprint(rel_file, rule, fp_key),
            )
        )

    # 1. Unclosed fences
    for start_line in parsed.unclosed_fence_lines:
        add(start_line, "error", "unclosed-fence", f"Fenced code block opened at line {start_line} is never closed.", f"fence:{start_line}")

    # 2. Check HTML tags across prose stream (multiline-aware)
    prose_joined_lines: list[tuple[int, int, int]] = []  # (start_offset, end_offset, line_no)
    chunks: list[str] = []
    offset = 0
    for line_no, ptext in parsed.prose_lines:
        cleaned = strip_inline_code(ptext)
        chunks.append(cleaned)
        end_off = offset + len(cleaned)
        prose_joined_lines.append((offset, end_off, line_no))
        offset = end_off + 1
    prose_blob = "\n".join(chunks)

    def offset_to_line(pos: int) -> int:
        for s_off, e_off, ln in prose_joined_lines:
            if s_off <= pos <= e_off:
                return ln
        return prose_joined_lines[-1][2] if prose_joined_lines else 1

    html_h1_count = 0
    in_picture_line: int | None = None
    picture_has_img = False
    badge_count = 0
    html_link_targets: list[tuple[int, str, bool]] = []  # (line, target, is_img)

    for m in HTML_TAG_RE.finditer(prose_blob):
        is_close = m.group(1) == "/"
        tag = m.group(2).lower()
        attr_str = m.group(3)
        line_no = offset_to_line(m.start())

        if tag == "h1" and not is_close:
            html_h1_count += 1
        elif tag == "picture":
            if not is_close:
                in_picture_line = line_no
                picture_has_img = False
            else:
                if in_picture_line is not None and not picture_has_img:
                    add(
                        in_picture_line,
                        "error",
                        "picture-missing-fallback",
                        "<picture> block is missing a fallback <img> element.",
                        f"picture:{in_picture_line}",
                    )
                in_picture_line = None
                picture_has_img = False
        elif tag == "img" and not is_close:
            if in_picture_line is not None:
                picture_has_img = True
            attrs = _extract_html_attrs(attr_str)
            if "alt" not in attrs:
                src_hint = attrs.get("src") or "<no-src>"
                add(
                    line_no,
                    "warning",
                    "img-missing-alt",
                    f"<img> tag is missing an alt attribute (use alt=\"\" for decorative images): {src_hint}",
                    f"img-alt:{src_hint}",
                )
            src_val = attrs.get("src")
            if src_val:
                if BADGE_HOST_RE.search(src_val):
                    badge_count += 1
                html_link_targets.append((line_no, src_val, True))
        elif tag == "source" and not is_close:
            attrs = _extract_html_attrs(attr_str)
            srcset = attrs.get("srcset")
            if srcset:
                s_clean = srcset.strip()
                # Safely handle single-target srcset; downgrade multi-entry/comma srcset to UNVERIFIED
                if "," in s_clean:
                    add(
                        line_no,
                        "unverified",
                        "srcset-complex",
                        f"Multi-descriptor or comma-containing srcset not parsed by stdlib subset: `{s_clean[:60]}`",
                        f"srcset:{s_clean[:40]}",
                    )
                else:
                    first_url = s_clean.split()[0]
                    html_link_targets.append((line_no, first_url, True))
        elif tag == "a" and not is_close:
            attrs = _extract_html_attrs(attr_str)
            href = attrs.get("href")
            if href:
                html_link_targets.append((line_no, href, False))

    if in_picture_line is not None:
        add(
            in_picture_line,
            "error",
            "picture-missing-fallback",
            "Unclosed <picture> block without fallback <img>.",
            f"picture-unclosed:{in_picture_line}",
        )

    # 3. Heading checks (H1 count, skip, emoji)
    total_h1 = sum(1 for h in parsed.headings if h.level == 1) + html_h1_count
    if total_h1 == 0:
        add(1, "warning", "h1-count", "README has no H1 heading (`# Title` or `<h1>`).", "h1:0")
    elif total_h1 > 1:
        add(parsed.headings[0].line if parsed.headings else 1, "warning", "h1-count", f"README has {total_h1} H1 headings; expected 1.", f"h1:{total_h1}")

    prev_level = 1 if html_h1_count > 0 else 0
    for h in parsed.headings:
        if prev_level > 0 and h.level > prev_level + 1:
            add(
                h.line,
                "warning",
                "heading-skip",
                f"Heading level jumps from H{prev_level} to H{h.level}: `{h.text}`",
                f"skip:{h.level}:{h.slug}",
            )
        prev_level = h.level
        if EMOJI_RE.search(h.text):
            add(
                h.line,
                "advisory",
                "heading-emoji",
                f"Heading contains decorative emoji: `{h.text}`",
                f"emoji:{h.slug}",
            )

    # 4. Link, image size, anchor, badge checks
    def verify_target(line_no: int, raw_target: str, is_img: bool) -> None:
        nonlocal badge_count
        if not raw_target or raw_target.startswith("javascript:"):
            return
        scheme, path_part, fragment = split_url_parts(raw_target)
        if scheme in EXTERNAL_SCHEMES:
            if is_img and BADGE_HOST_RE.search(raw_target):
                badge_count += 1
            return
        if scheme and len(scheme) == 1:
            # Windows drive letter like C:\... handled by local-path-leak
            return
        if scheme:
            add(line_no, "unverified", "unknown-url-scheme", f"Unrecognized link scheme `{scheme}:` in `{raw_target}`.", f"scheme:{raw_target}")
            return

        # Same-file anchor: #fragment
        if not path_part and fragment:
            frag_norm = fragment.strip().lower()
            if frag_norm not in parsed.anchors:
                add(
                    line_no,
                    "warning",
                    "broken-anchor",
                    f"Same-file anchor `#{fragment}` does not match any heading or HTML id.",
                    f"anchor:#{frag_norm}",
                )
            return

        # Local relative or repo-root path
        status, resolved_path, detail = path_index.resolve_link_path(file_path, path_part)
        if status == "outside_root":
            add(
                line_no,
                "error",
                "broken-local-link",
                f"Local link escapes repository root: `{raw_target}`",
                f"escape:{raw_target}",
            )
            return
        if status == "case_mismatch":
            add(
                line_no,
                "error",
                "broken-local-link",
                f"Case mismatch in local path `{raw_target}` (actual on disk/git: `{detail}`; breaks on Linux/GitHub).",
                f"case:{raw_target}",
            )
            return
        if status == "missing":
            add(
                line_no,
                "error",
                "broken-local-link",
                f"Local link target does not exist: `{raw_target}` (resolved `{detail}`).",
                f"missing:{raw_target}",
            )
            return
        if status != "ok" or resolved_path is None:
            return

        # Check local image file size & local SVG portability
        if resolved_path.is_file() and (is_img or resolved_path.suffix.lower() in IMAGE_EXTS):
            if resolved_path.suffix.lower() == ".svg":
                _lint_local_svg(resolved_path, detail or raw_target, line_no, add)
            try:
                sz = resolved_path.stat().st_size
            except OSError:
                sz = 0
            ext = resolved_path.suffix.lower()
            limit_bytes = 3 * 1024 * 1024 if ext in ANIMATED_IMAGE_EXTS else 500 * 1024
            if sz > 5 * 1024 * 1024:
                add(
                    line_no,
                    "warning",
                    "image-size-large",
                    f"Local image `{detail}` is {sz / (1024 * 1024):.2f} MiB (> 5 MiB); heavily slows README load.",
                    f"imgsize:{detail}",
                )
            elif sz > limit_bytes:
                limit_label = "3 MiB" if ext in ANIMATED_IMAGE_EXTS else "500 KiB"
                add(
                    line_no,
                    "warning",
                    "image-size-large",
                    f"Local image `{detail}` is {sz / 1024:.1f} KiB (exceeds recommended {limit_label}).",
                    f"imgsize:{detail}",
                )

        # Cross-file Markdown anchor verification
        if fragment and resolved_path.is_file() and resolved_path.suffix.lower() in (".md", ".markdown"):
            rp_key = resolved_path.resolve()
            if rp_key not in parsed_cache:
                parsed_cache[rp_key] = parse_markdown(resolved_path.read_text(encoding="utf-8", errors="replace"))
            target_parsed = parsed_cache[rp_key]
            frag_norm = fragment.strip().lower()
            if frag_norm not in target_parsed.anchors:
                add(
                    line_no,
                    "warning",
                    "broken-anchor",
                    f"Cross-file anchor `{raw_target}` not found in `{detail}`.",
                    f"xanchor:{detail}#{frag_norm}",
                )

    ref_defs = _extract_reference_definitions(parsed.prose_lines)
    for _ref_key, (ref_line, ref_target) in ref_defs.items():
        verify_target(ref_line, ref_target, is_img=False)

    for line_no, ptext in parsed.prose_lines:
        links, unv_reasons = _scan_markdown_links(ptext)
        for is_img, _label, target in links:
            verify_target(line_no, target, is_img=is_img)
        for reason in unv_reasons:
            add(line_no, "unverified", "link-parse-subset", f"Skipped complex link construct: {reason}", f"unv:{line_no}:{reason[:30]}")

    for line_no, target, is_img in html_link_targets:
        verify_target(line_no, target, is_img=is_img)

    if badge_count > 4:
        add(
            1,
            "advisory",
            "badge-fatigue",
            f"Detected {badge_count} badges (recommended <= 4 high-signal badges).",
            f"badges:{badge_count}",
        )

    # 5. Local path / secret / private IP leaks (covers BOTH prose and code blocks!)
    for idx, raw_line in enumerate(parsed.lines, start=1):
        for pat_name, pat in LOCAL_PATH_PATTERNS:
            for m in pat.finditer(raw_line):
                matched = m.group(1)
                if any(ph.lower() in matched.lower() for ph in SAFE_PATH_PLACEHOLDERS):
                    continue
                add(
                    idx,
                    "error",
                    "local-path-leak",
                    f"Possible machine-local absolute path ({pat_name}): `{redact_secret(matched, 8, 6)}`",
                    f"localpath:{pat_name}:{matched[:24]}",
                )
        for sec_name, pat in SECRET_PATTERNS:
            for m in pat.finditer(raw_line):
                matched = m.group(1)
                if any(ph in matched.lower() for ph in PLACEHOLDER_SECRET_MARKERS):
                    continue
                add(
                    idx,
                    "error",
                    "secret-leak",
                    f"Possible real credential leaked ({sec_name}): `{redact_secret(matched)}` (use obvious fictional placeholder).",
                    f"secret:{sec_name}:{hashlib.sha256(matched.encode()).hexdigest()[:8]}",
                )
        for m in PRIVATE_IP_RE.finditer(raw_line):
            ip_val = m.group(1)
            add(
                idx,
                "warning",
                "private-network-leak",
                f"Private LAN IP address `{ip_val}` found; verify it is not an internal host.",
                f"privip:{ip_val}",
            )

    # 6. Code fence checks (missing lang, Mermaid theme, explicit undeclared commands)
    for fence in parsed.fences:
        if not fence.lang:
            add(
                fence.start_line,
                "warning",
                "fence-missing-lang",
                f"Fenced code block at line {fence.start_line} has no language identifier (use `text` if plain output).",
                f"nolang:{fence.start_line}",
            )
        if fence.lang == "mermaid":
            if MERMAID_THEME_RE.search(fence.content):
                add(
                    fence.start_line,
                    "advisory",
                    "mermaid-hardcoded-theme",
                    "Mermaid diagram hardcodes a theme; omit theme init so GitHub adapts to light/dark mode automatically.",
                    f"mermaid-theme:{fence.start_line}",
                )
            for rel_off, mline in enumerate(fence.content.splitlines(), start=1):
                for lm in MERMAID_QUOTED_LABEL_RE.finditer(mline):
                    raw_label = lm.group(1) or lm.group(2) or lm.group(3) or ""
                    for seg in re.split(r"<br\s*/?>|\\n", raw_label, flags=re.IGNORECASE):
                        w = _visual_width(seg.strip())
                        if w > 18:
                            add(
                                fence.start_line + rel_off,
                                "advisory",
                                "mermaid-long-label",
                                f"Mermaid label line `{seg.strip()}` (width {w} > 18) may clip on GitHub; split with `<br/>` or shorten.",
                                f"mermaid-label:{seg.strip()[:24]}",
                            )
        if fence.lang in ("bash", "sh", "zsh", "shell", "powershell", "pwsh", "cmd", "console"):
            has_cd = bool(CD_CMD_RE.search(fence.content))
            for rel_off, cmd_line in enumerate(fence.content.splitlines(), start=1):
                stripped = cmd_line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                line_num = fence.start_line + rel_off
                # Check explicit `npm|pnpm|yarn|bun run <script>`
                for m in EXPLICIT_PKG_RUN_RE.finditer(stripped):
                    script_name = m.group(2)
                    if "<" in script_name or ">" in script_name:
                        continue
                    if is_monorepo or has_cd:
                        add(
                            line_num,
                            "unverified",
                            "command-context-ambiguous",
                            f"Skipped verifying `{m.group(1)} run {script_name}` (monorepo or `cd` context).",
                            f"cmd-unv:{script_name}",
                        )
                    elif pkg_scripts is not None and script_name not in pkg_scripts:
                        add(
                            line_num,
                            "warning",
                            "command-not-declared",
                            f"Command `{m.group(1)} run {script_name}` is not declared in root `package.json` scripts.",
                            f"pkgscript:{script_name}",
                        )
                # Check explicit local script paths (`python scripts/foo.py`, `node scripts/bar.mjs`)
                for m in EXPLICIT_SCRIPT_RUN_RE.finditer(stripped):
                    script_rel = m.group(1)
                    if "<" in script_rel or ">" in script_rel or "*" in script_rel:
                        continue
                    if has_cd:
                        add(
                            line_num,
                            "unverified",
                            "command-context-ambiguous",
                            f"Skipped verifying `{script_rel}` inside code block containing `cd`.",
                            f"script-unv:{script_rel}",
                        )
                        continue
                    st, _rp, _det = path_index.resolve_link_path(repo_root / "README.md", script_rel)
                    if st != "ok":
                        add(
                            line_num,
                            "warning",
                            "command-not-declared",
                            f"Referenced local script `{script_rel}` not found in repository ({st}).",
                            f"script:{script_rel}",
                        )

    # 7. Advisory writing quality checks (prose only, never blocks by default)
    consecutive_prose = 0
    para_start = 1
    for line_no, ptext in parsed.prose_lines:
        stripped = ptext.strip()
        lower = stripped.lower()
        for phrase in AI_SLOP_PHRASES_EN:
            if phrase in lower:
                add(line_no, "advisory", "ai-slop-phrase", f"High-cliche phrase detected: `{phrase}`", f"slop:{phrase}")
        for phrase in AI_SLOP_PHRASES_ZH:
            if phrase in stripped:
                add(line_no, "advisory", "ai-slop-phrase", f"High-cliche phrase detected: `{phrase}`", f"slop:{phrase}")
        m_cnt = HARDCODED_COUNT_RE.search(stripped)
        if m_cnt:
            add(
                line_no,
                "advisory",
                "hardcoded-count",
                f"Potentially volatile hardcoded count `{m_cnt.group(0)}`; consider describing scope or using a live badge.",
                f"count:{m_cnt.group(0)}",
            )

        # Wall-of-text detection
        if re.match(r"^[-*+]\s+", stripped) and len(stripped) > 260:
            add(
                line_no,
                "advisory",
                "wall-of-text",
                f"Bullet item is {len(stripped)} chars (> 260); tighten to improve scannability.",
                f"bullet:{line_no}",
            )
        is_plain_para = bool(
            stripped
            and not stripped.startswith(("#", "-", "*", "+", ">", "|", "<", "---"))
            and not re.match(r"^\d+\.\s+", stripped)
        )
        if is_plain_para:
            if consecutive_prose == 0:
                para_start = line_no
            consecutive_prose += 1
        else:
            if consecutive_prose > 5:
                add(
                    para_start,
                    "advisory",
                    "wall-of-text",
                    f"Paragraph starting at line {para_start} spans {consecutive_prose} consecutive lines (> 5).",
                    f"para:{para_start}",
                )
            consecutive_prose = 0
    if consecutive_prose > 5:
        add(
            para_start,
            "advisory",
            "wall-of-text",
            f"Paragraph starting at line {para_start} spans {consecutive_prose} consecutive lines (> 5).",
            f"para:{para_start}",
        )

    if len(parsed.lines) > max_lines:
        add(
            1,
            "advisory",
            "long-readme",
            f"README is {len(parsed.lines)} lines (> {max_lines}); consider moving deep reference sections to `docs/` or `<details>`.",
            f"length:{len(parsed.lines)}",
        )

    # 8. Process inline disable directives (must specify valid known rules; report unused disables!)
    file_disabled_rules: dict[str, int] = {}  # rule -> directive line
    line_disabled_rules: dict[tuple[int, str], int] = {}  # (target_line, rule) -> directive line
    used_directives: set[tuple[int, str]] = set()

    for d in parsed.disables:
        if not d.rules:
            add(
                d.line,
                "warning",
                "invalid-disable-directive",
                f"Disable directive at line {d.line} must explicitly name at least one rule ID.",
                f"inv-disable:{d.line}",
            )
            continue
        for rule in d.rules:
            if rule not in KNOWN_RULES:
                add(
                    d.line,
                    "warning",
                    "invalid-disable-directive",
                    f"Unknown rule ID `{rule}` in disable directive at line {d.line}.",
                    f"unk-disable:{d.line}:{rule}",
                )
                continue
            if d.target_line is None:
                file_disabled_rules[rule] = d.line
            else:
                line_disabled_rules[(d.target_line, rule)] = d.line

    filtered: list[Finding] = []
    for f in raw_findings:
        if f.rule in ("invalid-disable-directive", "unused-disable-directive"):
            filtered.append(f)
            continue
        if (f.line, f.rule) in line_disabled_rules:
            used_directives.add((line_disabled_rules[(f.line, f.rule)], f.rule))
            continue
        if f.rule in file_disabled_rules:
            used_directives.add((file_disabled_rules[f.rule], f.rule))
            continue
        filtered.append(f)

    # Report stale/unused disable directives
    for (target_line, rule), d_line in line_disabled_rules.items():
        if (d_line, rule) not in used_directives:
            filtered.append(
                Finding(
                    file=rel_file,
                    line=d_line,
                    severity="warning",
                    rule="unused-disable-directive",
                    message=f"Unused disable directive for `{rule}` (targeting line {target_line}).",
                    fingerprint=_make_fingerprint(rel_file, "unused-disable-directive", f"{d_line}:{rule}"),
                )
            )
    for rule, d_line in file_disabled_rules.items():
        if (d_line, rule) not in used_directives:
            filtered.append(
                Finding(
                    file=rel_file,
                    line=d_line,
                    severity="warning",
                    rule="unused-disable-directive",
                    message=f"Unused file-level disable directive for `{rule}`.",
                    fingerprint=_make_fingerprint(rel_file, "unused-disable-directive", f"file:{d_line}:{rule}"),
                )
            )

    return filtered, parsed


def check_bilingual_pair(
    repo_root: Path,
    primary_path: Path,
    secondary_path: Path,
    path_index: RepoPathIndex,
    parsed_primary: ParsedMarkdown | None,
    parsed_secondary: ParsedMarkdown | None,
) -> list[Finding]:
    findings: list[Finding] = []
    p_rel = primary_path.resolve().relative_to(repo_root.resolve()).as_posix()
    s_rel = secondary_path.resolve().relative_to(repo_root.resolve()).as_posix()

    if not secondary_path.is_file():
        findings.append(
            Finding(
                file=p_rel,
                line=1,
                severity="error",
                rule="bilingual-missing-pair",
                message=f"Bilingual check enabled but paired file `{s_rel}` does not exist.",
                fingerprint=_make_fingerprint(p_rel, "bilingual-missing-pair", s_rel),
            )
        )
        return findings

    assert parsed_primary is not None and parsed_secondary is not None

    # Check mutual language switcher links
    p_text = "\n".join(t for _, t in parsed_primary.prose_lines)
    s_text = "\n".join(t for _, t in parsed_secondary.prose_lines)
    if secondary_path.name not in p_text:
        findings.append(
            Finding(
                file=p_rel,
                line=1,
                severity="error",
                rule="bilingual-missing-switcher",
                message=f"`{p_rel}` does not link to paired `{secondary_path.name}`.",
                fingerprint=_make_fingerprint(p_rel, "bilingual-missing-switcher", secondary_path.name),
            )
        )
    if primary_path.name not in s_text:
        findings.append(
            Finding(
                file=s_rel,
                line=1,
                severity="error",
                rule="bilingual-missing-switcher",
                message=f"`{s_rel}` does not link back to primary `{primary_path.name}`.",
                fingerprint=_make_fingerprint(s_rel, "bilingual-missing-switcher", primary_path.name),
            )
        )

    # Compare key objective facts (commands & local link/image targets), not naive line counts
    f_primary = _extract_key_facts(parsed_primary, primary_path, path_index)
    f_secondary = _extract_key_facts(parsed_secondary, secondary_path, path_index)

    cmd_only_primary = sorted(f_primary["commands"] - f_secondary["commands"])
    cmd_only_secondary = sorted(f_secondary["commands"] - f_primary["commands"])
    if cmd_only_primary or cmd_only_secondary:
        findings.append(
            Finding(
                file=s_rel,
                line=1,
                severity="warning",
                rule="bilingual-fact-drift",
                message=(
                    f"Command mismatch between `{p_rel}` and `{s_rel}`: "
                    f"only in {p_rel}={cmd_only_primary}; only in {s_rel}={cmd_only_secondary}"
                ),
                fingerprint=_make_fingerprint(s_rel, "bilingual-fact-drift", f"cmds:{cmd_only_primary}:{cmd_only_secondary}"),
            )
        )

    link_only_primary = sorted(f_primary["local_targets"] - f_secondary["local_targets"])
    link_only_secondary = sorted(f_secondary["local_targets"] - f_primary["local_targets"])
    if link_only_primary or link_only_secondary:
        findings.append(
            Finding(
                file=s_rel,
                line=1,
                severity="warning",
                rule="bilingual-fact-drift",
                message=(
                    f"Local file/asset links differ between `{p_rel}` and `{s_rel}`: "
                    f"only in {p_rel}={link_only_primary}; only in {s_rel}={link_only_secondary}"
                ),
                fingerprint=_make_fingerprint(s_rel, "bilingual-fact-drift", f"links:{link_only_primary}:{link_only_secondary}"),
            )
        )

    if f_primary["h2_count"] != f_secondary["h2_count"]:
        findings.append(
            Finding(
                file=s_rel,
                line=1,
                severity="advisory",
                rule="bilingual-structure-diff",
                message=(
                    f"H2 section count differs ({p_rel}: {f_primary['h2_count']} vs {s_rel}: {f_secondary['h2_count']}); "
                    "allowed when localized intentionally, verify nothing critical was dropped."
                ),
                fingerprint=_make_fingerprint(s_rel, "bilingual-structure-diff", f"{f_primary['h2_count']}:{f_secondary['h2_count']}"),
            )
        )

    return findings


def run_lint(
    repo_root: Path,
    readme_rel: str = "README.md",
    bilingual: bool | None = None,
    secondary_rel: str = "README.zh-CN.md",
    max_lines: int = 220,
    baseline_fps: set[str] | None = None,
    fail_on_warning: bool = False,
    fail_on_rules: set[str] | None = None,
) -> dict[str, Any]:
    root = repo_root.resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Repository directory does not exist: {root}")

    primary_path = (root / readme_rel).resolve()
    try:
        primary_path.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"README path escapes repository root: {readme_rel}") from exc
    if not primary_path.is_file():
        raise FileNotFoundError(f"Primary README not found: {primary_path}")

    secondary_path = (root / secondary_rel).resolve()
    auto_bilingual = secondary_path.is_file()
    check_bi = auto_bilingual if bilingual is None else bilingual

    path_index = RepoPathIndex(root)
    pkg_scripts, is_monorepo = _load_root_package_scripts(root)
    parsed_cache: dict[Path, ParsedMarkdown] = {}

    findings, parsed_primary = lint_single_readme(
        root, primary_path, path_index, parsed_cache, pkg_scripts, is_monorepo, max_lines=max_lines
    )

    parsed_secondary: ParsedMarkdown | None = None
    files_checked = [primary_path.relative_to(root).as_posix()]
    if check_bi:
        if secondary_path.is_file():
            sec_findings, parsed_secondary = lint_single_readme(
                root, secondary_path, path_index, parsed_cache, pkg_scripts, is_monorepo, max_lines=max_lines
            )
            findings.extend(sec_findings)
            files_checked.append(secondary_path.relative_to(root).as_posix())
        findings.extend(
            check_bilingual_pair(root, primary_path, secondary_path, path_index, parsed_primary, parsed_secondary)
        )

    # Apply optional baseline suppression (Mode C incremental governance)
    suppressed_count = 0
    active_findings: list[Finding] = []
    if baseline_fps:
        for f in findings:
            if f.fingerprint in baseline_fps:
                suppressed_count += 1
            else:
                active_findings.append(f)
    else:
        active_findings = findings

    counts = {"error": 0, "warning": 0, "advisory": 0, "unverified": 0}
    blocking_findings: list[Finding] = []
    promoted_rules = fail_on_rules or set()

    for f in active_findings:
        counts[f.severity] = counts.get(f.severity, 0) + 1
        if f.severity == "error":
            blocking_findings.append(f)
        elif f.severity == "warning" and (fail_on_warning or f.rule in promoted_rules):
            blocking_findings.append(f)

    passed = len(blocking_findings) == 0
    return {
        "ok": passed,
        "repo_root": str(root),
        "files_checked": files_checked,
        "bilingual_checked": check_bi,
        "counts": counts,
        "suppressed_by_baseline": suppressed_count,
        "blocking_count": len(blocking_findings),
        "findings": [f.to_dict() for f in active_findings],
        "all_fingerprints": sorted({f.fingerprint for f in findings}),
    }


def render_text_report(result: dict[str, Any]) -> str:
    c = result["counts"]
    status = "PASS" if result["ok"] else "FAIL"
    lines = [
        f"README Lint [{status}] — {', '.join(result['files_checked'])}",
        f"Summary: error={c['error']}  warning={c['warning']}  advisory={c['advisory']}  unverified={c['unverified']}  (baseline_suppressed={result['suppressed_by_baseline']})",
    ]
    if not result["findings"]:
        lines.append("No findings.")
        return "\n".join(lines) + "\n"

    order = {"error": 0, "warning": 1, "unverified": 2, "advisory": 3}
    sorted_f = sorted(result["findings"], key=lambda x: (order.get(x["severity"], 9), x["file"], x["line"]))
    for f in sorted_f:
        tag = f["severity"].upper()
        lines.append(f"  [{tag:10s}] {f['file']}:{f['line']} ({f['rule']}) {f['message']}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    try:
        check_python_version()
    except RuntimeError as exc:
        print(f"[TOOL ERROR] {exc}", file=sys.stderr)
        return 3

    parser = argparse.ArgumentParser(
        description="Deterministic README linter for hohum-readme (Python 3.11+ stdlib only)."
    )
    parser.add_argument("repo", nargs="?", default=".", help="Target repository root (default: .)")
    parser.add_argument("--readme", default="README.md", help="Primary README relative path (default: README.md)")
    parser.add_argument("--secondary", default="README.zh-CN.md", help="Paired bilingual README relative path")
    parser.add_argument("--bilingual", action="store_true", help="Require bilingual paired file and mutual links")
    parser.add_argument("--no-bilingual", action="store_true", help="Skip bilingual check even if paired file exists")
    parser.add_argument("--max-lines", type=int, default=220, help="Advisory line-count threshold (default: 220)")
    parser.add_argument("--fail-on-warning", action="store_true", help="Promote all warnings to blocking (advisories never block)")
    parser.add_argument("--fail-on", default="", help="Comma-separated warning rule IDs to promote to blocking")
    parser.add_argument("--baseline", default="", help="JSON baseline file of existing finding fingerprints to suppress")
    parser.add_argument("--write-baseline", default="", help="Write current finding fingerprints to JSON baseline file")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(argv)

    if args.bilingual and args.no_bilingual:
        print("[TOOL ERROR] Cannot combine --bilingual and --no-bilingual", file=sys.stderr)
        return 3

    bilingual_opt: bool | None = True if args.bilingual else (False if args.no_bilingual else None)
    promoted = {r.strip().lower() for r in args.fail_on.split(",") if r.strip()}
    unknown_promoted = promoted - KNOWN_RULES
    if unknown_promoted:
        print(f"[TOOL ERROR] Unknown rule(s) in --fail-on: {', '.join(sorted(unknown_promoted))}", file=sys.stderr)
        return 3

    baseline_fps: set[str] | None = None
    if args.baseline:
        bp = Path(args.baseline)
        try:
            data = json.loads(bp.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("fingerprints"), list):
                raise ValueError("Baseline JSON must contain a 'fingerprints' list")
            baseline_fps = {str(x) for x in data["fingerprints"]}
        except Exception as exc:
            print(f"[TOOL ERROR] Failed to read baseline {bp}: {exc}", file=sys.stderr)
            return 3

    try:
        res = run_lint(
            repo_root=Path(args.repo),
            readme_rel=args.readme,
            bilingual=bilingual_opt,
            secondary_rel=args.secondary,
            max_lines=args.max_lines,
            baseline_fps=baseline_fps,
            fail_on_warning=args.fail_on_warning,
            fail_on_rules=promoted,
        )
    except Exception as exc:
        print(f"[TOOL ERROR] {exc}", file=sys.stderr)
        return 3

    if args.write_baseline:
        out_bp = Path(args.write_baseline)
        out_bp.parent.mkdir(parents=True, exist_ok=True)
        out_bp.write_text(
            json.dumps({"version": 1, "fingerprints": res["all_fingerprints"]}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    if args.as_json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(render_text_report(res), end="")

    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
