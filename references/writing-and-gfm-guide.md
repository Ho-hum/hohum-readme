# Writing, Archetypes, GFM Visuals & Publishing Guide

Reference playbook for Stage 1–3 of `hohum-readme`. Keep `README.md` as a **Diátaxis front door**: orient the reader in seconds, prove value immediately, and route deeper needs to dedicated files (`docs/`, `AGENTS.md`, `CONTRIBUTING.md`).

---

## 1. Repository Archetypes & Proof Strategy

Pick the primary archetype that matches what a first-time visitor wants to verify first:

| Archetype | Typical Repos | Best First Visual Proof | Core Section Order | What to Collapse or Offload |
| :--- | :--- | :--- | :--- | :--- |
| **`product-app`** | Web apps, desktop tools, sites (`hohum-mask`, `hohum-blog`, Zed) | Real UI screenshot (desktop/mobile or before/after) or short `< 3 MiB` demo clip | Header + 1-liner -> Screenshot/Demo -> Key Outcomes (3–5) -> Try / Local Setup -> Architecture & Docs Router -> License | Full directory tree (> 15 lines), env-var matrix, security/limit tables, full script table -> `<details>` or `docs/ARCHITECTURE.md` |
| **`cli-lib`** | CLIs, SDKs, libraries (Ruff, uv, Vite, Playwright) | 1-line install + 5–12 line copy-pasteable input/output snippet | Header + 1-liner -> Install & Immediate Proof -> Why / Scope & Constraints -> Command / API Quick Reference -> Docs & Contributing -> License | Exhaustive CLI flags, migration notes, benchmarks -> `docs/` |
| **`agent-skill-spec`** | AI Skills, agent workflows, specs (`hohum-agents`, `hohum-design`, `hohum-readme`) | 1 concise Mermaid flow diagram (`<= 8` nodes) or real end-to-end sample output | Header + 1-liner -> Workflow Diagram -> Install (Antigravity / Claude Code / Cursor / Codex) -> Real Prompt Example -> Stage Outputs & Reference Map -> License | Long rubrics, raw templates, unit test internals -> `references/` |
| **`brand-hub`** | Design systems, asset repos, curated glossaries (`hohum-brand`, `hohum-glossary`) | Visual reference sheet or compact asset map | Header + Scope -> Quick Navigation Table -> Reuse Contract / Invariants -> Asset Index -> Visibility & License | Historical explorations, build scripts -> `<details>` or `docs/` |

---

## 2. GFM Visual & Dark/Light Mode Patterns

### 2.1 Dark/Light Theme Adaptive Images (`<picture>`)
GitHub readers frequently use dark mode. Transparent images with dark strokes or bright white screenshots look broken on dark backgrounds. Use standard HTML `<picture>` with a required fallback `<img>`:

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/preview-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="./assets/preview-light.png">
  <img alt="Application workspace preview" src="./assets/preview-light.png" width="840">
</picture>
```

- Always provide a descriptive `alt` attribute for content images, or explicit `alt=""` for purely decorative dividers/icons (per W3C decorative image guidance).
- Avoid comma-separated responsive `srcset` descriptors in GitHub READMEs unless truly required (GitHub proxies images anyway, and complex `srcset` reduces portability).
- Keep static images `<= 500 KiB` (PNG/WebP) and animated clips `<= 3 MiB`; prefer GitHub-hosted video drag-and-drop for longer demos instead of committing large GIFs to Git history.

### 2.2 Native Mermaid Diagrams
- Keep diagrams readable at a glance (`<= 8` nodes, short labels).
- **Prevent GitHub `<foreignObject>` text clipping (verified pitfall)**: GitHub renders Mermaid labels inside fixed-width SVG `<foreignObject>` boxes where system/CJK fonts often render wider than Mermaid's metrics, clipping the right 20–30% of long single-line labels.
  - Break multi-part labels across 2 short lines with `<br/>` (e.g., `A["Stage 0<br/>Inventory"]` / `A["阶段 0<br/>事实盘点"]`).
  - Keep each line `<= 16` ASCII chars or `<= 6–7` CJK chars (avoid cramming parenthetical descriptions onto one line).
  - Escape `&` as `&amp;` inside HTML-enabled labels.
- **Never hardcode `%%{init: {'theme': ...}}%%`** — leaving theme unspecified lets GitHub automatically render readable colors in both light and dark modes.
- Quote node labels containing parentheses, colons, or brackets: `A["Verify Facts<br/>Read-Only"]`.
- Pair complex diagrams with a 1–2 line plain-text summary underneath for accessibility.

### 2.3 Explanatory Pure SVG Diagrams (When Mermaid Falls Short)
Use pure SVG diagrams sparingly (**1–2 per README max**) *only* to explain mechanisms that Mermaid renders poorly—such as star-topology loops, strict architectural layers, or before/after comparisons. **Never** generate decorative marketing hero banners or per-section title graphics that add maintenance drag without explaining anything.

**Choose the right diagram format:**

| Visual Need | Best Format | Why |
| :--- | :--- | :--- |
| Real product interface | Real screenshot (`PNG`/`WebP`) | Ground-truth UI beats synthetic mockups |
| Simple 3–5 step linear flow | Native **Mermaid** (2-line short labels) | Zero asset files, easiest to maintain |
| Multi-branch topology, feedback loop, layer boundary, comparison | **Explanatory Pure SVG** | Pixel-exact layout, zero GitHub `<foreignObject>` clipping, crisp at any zoom |

**Anti-rot rules for explanatory SVGs:**
1. **Solve the `2 themes x 2 languages = 4 files` trap**:
   - Prefer a **single dual-safe framed card SVG** (a calm light or dark card surface with a subtle `1px` border that sits cleanly on both GitHub Light `#ffffff` and GitHub Dark `#0d1117`), cutting asset count in half.
   - For bilingual repos, generate `en` and `zh-CN` SVGs from a **single tiny data-driven Python script** (or rely mainly on shared code/role identifiers) so layout changes never require hand-editing coordinates twice.
2. **GitHub `<img>` SVG sandbox safety** (enforced by `lint_readme.py`):
   - Always include an explicit `viewBox` on `<svg>` for crisp responsive scaling.
   - Never include `<script>`, inline event handlers (`onload`), external `<image href="https://...">`, `@font-face` / Google Fonts CDN, or `> 64 KiB` Base64 rasters (GitHub strips or blocks them).
   - Use native system font stacks (`-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif` and `ui-monospace, SFMono-Regular, Consolas, monospace`).
3. **Always audit visually on Light + Dark + Mobile**: Run `python scripts/preview_svg.py <svg_dir> --out <preview.html>` and inspect in a browser before committing.

### 2.4 GitHub Alerts (Callouts)
Use GitHub Alerts sparingly (`<= 3` per README) for high-signal caveats:

```markdown
> [!NOTE]
> Useful context that helps readers scanning quickly.

> [!IMPORTANT]
> Prerequisite or boundary required for success.

> [!WARNING]
> Security or compatibility risk requiring attention.
```

### 2.5 Progressive Disclosure (`<details>`)
Fold secondary reference blocks (> 15-line directory trees, advanced env vars, troubleshooting, full command matrices) so the main scroll stays crisp:

```markdown
<details>
<summary><strong>Repository layout &amp; full command reference</strong></summary>

...markdown content (leave a blank line after </summary>)...

</details>
```

### 2.6 Badge Discipline
- Cap badges at **<= 4 high-signal indicators** (e.g., CI status, latest release/package version, license, live docs/demo).
- Never paste 10+ vanity badges (social follower counts, static "Made with Love" badges, or broken coverage shields) that push real information below the fold.

---

## 3. Anti-Slop Prose & Scannability Rules

1. **Zero decorative heading emojis**: Write `## Quick Start`, not `## 🚀 Quick Start`. Clean typography scans faster and signals engineering rigor.
2. **Concrete beats promotional**:
   - Avoid EN clichés: *blazing fast, game-changer, revolutionize, seamless integration, unlock the power of, supercharge your, delve into, in today's fast-paced...*
   - Avoid ZH clichés: *赋能、重塑、颠覆性、一站式全链路、降维打击、解锁潜能、极致体验*
   - Replace fluff with measurable scope and honest constraints (e.g., *"Runs fully in-browser with zero upload; does not OCR scanned image-only PDFs"*).
3. **Break walls of text**:
   - Keep feature bullets to **1–2 concise lines** (`**Short label**: concrete user outcome or scope`).
   - Keep prose paragraphs `<= 4–5` lines.
   - Use compact 2–3 column tables when comparing stages, options, or commands.
4. **Avoid volatile hardcoded counts**:
   - Do not write *"Includes 482 unit tests and 10 E2E tests"* — it rots on the next PR. Describe coverage scope instead (*"Core parser/mask/exporter unit tests + Playwright static-build E2E suite"*).
5. **Security & privacy hygiene**:
   - Never commit real API keys, tokens, internal LAN IPs (`192.168.x.x`, `10.x.x.x`), personal machine paths (`C:\Users\alice\...`, `/Users/alice/...`), or unredacted personal data in screenshots.
   - Always use obvious fictional placeholders (`replace-with-local-random-secret`, `/Users/you/project`).

---

## 4. Bilingual Sync & Multi-Registry Publishing

### 4.1 Bilingual Conventions (`README.md` + `README.zh-CN.md`)
- Use standard BCP-47 locale suffixes (`README.zh-CN.md`).
- Designate **one primary source-of-truth file** (usually `README.md` for global open-source repos, or explicitly noted if Chinese-first).
- Place mutual language switchers directly under the H1 header:
  - In `README.md`: `**English** | [简体中文](./README.zh-CN.md)`
  - In `README.zh-CN.md`: `[English](./README.md) | **简体中文**`
- **Sync key facts, not mechanical word counts**: Ensure install commands, CLI flags, runtime version requirements, local file/asset links, and license statements stay identical. Natural localized phrasing and minor section adjustments are welcome.

### 4.2 Publishing Beyond GitHub (npm / PyPI / Crates)
Relative paths (`./assets/demo.png`, `./docs/guide.md`) work on GitHub but **break on npmjs.com and PyPI** because package registries do not host your full repository tree.
- For packages published to **npm** or **PyPI**:
  - Use stable absolute URLs pinned to a release tag or commit SHA (e.g., `https://raw.githubusercontent.com/<owner>/<repo>/v1.2.0/assets/demo.png`) for images, and full GitHub URLs for docs outside the published tarball.
  - Remember that PyPI strips certain raw HTML constructs (such as complex `<picture>` tags or raw `<details>` styling) depending on renderer version; test rendered package descriptions before publishing (e.g., `twine check dist/*`).
  - Keep `package.json` `files` / `.npmignore` aligned so referenced assets are either absolute URLs or packaged cleanly.

---

## 5. Optional `ho-hum` Brand Overlay

Apply this section **only** when the target repository belongs to the personal brand **ho-hum** (e.g., `E:\hohum\hohum-*` or `github.com/Ho-hum/*`). Skip completely for unrelated third-party repositories.

- Read `E:\hohum\hohum-brand\AGENTS.md` before adding brand icons, mascots, or copy.
- Keep README tone calm, direct, and plainspoken ("人话"), zero marketing hype, zero internal version/palette leakage.
- Reuse official brand assets (e.g., `ho-hum-icon-64.png`, dark/light compliant assets) instead of ad-hoc icons.
- Follow Git identity and SSH remote conventions (`git@github-dev:Ho-hum/<repo>.git`) when documenting clone URLs for private repos, or standard `https://github.com/Ho-hum/<repo>.git` for public open-source repos.
