#!/usr/bin/env python3
"""Stage 0: Strictly read-only repository fact inventory for hohum-readme.

Never executes target repository code or shell commands. Separates facts into
declared / verified / unknown with concrete evidence paths.
Requires Python 3.11+ (stdlib only, uses built-in tomllib).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

from _common import (
    IMAGE_EXTS,
    check_python_version,
    parse_markdown,
    walk_repo_files,
)

DOC_CANDIDATES = (
    "README.md",
    "README.zh-CN.md",
    "AGENTS.md",
    "SKILL.md",
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    "LICENSE",
    "LICENSE.md",
    "docs/ARCHITECTURE.md",
    "docs/glossary.md",
)

SCRIPT_EXTS = frozenset({".py", ".mjs", ".cjs", ".js", ".ts", ".sh", ".ps1"})

MAKEFILE_TARGET_RE = re.compile(r"^([A-Za-z0-9_.-]+)\s*:(?![=])")


def _detect_git_remote(repo_root: Path) -> str | None:
    try:
        res = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except Exception:
        pass
    return None


def _read_package_json(repo_root: Path) -> dict[str, Any] | None:
    p = repo_root / "package.json"
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        return data
    except Exception:
        return None


def _read_pyproject(repo_root: Path) -> dict[str, Any] | None:
    p = repo_root / "pyproject.toml"
    if not p.is_file():
        return None
    try:
        data = tomllib.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _read_cargo_toml(repo_root: Path) -> dict[str, Any] | None:
    p = repo_root / "Cargo.toml"
    if not p.is_file():
        return None
    try:
        data = tomllib.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _read_makefile_targets(repo_root: Path) -> list[str]:
    p = repo_root / "Makefile"
    if not p.is_file():
        return []
    targets: list[str] = []
    try:
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith(".") or line.startswith("\t") or line.startswith("#"):
                continue
            m = MAKEFILE_TARGET_RE.match(line)
            if m:
                targets.append(m.group(1))
    except OSError:
        return []
    return targets


def _detect_package_manager(repo_root: Path) -> tuple[str | None, str | None]:
    lock_map = (
        ("pnpm-lock.yaml", "pnpm"),
        ("yarn.lock", "yarn"),
        ("bun.lockb", "bun"),
        ("bun.lock", "bun"),
        ("package-lock.json", "npm"),
    )
    for fname, pm in lock_map:
        if (repo_root / fname).is_file():
            return (pm, fname)
    if (repo_root / "package.json").is_file():
        return ("npm", "package.json")
    return (None, None)


def _detect_license(repo_root: Path, pkg: dict[str, Any] | None) -> dict[str, Any]:
    for cand in ("LICENSE", "LICENSE.md", "LICENSE.txt"):
        lp = repo_root / cand
        if lp.is_file():
            head = lp.read_text(encoding="utf-8", errors="replace")[:400]
            kind = "Unknown"
            if "MIT License" in head:
                kind = "MIT"
            elif "Apache License" in head:
                kind = "Apache-2.0"
            elif "GNU GENERAL PUBLIC LICENSE" in head:
                kind = "GPL"
            elif "BSD" in head:
                kind = "BSD"
            return {"status": "verified", "value": kind, "evidence": cand}
    if pkg and isinstance(pkg.get("license"), str):
        return {"status": "declared", "value": pkg["license"], "evidence": "package.json#license"}
    if pkg and pkg.get("private") is True:
        return {"status": "declared", "value": "private (all rights reserved)", "evidence": "package.json#private"}
    return {"status": "unknown", "value": None, "evidence": None}


def _detect_workspace_monorepo(repo_root: Path, pkg: dict[str, Any] | None, cargo: dict[str, Any] | None) -> dict[str, Any]:
    reasons: list[str] = []
    if (repo_root / "pnpm-workspace.yaml").is_file():
        reasons.append("pnpm-workspace.yaml")
    if pkg and "workspaces" in pkg:
        reasons.append("package.json#workspaces")
    if cargo and "workspace" in cargo:
        reasons.append("Cargo.toml#workspace")
    if (repo_root / "packages").is_dir() or (repo_root / "apps").is_dir():
        reasons.append("packages/ or apps/ directory")
    return {"is_monorepo": bool(reasons), "evidence": reasons}


def _infer_archetype(
    repo_root: Path,
    pkg: dict[str, Any] | None,
    pyproject: dict[str, Any] | None,
    cargo: dict[str, Any] | None,
    existing_docs: list[str],
    top_dirs: list[str],
) -> dict[str, Any]:
    reasons: list[str] = []
    # 1. Agent skill or spec repository
    has_skill = (repo_root / "SKILL.md").is_file() or any(
        (repo_root / "skills").glob("*/SKILL.md")
    ) if (repo_root / "skills").is_dir() else (repo_root / "SKILL.md").is_file()
    if has_skill:
        reasons.append("Found SKILL.md")
        return {"suggested": "agent-skill-spec", "confidence": "high", "reasons": reasons}

    # 2. Brand / assets / knowledge hub
    if ("specs" in top_dirs and "tokens" in top_dirs) or (
        pkg is None and pyproject is None and cargo is None and not (repo_root / "src").is_dir()
    ):
        reasons.append("Spec/asset/document-centric layout without primary app runtime manifest")
        return {"suggested": "brand-hub", "confidence": "medium", "reasons": reasons}

    # 3. Product / web app
    deps: dict[str, Any] = {}
    if pkg:
        deps.update(pkg.get("dependencies") or {})
        deps.update(pkg.get("devDependencies") or {})
    web_markers = {"next", "astro", "vite", "nuxt", "react", "vue", "svelte", "@sveltejs/kit"}
    matched_web = sorted(web_markers.intersection(deps.keys()))
    if matched_web and not (pkg and (pkg.get("bin") or pkg.get("exports"))):
        reasons.append(f"Web/app framework dependencies detected: {', '.join(matched_web)}")
        return {"suggested": "product-app", "confidence": "high", "reasons": reasons}

    # 4. CLI / library
    if pkg and (pkg.get("bin") or pkg.get("exports") or pkg.get("main")):
        reasons.append("package.json declares bin/exports/main")
        return {"suggested": "cli-lib", "confidence": "high", "reasons": reasons}
    if pyproject or cargo:
        reasons.append("Python/Rust package manifest detected")
        return {"suggested": "cli-lib", "confidence": "medium", "reasons": reasons}

    return {"suggested": "product-app", "confidence": "low", "reasons": ["Fallback default; confirm manually"]}


def inventory_repository(repo_root: Path) -> dict[str, Any]:
    root = repo_root.resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Repository directory does not exist: {root}")

    top_dirs = sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith(".") and p.name != "node_modules")
    top_files = sorted(p.name for p in root.iterdir() if p.is_file())

    existing_docs = [rel for rel in DOC_CANDIDATES if (root / rel).is_file()]
    pkg = _read_package_json(root)
    pyproject = _read_pyproject(root)
    cargo = _read_cargo_toml(root)
    makefile_targets = _read_makefile_targets(root)
    pm, pm_evidence = _detect_package_manager(root)
    license_info = _detect_license(root, pkg)
    monorepo = _detect_workspace_monorepo(root, pkg, cargo)
    git_remote = _detect_git_remote(root)

    # Declared entrypoints (strictly read-only, never executed)
    declared_commands: list[dict[str, str]] = []
    if pkg and isinstance(pkg.get("scripts"), dict):
        runner = pm or "npm"
        for name, cmd in pkg["scripts"].items():
            invoke = f"{runner} run {name}" if runner in ("npm", "pnpm", "yarn", "bun") else f"npm run {name}"
            declared_commands.append(
                {
                    "status": "declared",
                    "command": invoke,
                    "raw": str(cmd),
                    "evidence": f"package.json#scripts.{name}",
                }
            )
    if pyproject:
        project_tbl = pyproject.get("project") or {}
        if isinstance(project_tbl.get("scripts"), dict):
            for name, target in project_tbl["scripts"].items():
                declared_commands.append(
                    {
                        "status": "declared",
                        "command": name,
                        "raw": str(target),
                        "evidence": f"pyproject.toml#project.scripts.{name}",
                    }
                )
    for target in makefile_targets:
        declared_commands.append(
            {
                "status": "declared",
                "command": f"make {target}",
                "raw": target,
                "evidence": f"Makefile#{target}",
            }
        )

    # Discover scripts and visual assets
    repo_scripts: list[dict[str, Any]] = []
    visual_assets: list[dict[str, Any]] = []
    lang_counts: dict[str, int] = {}

    for fpath in walk_repo_files(root):
        rel = fpath.relative_to(root).as_posix()
        ext = fpath.suffix.lower()
        if ext:
            lang_counts[ext] = lang_counts.get(ext, 0) + 1
        if ext in IMAGE_EXTS:
            try:
                size_bytes = fpath.stat().st_size
            except OSError:
                size_bytes = -1
            visual_assets.append(
                {
                    "path": rel,
                    "format": ext.lstrip("."),
                    "size_bytes": size_bytes,
                    "size_kib": round(size_bytes / 1024, 1) if size_bytes >= 0 else None,
                }
            )
        if rel.startswith("scripts/") and ext in SCRIPT_EXTS and not fpath.name.startswith("_"):
            repo_scripts.append({"status": "verified", "path": rel})

    # Existing README quick snapshot
    readme_snapshots: dict[str, Any] = {}
    for rname in ("README.md", "README.zh-CN.md"):
        rp = root / rname
        if rp.is_file():
            content = rp.read_text(encoding="utf-8", errors="replace")
            parsed = parse_markdown(content)
            readme_snapshots[rname] = {
                "lines": len(parsed.lines),
                "h1_count": sum(1 for h in parsed.headings if h.level == 1),
                "h2_headings": [h.text for h in parsed.headings if h.level == 2],
                "code_fences": len(parsed.fences),
            }

    # Publish / brand hints
    publish_targets: list[str] = ["github"]
    if pkg and pkg.get("private") is not True and pkg.get("name"):
        publish_targets.append("npm")
    if pyproject and isinstance(pyproject.get("project"), dict) and pyproject["project"].get("name"):
        publish_targets.append("pypi")

    is_hohum_repo = root.name.lower().startswith("hohum") or (git_remote is not None and "ho-hum" in git_remote.lower())

    archetype = _infer_archetype(root, pkg, pyproject, cargo, existing_docs, top_dirs)

    # Requirements / runtimes
    runtimes: list[dict[str, Any]] = []
    if pkg and isinstance(pkg.get("engines"), dict):
        for k, v in pkg["engines"].items():
            runtimes.append({"name": k, "spec": str(v), "status": "declared", "evidence": f"package.json#engines.{k}"})
    if pyproject and isinstance(pyproject.get("project"), dict):
        req_py = pyproject["project"].get("requires-python")
        if req_py:
            runtimes.append(
                {
                    "name": "python",
                    "spec": str(req_py),
                    "status": "declared",
                    "evidence": "pyproject.toml#project.requires-python",
                }
            )

    top_exts = sorted(lang_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:10]

    return {
        "repo_name": root.name,
        "repo_root": str(root),
        "git_remote": {"status": "verified" if git_remote else "unknown", "value": git_remote},
        "mode_suggestion": "Mode B (refactor)" if "README.md" in existing_docs else "Mode A (new)",
        "archetype": archetype,
        "brand_overlay": "ho-hum" if is_hohum_repo else "none",
        "publish_targets": publish_targets,
        "monorepo": monorepo,
        "license": license_info,
        "package_manager": {"status": "verified" if pm else "unknown", "value": pm, "evidence": pm_evidence},
        "runtimes": runtimes,
        "top_dirs": top_dirs,
        "top_files": top_files,
        "existing_docs": existing_docs,
        "readme_snapshots": readme_snapshots,
        "declared_commands": declared_commands,
        "repo_scripts": repo_scripts,
        "visual_assets": visual_assets[:60],
        "visual_assets_total": len(visual_assets),
        "top_extensions": [{"ext": ext, "count": cnt} for ext, cnt in top_exts],
        "unknowns": [
            item
            for item, cond in (
                ("runtime_verified (commands are declared only, not executed by inventory)", bool(declared_commands)),
                ("license (no LICENSE file or manifest license field found)", license_info["status"] == "unknown"),
                ("visual_assets (no image files found in repository)", len(visual_assets) == 0),
            )
            if cond
        ],
    }


def render_markdown(inv: dict[str, Any]) -> str:
    lines: list[str] = [
        f"# Repository Fact Inventory: `{inv['repo_name']}`",
        "",
        f"- **Suggested Mode**: {inv['mode_suggestion']}",
        f"- **Suggested Archetype**: `{inv['archetype']['suggested']}` (confidence: {inv['archetype']['confidence']}; {', '.join(inv['archetype']['reasons'])})",
        f"- **Brand Overlay**: `{inv['brand_overlay']}`",
        f"- **Publish Targets**: {', '.join(inv['publish_targets'])}",
        f"- **Monorepo**: {inv['monorepo']['is_monorepo']} ({', '.join(inv['monorepo']['evidence']) or 'single-root'})",
        f"- **License**: `{inv['license']['value']}` ({inv['license']['status']}, evidence: `{inv['license']['evidence']}`)",
        f"- **Package Manager**: `{inv['package_manager']['value']}` ({inv['package_manager']['status']}, evidence: `{inv['package_manager']['evidence']}`)",
        f"- **Existing Docs**: {', '.join(f'`{d}`' for d in inv['existing_docs']) or 'none'}",
        "",
        "## Declared Commands (Read-Only, Not Executed)",
    ]
    if inv["declared_commands"]:
        for c in inv["declared_commands"][:25]:
            lines.append(f"- `{c['command']}` (evidence: `{c['evidence']}`)")
    else:
        lines.append("- None detected in root manifests.")

    lines.extend(["", "## Repository Scripts (`scripts/`)"])
    if inv["repo_scripts"]:
        for s in inv["repo_scripts"]:
            lines.append(f"- `{s['path']}`")
    else:
        lines.append("- None.")

    lines.extend(["", f"## Existing Visual Assets ({inv['visual_assets_total']} found)"])
    if inv["visual_assets"]:
        for a in inv["visual_assets"][:20]:
            lines.append(f"- `{a['path']}` ({a['format']}, {a['size_kib']} KiB)")
        if inv["visual_assets_total"] > 20:
            lines.append(f"- ... and {inv['visual_assets_total'] - 20} more")
    else:
        lines.append("- None.")

    if inv["readme_snapshots"]:
        lines.extend(["", "## Existing README Snapshot"])
        for name, snap in inv["readme_snapshots"].items():
            lines.append(
                f"- `{name}`: {snap['lines']} lines, H1={snap['h1_count']}, H2={len(snap['h2_headings'])}, code_fences={snap['code_fences']}"
            )

    if inv["unknowns"]:
        lines.extend(["", "## Unknowns / Requires Verification"])
        for u in inv["unknowns"]:
            lines.append(f"- {u}")

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    try:
        check_python_version()
    except RuntimeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 3

    parser = argparse.ArgumentParser(
        description="Read-only repository fact inventory for hohum-readme (Python 3.11+ stdlib only)."
    )
    parser.add_argument("repo", nargs="?", default=".", help="Path to target repository root (default: .)")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown", help="Output format")
    args = parser.parse_args(argv)

    try:
        inv = inventory_repository(Path(args.repo))
    except Exception as exc:
        print(f"[TOOL ERROR] {exc}", file=sys.stderr)
        return 3

    if args.format == "json":
        print(json.dumps(inv, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(inv), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
