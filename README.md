# hohum-readme

**English** | [简体中文](./README.zh-CN.md)

An AI agent skill and zero-dependency Python 3.11+ toolkit for engineering clear, scannable, low-rot GitHub repository READMEs.

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB.svg)](./scripts/lint_readme.py)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](./LICENSE)

```mermaid
flowchart LR
    A["Stage 0<br/>Inventory"] --> B["Stage 1<br/>Archetype"]
    B --> C["Stage 2-3<br/>Draft &amp; Sync"]
    C --> D["Stage 4<br/>Lint Gate"]
    D --> E["Human<br/>Visual Check"]
```

Scripts verify facts; the agent owns semantics and structure; the human verifies final visual presentation.

## Quick Start

Run the read-only inventory and deterministic linter on any local repository (no third-party dependencies required):

```bash
# 1. Inspect objective repository facts (declared scripts, docs, visual assets)
python scripts/inventory_repo.py /path/to/your-repo

# 2. Lint README integrity, anchors, leaks, and bilingual key-fact parity
python scripts/lint_readme.py /path/to/your-repo
```

Run this repository's self-contained unit test suite:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

## Install as an Agent Skill

Copy (or symlink/junction) this repository directory into your agent's skill folder:

- **Antigravity**: `~/.gemini/config/skills/hohum-readme/`
- **Claude Code**: `~/.claude/skills/hohum-readme/`
- **Project-scoped**: `<repo>/.agents/skills/hohum-readme/`

### Example Prompt

> Read `hohum-readme/SKILL.md`. Run Stage 0 inventory and lint on this repository, diagnose the main readability and drift issues in our current `README.md`, and propose a restructured draft that moves internal architecture details out of the main flow.

## Key Capabilities

- **Fact-First Read-Only Inventory**: Extracts `package.json`, `pyproject.toml`, `Cargo.toml`, `Makefile`, `scripts/`, docs, and existing images without executing target repository code.
- **Four Repository Archetypes**: Routes `product-app`, `cli-lib`, `agent-skill-spec`, and `brand-hub` repos to different first-screen visual proofs and Diátaxis boundaries.
- **Three-Tier Lint + `UNVERIFIED`**: Blocks only factual/integrity errors (broken links, case mismatch, path escape, redacted leaks, missing `<picture>` fallback); stylistic advice never blocks, and out-of-subset syntax is marked `UNVERIFIED`.
- **Legacy Baseline & Bilingual Fact Sync**: Supports `--baseline` for incremental adoption on existing repos and compares key commands/links across `README.md` and `README.zh-CN.md`.

<details>
<summary><strong>Repository layout &amp; lint exit codes</strong></summary>

```text
hohum-readme/
├── SKILL.md                           # Primary progressive-disclosure workflow
├── README.md                          # English entry
├── README.zh-CN.md                    # Simplified Chinese companion
├── references/
│   ├── writing-and-gfm-guide.md       # Archetypes, GFM dark/light media, anti-slop, npm/PyPI
│   └── review-and-ci-guide.md         # 3s/30s/3m rubric, rule tiers, baseline & pinned CI
├── templates/
│   ├── readme-blueprint.md            # Shared skeleton + four archetype modules
│   └── github-readme-lint.yml         # Pinned CI workflow + weekly external link check
├── scripts/
│   ├── _common.py                     # GFM fence state machine, path-escape & case verifier
│   ├── inventory_repo.py              # Stage 0 read-only fact inventory
│   ├── lint_readme.py                 # Stage 4 deterministic linter (incl. local SVG checks)
│   └── preview_svg.py                 # Offline GitHub Light/Dark + 375px SVG preview builder
└── tests/
    └── test_readme_tools.py           # Positive/negative fixture unit tests
```

| Exit Code | Meaning |
| :--- | :--- |
| `0` | Passed (zero blocking findings) |
| `1` | Lint gate failed (`error`, or `warning` promoted via `--fail-on` / `--fail-on-warning`) |
| `3` | Tool runtime error (Python `< 3.11`, invalid args, missing file, bad baseline JSON) |

</details>

## Documentation & Templates

- [Skill Workflow (`SKILL.md`)](./SKILL.md) — Five-stage SOP for AI agents
- [Writing, Archetypes & GFM Guide](./references/writing-and-gfm-guide.md) — Visual proofs, dark/light `<picture>`, anti-slop, bilingual & npm/PyPI rules
- [Review Rubric, Baseline & CI Guide](./references/review-and-ci-guide.md) — Severity tiers, inline disables, Mode C baseline & pinned CI setup
- [Shared README Blueprint](./templates/readme-blueprint.md) — Core skeleton and archetype modules
- [GitHub Actions CI Template](./templates/github-readme-lint.yml) — Deterministic local gate + scheduled external link check

## License

[MIT](./LICENSE)

---

<p align="center">
  <a href="https://hohum.cc/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./docs/assets/cat-ho-hum-night.svg" />
      <source media="(prefers-color-scheme: light)" srcset="./docs/assets/cat-ho-hum-day.svg" />
      <img alt="ho-hum — You sleep, the cat handles the rest" src="./docs/assets/cat-ho-hum-day.svg" width="136" />
    </picture>
  </a>
</p>
