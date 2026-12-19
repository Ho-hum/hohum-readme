#!/usr/bin/env python3
"""Comprehensive positive & negative fixture tests for hohum-readme tools."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import inventory_repo  # noqa: E402
import lint_readme  # noqa: E402
import preview_svg  # noqa: E402


class TestReadmeTools(unittest.TestCase):
    def _make_repo(self, files: dict[str, str | bytes]) -> Path:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        for rel, content in files.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                p.write_bytes(content)
            else:
                p.write_text(content, encoding="utf-8")
        return root

    def test_clean_readme_zero_false_positives(self) -> None:
        root = self._make_repo(
            {
                "LICENSE": "MIT License\n",
                "package.json": json.dumps(
                    {
                        "name": "demo-app",
                        "scripts": {"dev": "vite", "build": "vite build", "test": "vitest"},
                    }
                ),
                "assets/demo-light.png": b"\x89PNG\r\n\x1a\n" + b"0" * 100,
                "assets/demo-dark.png": b"\x89PNG\r\n\x1a\n" + b"0" * 100,
                "docs/ARCHITECTURE.md": "# Architecture\n\n## Data Flow\n\n### 细节说明\n",
                "README.md": (
                    "# Demo App\n\n"
                    "Fast local formatter for CSV invoices.\n\n"
                    "<picture>\n"
                    '  <source media="(prefers-color-scheme: dark)" srcset="./assets/demo-dark.png">\n'
                    '  <source media="(prefers-color-scheme: light)" srcset="./assets/demo-light.png">\n'
                    '  <img alt="Demo preview" src="./assets/demo-light.png" width="720">\n'
                    "</picture>\n\n"
                    '<img src="./assets/demo-light.png" alt="">\n\n'
                    "## Quick Start\n\n"
                    "```bash\n"
                    "npm install\n"
                    "npm run dev\n"
                    "```\n\n"
                    "See [Architecture](./docs/ARCHITECTURE.md#data-flow), "
                    "[细节](./docs/ARCHITECTURE.md#细节说明), and [Quick Start](#quick-start).\n\n"
                    "Also supports nested badge [![Build](https://img.shields.io/badge/ci-pass-green)](https://example.com).\n"
                ),
            }
        )
        res = lint_readme.run_lint(root)
        self.assertTrue(res["ok"], res["findings"])
        self.assertEqual(res["counts"]["error"], 0)
        self.assertEqual(res["counts"]["warning"], 0)
        self.assertEqual(res["counts"]["advisory"], 0)

    def test_gfm_nested_fences_do_not_break_headings_or_links(self) -> None:
        root = self._make_repo(
            {
                "README.md": (
                    "# Fence Test\n\n"
                    "````markdown\n"
                    "# Fake H1 inside 4-backtick fence\n"
                    "```bash\n"
                    "echo hi\n"
                    "```\n"
                    "[broken](./does-not-exist.md)\n"
                    "````\n\n"
                    "~~~text\n"
                    "# Fake H1 inside tilde fence\n"
                    "~~~\n"
                )
            }
        )
        res = lint_readme.run_lint(root)
        self.assertTrue(res["ok"], res["findings"])
        self.assertEqual(res["counts"]["error"], 0)
        self.assertEqual(res["counts"]["warning"], 0)

    def test_case_mismatch_and_path_escape_are_blocking_errors(self) -> None:
        root = self._make_repo(
            {
                "docs/Guide.md": "# Guide\n",
                "README.md": (
                    "# Path Safety\n\n"
                    "- Wrong case: [guide](./docs/guide.md)\n"
                    "- Escape root: [secret](../../etc/passwd)\n"
                    "- Missing: [missing](./docs/missing.md)\n"
                ),
            }
        )
        res = lint_readme.run_lint(root)
        self.assertFalse(res["ok"])
        broken = [f for f in res["findings"] if f["rule"] == "broken-local-link"]
        self.assertEqual(len(broken), 3, broken)
        msgs = " ".join(f["message"] for f in broken)
        self.assertIn("Case mismatch", msgs)
        self.assertIn("escapes repository root", msgs)
        self.assertIn("does not exist", msgs)

    def test_cjk_duplicate_and_custom_anchors(self) -> None:
        root = self._make_repo(
            {
                "README.md": (
                    "# 锚点测试\n\n"
                    "## 快速开始\n\n"
                    "## 快速开始\n\n"
                    '<a id="custom-spot"></a>\n\n'
                    "- [一](#快速开始)\n"
                    "- [二](#快速开始-1)\n"
                    "- [三](#custom-spot)\n"
                    "- [坏](#不存在的标题)\n"
                )
            }
        )
        res = lint_readme.run_lint(root)
        self.assertTrue(res["ok"])  # broken-anchor is warning by default
        broken_anchors = [f for f in res["findings"] if f["rule"] == "broken-anchor"]
        self.assertEqual(len(broken_anchors), 1, broken_anchors)
        self.assertIn("不存在的标题", broken_anchors[0]["message"])

    def test_secret_and_local_path_leaks_are_redacted_even_in_code_blocks(self) -> None:
        fake_pat = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
        root = self._make_repo(
            {
                "README.md": (
                    "# Leak Test\n\n"
                    "```bash\n"
                    f"export GITHUB_TOKEN={fake_pat}\n"
                    "cd E:\\hohum\\secret-project\n"
                    "curl http://192.168.1.42:8080/health\n"
                    "```\n\n"
                    "Safe placeholder: `/Users/you/project`\n"
                )
            }
        )
        res = lint_readme.run_lint(root)
        self.assertFalse(res["ok"])
        rules = {f["rule"] for f in res["findings"]}
        self.assertIn("secret-leak", rules)
        self.assertIn("local-path-leak", rules)
        self.assertIn("private-network-leak", rules)
        # Ensure raw token never appears in report
        serialized = json.dumps(res)
        self.assertNotIn(fake_pat, serialized)

    def test_command_check_respects_monorepo_and_cd_context(self) -> None:
        # 1. Single repo without cd: undeclared `npm run ghost` triggers warning
        root_single = self._make_repo(
            {
                "package.json": json.dumps({"scripts": {"dev": "vite"}}),
                "README.md": (
                    "# Single\n\n"
                    "```bash\n"
                    "npm run dev\n"
                    "npm run ghost\n"
                    "yarn add vite\n"
                    "```\n"
                ),
            }
        )
        res_single = lint_readme.run_lint(root_single)
        cmd_warns = [f for f in res_single["findings"] if f["rule"] == "command-not-declared"]
        self.assertEqual(len(cmd_warns), 1, cmd_warns)
        self.assertIn("npm run ghost", cmd_warns[0]["message"])

        # 2. Code block with `cd` downgrades to UNVERIFIED, no false warning
        root_cd = self._make_repo(
            {
                "package.json": json.dumps({"scripts": {"dev": "vite"}}),
                "README.md": (
                    "# Subdir\n\n"
                    "```bash\n"
                    "cd packages/web && npm run start\n"
                    "```\n"
                ),
            }
        )
        res_cd = lint_readme.run_lint(root_cd)
        self.assertEqual([f for f in res_cd["findings"] if f["rule"] == "command-not-declared"], [])
        self.assertEqual(res_cd["counts"]["unverified"], 1)

    def test_complex_srcset_and_nested_parens_downgrade_to_unverified(self) -> None:
        root = self._make_repo(
            {
                "assets/a.png": b"\x89PNG\r\n\x1a\n",
                "README.md": (
                    "# Subset Test\n\n"
                    "<picture>\n"
                    '  <source srcset="./assets/a.png 1x, ./assets/a.png 2x">\n'
                    '  <img alt="ok" src="./assets/a.png">\n'
                    "</picture>\n\n"
                    "[deep](foo(bar(baz)))\n"
                ),
            }
        )
        res = lint_readme.run_lint(root)
        self.assertTrue(res["ok"], res["findings"])
        self.assertEqual(res["counts"]["error"], 0)
        self.assertGreaterEqual(res["counts"]["unverified"], 2)

    def test_disable_directives_and_unused_disable_detection(self) -> None:
        root = self._make_repo(
            {
                "README.md": (
                    "# Disable Test\n\n"
                    "<!-- readme-lint-disable-next-line heading-emoji -->\n"
                    "## 🚀 Allowed Once\n\n"
                    "<!-- readme-lint-disable-next-line heading-emoji -->\n"
                    "## Plain Heading With Unused Disable\n\n"
                    "<!-- readme-lint-disable-next-line -->\n"
                    "## Missing Rule Name\n"
                )
            }
        )
        res = lint_readme.run_lint(root)
        rules = [f["rule"] for f in res["findings"]]
        self.assertNotIn("heading-emoji", rules)
        self.assertIn("unused-disable-directive", rules)
        self.assertIn("invalid-disable-directive", rules)

    def test_bilingual_localized_svg_assets_do_not_false_positive(self) -> None:
        svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 40"></svg>'
        root = self._make_repo(
            {
                "docs/assets/arch-en.svg": svg,
                "docs/assets/arch-zh-CN.svg": svg,
                "README.md": "# Demo\n\n**English** | [简体中文](./README.zh-CN.md)\n\n![Architecture](./docs/assets/arch-en.svg)\n",
                "README.zh-CN.md": "# Demo\n\n[English](./README.md) | **简体中文**\n\n![架构图](./docs/assets/arch-zh-CN.svg)\n",
            }
        )
        res = lint_readme.run_lint(root, bilingual=True, fail_on_warning=True)
        self.assertTrue(res["ok"], res["findings"])
        self.assertEqual(res["counts"]["warning"], 0)

    def test_bilingual_key_fact_sync_and_switcher(self) -> None:
        root = self._make_repo(
            {
                "package.json": json.dumps({"scripts": {"dev": "vite", "build": "vite build"}}),
                "LICENSE": "MIT License\n",
                "README.md": (
                    "# Demo\n\n"
                    "**English** | [简体中文](./README.zh-CN.md)\n\n"
                    "## Quick Start\n\n"
                    "```bash\n"
                    "npm run dev\n"
                    "npm run build\n"
                    "```\n\n"
                    "[MIT](./LICENSE)\n"
                ),
                "README.zh-CN.md": (
                    "# Demo\n\n"
                    "[English](./README.md) | **简体中文**\n\n"
                    "## 快速开始\n\n"
                    "```bash\n"
                    "npm run dev\n"
                    "```\n\n"
                    "[MIT](./LICENSE)\n"
                ),
            }
        )
        res = lint_readme.run_lint(root, bilingual=True)
        self.assertTrue(res["ok"], res["findings"])
        drifts = [f for f in res["findings"] if f["rule"] == "bilingual-fact-drift"]
        self.assertEqual(len(drifts), 1, drifts)
        self.assertIn("npm run build", drifts[0]["message"])

    def test_baseline_suppresses_legacy_errors_and_catches_new_ones(self) -> None:
        root = self._make_repo(
            {
                "README.md": "# Legacy\n\n[old](./old-missing.md)\n",
            }
        )
        first = lint_readme.run_lint(root)
        self.assertFalse(first["ok"])
        baseline = set(first["all_fingerprints"])

        # With baseline, legacy error is suppressed -> pass
        suppressed = lint_readme.run_lint(root, baseline_fps=baseline)
        self.assertTrue(suppressed["ok"])
        self.assertEqual(suppressed["suppressed_by_baseline"], 1)

        # Add a NEW broken link -> must fail even with baseline
        (root / "README.md").write_text(
            "# Legacy\n\n[old](./old-missing.md)\n[new](./new-missing.md)\n",
            encoding="utf-8",
        )
        with_new = lint_readme.run_lint(root, baseline_fps=baseline)
        self.assertFalse(with_new["ok"])
        self.assertEqual(with_new["blocking_count"], 1)
        self.assertIn("new-missing.md", with_new["findings"][0]["message"])

    def test_cli_exit_codes_distinguish_lint_fail_vs_tool_error(self) -> None:
        script = str(SCRIPTS_DIR / "lint_readme.py")
        # Non-existent repo -> tool error exit code 3
        p_err = subprocess.run(
            [sys.executable, script, str(Path(tempfile.gettempdir()) / "nonexistent-readme-repo-xyz")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p_err.returncode, 3)

        # Valid repo with broken link -> lint fail exit code 1
        root = self._make_repo({"README.md": "# Hi\n\n[x](./missing.md)\n"})
        p_fail = subprocess.run([sys.executable, script, str(root)], capture_output=True, text=True)
        self.assertEqual(p_fail.returncode, 1)

    def test_mermaid_long_label_advisory(self) -> None:
        root = self._make_repo(
            {
                "README.md": (
                    "# Mermaid Clip Check\n\n"
                    "```mermaid\n"
                    "flowchart TD\n"
                    '    A["Human<br/>Sign-off &amp; Gates"] --> B["Checker (Cross-Model Review)"]\n'
                    "```\n"
                )
            }
        )
        res = lint_readme.run_lint(root)
        self.assertTrue(res["ok"])
        long_labels = [f for f in res["findings"] if f["rule"] == "mermaid-long-label"]
        self.assertEqual(len(long_labels), 1, long_labels)
        self.assertIn("Cross-Model Review", long_labels[0]["message"])

    def test_svg_static_health_checks_and_preview(self) -> None:
        clean_svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 120"><rect width="400" height="120" fill="#F4F5F2"/></svg>'
        unsafe_svg = '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script><style>@import url("https://fonts.googleapis.com/css2?family=Inter");</style></svg>'
        broken_svg = "<svg><unclosed></svg>"

        root = self._make_repo(
            {
                "assets/clean.svg": clean_svg,
                "assets/unsafe.svg": unsafe_svg,
                "assets/broken.svg": broken_svg,
                "README.md": (
                    "# SVG Lint Test\n\n"
                    "![clean](./assets/clean.svg)\n"
                    "![unsafe](./assets/unsafe.svg)\n"
                    "![broken](./assets/broken.svg)\n"
                ),
            }
        )
        res = lint_readme.run_lint(root)
        self.assertFalse(res["ok"])
        by_rule = {f["rule"]: f for f in res["findings"]}
        self.assertIn("svg-invalid-xml", by_rule)
        self.assertIn("svg-unsafe-content", by_rule)
        self.assertIn("svg-missing-viewbox", by_rule)
        self.assertIn("svg-external-font", by_rule)
        # clean.svg must not produce any findings
        self.assertFalse(any("clean.svg" in f["message"] for f in res["findings"]))

        # Verify preview_svg builds dual-theme HTML cleanly
        out_html = root / "preview" / "index.html"
        rc = preview_svg.main([str(root / "assets" / "clean.svg"), "--out", str(out_html)])
        self.assertEqual(rc, 0)
        html_text = out_html.read_text(encoding="utf-8")
        self.assertIn("#ffffff", html_text)
        self.assertIn("#0d1117", html_text)
        self.assertIn("clean.svg", html_text)

    def test_inventory_is_readonly_and_classifies_archetype(self) -> None:
        root = self._make_repo(
            {
                "SKILL.md": "---\nname: sample\ndescription: sample\n---\n",
                "LICENSE": "MIT License\n",
                "pyproject.toml": '[project]\nname = "demo"\nrequires-python = ">=3.11"\n[project.scripts]\ndemo = "demo:main"\n',
                "assets/shot.png": b"\x89PNG\r\n\x1a\n" + b"1" * 2048,
                "scripts/run.py": "print('hi')\n",
            }
        )
        inv = inventory_repo.inventory_repository(root)
        self.assertEqual(inv["archetype"]["suggested"], "agent-skill-spec")
        self.assertEqual(inv["license"]["value"], "MIT")
        self.assertEqual(inv["visual_assets_total"], 1)
        self.assertTrue(any(c["command"] == "demo" and c["status"] == "declared" for c in inv["declared_commands"]))
        self.assertTrue(any(s["path"] == "scripts/run.py" for s in inv["repo_scripts"]))


if __name__ == "__main__":
    unittest.main()
