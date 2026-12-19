---
name: hohum-readme
description: >-
  Engineer clear, scannable, low-rot GitHub repository READMEs (new, refactored,
  or incremental sync) using fact-first repository inventory, archetype-based
  information architecture, Diataxis routing boundaries, anti-slop prose rules,
  bilingual key-fact sync, and deterministic Python 3.11+ static linting.
  适用于新建、重构优化、体检或增量同步 GitHub 仓库的 README.md 与 README.zh-CN.md。
---

# GitHub README Engineering Workflow (`hohum-readme`)

Turn a repository README into a **clear front door and Diátaxis routing hub** rather than an unmaintained wall of internal notes.

**Three-Layer Separation of Duties (Hard Rule):**
- **Scripts verify facts** (`inventory_repo.py` & `lint_readme.py`, Python 3.11+ stdlib only, strictly read-only — never execute target repo code).
- **Agent owns semantics** (archetype selection, information hierarchy, visual proof choice, anti-slop prose, bilingual localization).
- **Human verifies presentation** (final visual readability on GitHub light/dark mode, screenshot privacy, brand voice).

Read references on demand (progressive disclosure):
- Archetypes, GFM visual patterns, dark/light media, anti-slop, bilingual & npm/PyPI publishing rules: [references/writing-and-gfm-guide.md](./references/writing-and-gfm-guide.md)
- 3s/30s/3m review rubric, rule tiers, inline disables, Mode C baseline & pinned CI setup: [references/review-and-ci-guide.md](./references/review-and-ci-guide.md)
- Shared skeleton & archetype modules: [templates/readme-blueprint.md](./templates/readme-blueprint.md)

---

## 1. Select Work Mode

| Mode | When to Use | Path |
| :--- | :--- | :--- |
| **Mode A (0 -> 1 New)** | Repository has no `README.md` | Inventory -> Archetype -> Confirm unknowns -> Draft -> Lint -> Present |
| **Mode B (Refactor / Upgrade)** | Existing README is rough, bloated, or stale | Inventory + Lint current README -> Diagnose -> Restructure & offload deep docs -> Lint -> Present |
| **Mode C (Incremental Sync)** | Code/CLI/config changed; keep README fresh | Diff changed contracts -> Update affected sections & bilingual facts -> Lint (optionally with `--baseline`) |

---

## 2. Five-Stage Execution SOP

### Stage 0: Fact-First Inventory (Never Invent Commands or Features)
Run the read-only inventory script against the target repository first:

```bash
python ./scripts/inventory_repo.py <target_repo> --format markdown
```

In Mode B, also lint the existing README to capture factual defects before editing:

```bash
python ./scripts/lint_readme.py <target_repo>
```

**Ground-truth rules:**
- Treat inventory outputs as `declared` (from manifests) vs `verified` (files on disk) vs `unknown`; never claim a command was executed unless you actually ran and observed it.
- Prefer **reusing real existing visuals** surfaced in the inventory (e.g., `references/examples/`, `assets/`, `public/`) before creating new diagrams or screenshots.
- Ask the user **only for blocking unknowns** (e.g., public vs private positioning, bilingual requirement, target live URL, or screenshot privacy boundaries). Batch independent questions (<= 3).

### Stage 1: Archetype & Audience Funnel
Match the repository to one primary archetype (details in [writing-and-gfm-guide.md](./references/writing-and-gfm-guide.md)):
1. **`product-app`**: Lead with real UI screenshot/before-after visual -> 1-minute try/run -> user outcomes -> collapse dev/deploy/limits into `<details>` or `docs/`.
2. **`cli-lib`**: Lead with 1-line install + minimal copy-pasteable input/output proof -> key capabilities -> command/API table -> docs router.
3. **`agent-skill-spec`**: Lead with 1 concise Mermaid workflow diagram (<= 8 nodes, no hardcoded theme) -> install path across agents -> 1 concrete prompt example -> stage outputs & references.
4. **`brand-hub`**: Lead with purpose & scope -> scannable asset/spec index table -> reuse contract -> license/visibility boundary.

### Stage 2: Draft with Diátaxis Boundaries & Visual Clarity
- **Front door, not full manual**: Keep the main trunk crisp and scannable (typically `80–160` lines). Move deep architecture, full directory trees (> 15 lines), full env-var matrices, and threat limits into `<details><summary>` or dedicated `docs/ARCHITECTURE.md` / `AGENTS.md` / `CONTRIBUTING.md`.
- **Visual proof matched to project type**: Do not force decorative hero banners or arbitrary line caps. Choose the right visual format: real screenshots for apps, short two-line **Mermaid** for simple 3–5 step flows, or **1–2 restrained explanatory pure SVGs** (never decorative section banners) for multi-branch topologies, layered boundaries, or before/after explanations. Verify dark/light mode legibility (single dual-safe framed SVG card or `<picture>`) and keep static images `<= 500 KiB` (animated `<= 3 MiB`).
- **Dual-theme SVG preview before commit**: After creating or editing explanatory SVGs, generate a local Light (`#ffffff`) / Dark (`#0d1117`) / Mobile (`375px`) preview with `python ./scripts/preview_svg.py <svg_or_dir> --out <preview.html>` and visually inspect it before delivery.
- **Publishing target awareness**: If the repo publishes to **npm** or **PyPI**, use stable absolute image/doc URLs (tag/commit pinned) instead of relative links that break outside GitHub.
- **Security & privacy hygiene**: Use obviously fictional credentials (`replace-with-...`), never leak machine-local paths (`C:\Users\...`, `E:\...`, `/Users/...`), private LAN IPs, or sensitive data in screenshots.

### Stage 3: Anti-Slop Polish & Bilingual Key-Fact Sync
- **Zero decorative heading emojis** by default; strip AI marketing clichés (both EN and ZH) and volatile hardcoded test counts (e.g. `482 unit tests`).
- **Bilingual repos (`README.md` + `README.zh-CN.md`)**: Declare one primary source-of-truth file, add mutual top language switchers, and synchronize **objective facts** (install/run commands, version requirements, flags, local links, license) while allowing natural localized phrasing.
- **Optional `ho-hum` brand overlay**: Apply `ho-hum` voice/assets *only* when the target repo belongs to the `ho-hum` brand; keep all other repositories neutral and domain-appropriate.

### Stage 4: Deterministic Gate & Visual Self-Check
Run the linter on the finished README (add `--bilingual` when paired files are required):

```bash
python ./scripts/lint_readme.py <target_repo>
```

- **Exit `0`**: Pass (zero blocking errors). Inspect any `warning`, `unverified`, or `advisory` items with engineering judgment.
- **Exit `1`**: Blocking defect (broken local link, case mismatch on Windows/Linux, root path escape, local path/secret leak, missing `<picture>` fallback, unclosed fence, missing bilingual switcher). Fix the root cause; use inline `<!-- readme-lint-disable-next-line <rule-id> -->` only for justified exceptions.
- **Exit `3`**: Tool runtime error (Python < 3.11, missing file, bad CLI args).
- Finish with the 3-second / 30-second / 3-minute readability check in [review-and-ci-guide.md](./references/review-and-ci-guide.md) before presenting the diff to the user.
