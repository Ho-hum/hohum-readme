# Review Rubric, Lint Tiers, Baseline Governance & CI Guide

Reference guide for Stage 4–5 of `hohum-readme`: objective verification, human readability acceptance, incremental legacy adoption, and pinned CI integration.

---

## 1. Three-Tier Lint Policy + `UNVERIFIED`

`scripts/lint_readme.py` deliberately separates **factual integrity** from **stylistic advice** so maintainers never suffer disable-comment fatigue.

| Tier | Blocks CI by Default? | Included Rules |
| :--- | :---: | :--- |
| **`error`** | **Yes** (exit `1`) | `broken-local-link` (missing file, Windows/Linux case mismatch, `../` or symlink root escape), `local-path-leak`, `secret-leak` (redacted output), `picture-missing-fallback`, `unclosed-fence`, `bilingual-missing-pair`, `bilingual-missing-switcher`, `svg-invalid-xml`, `svg-unsafe-content` |
| **`warning`** | No (opt-in via `--fail-on <rule>` or `--fail-on-warning`) | `h1-count`, `heading-skip`, `fence-missing-lang`, `command-not-declared` (single-root explicit `run` / script path only), `img-missing-alt` (`alt=""` is valid), `image-size-large`, `broken-anchor` (supports CJK, duplicate `-1`, HTML `id`), `private-network-leak`, `invalid-disable-directive`, `unused-disable-directive`, `bilingual-fact-drift`, `svg-missing-viewbox`, `svg-embedded-raster-large`, `svg-external-font` |
| **`advisory`** | **Never** (even with `--fail-on-warning`) | `heading-emoji`, `badge-fatigue`, `ai-slop-phrase`, `hardcoded-count`, `wall-of-text`, `mermaid-hardcoded-theme`, `mermaid-long-label`, `long-readme`, `bilingual-structure-diff` |
| **`unverified`** | **Never** | Constructs outside the stdlib GFM subset (deeply nested parens, comma `srcset`, unknown URI schemes) or ambiguous command contexts (`cd` inside block / monorepo). Reported transparently instead of false-positive errors. |

**Exit codes:**
- `0` — Gate passed
- `1` — Gate failed (blocking `error`, or promoted `warning`)
- `3` — Tool runtime error (Python `< 3.11`, invalid CLI option, missing target path, malformed baseline JSON)

### Supported GFM Subset & Inline Exemptions
- Code fences track fence character (`` ` `` or `~`) and length (`>=` opening length closes the fence).
- Security leak scans (`local-path-leak`, `secret-leak`, `private-network-leak`) intentionally scan **both prose and code fences**, and always redact matched credentials in reports.
- Inline exemptions **must name explicit rule IDs**; unused or unknown directives trigger warnings so stale suppressions are cleaned up:
  ```markdown
  <!-- readme-lint-disable-next-line heading-emoji -->
  <!-- readme-lint-disable-file long-readme -->
  ```

---

## 2. Mode C: Legacy Repository Baseline Governance

When adopting `hohum-readme` on an existing repository with historical README debt, avoid blocking unrelated PRs:

1. Freeze existing findings into a committed baseline file:
   ```bash
   python scripts/lint_readme.py . --write-baseline .readme-lint-baseline.json
   ```
2. Run subsequent checks against the baseline so **only newly introduced defects** fail:
   ```bash
   python scripts/lint_readme.py . --baseline .readme-lint-baseline.json
   ```
3. As you pay down historical issues, regenerate the baseline so fingerprints shrink monotonically toward zero.

Fingerprints hash `file | rule | target_key` rather than volatile line numbers, so inserting paragraphs above an existing item does not churn the baseline.

---

## 3. Pinned CI Integration (No Floating `main` Scripts)

Never fetch unpinned scripts from `main` in CI. Choose one of two deterministic approaches when using [templates/github-readme-lint.yml](../templates/github-readme-lint.yml):

1. **Vendor in target repo (simplest, zero network dependency)**: Copy `scripts/_common.py` and `scripts/lint_readme.py` into `<target_repo>/scripts/readme-lint/` (record the source commit SHA in a header comment) and run directly in CI.
2. **Pin by release tag or full commit SHA**: Check out `hohum-readme` at an immutable `ref: <40-char-commit-sha>` in a dedicated workflow step and run its `scripts/lint_readme.py` against the target repo.

**External URL dead-link checks (`lychee`)**: Run external HTTP/HTTPS link checks on a **weekly cron schedule** (plus manual `workflow_dispatch`), NOT as a hard PR blocker, so third-party website hiccups or rate limits never stall merges.

---

## 4. Human Readability Acceptance Rubric (3s / 30s / 3m Funnel)

After `lint_readme.py` returns `0`, perform a quick visual review (ideally rendered on GitHub in both light and dark mode):

| Stage | Pass Question | Failure Signal |
| :--- | :--- | :--- |
| **3-Second Scan** | Can a stranger state *what this project is* and *who it is for* from the title, 1-liner, and first visual without scrolling? | Generic buzzwords, 10 badges pushing value below the fold, pure wall of text |
| **30-Second Proof** | Can the reader verify the project works (screenshot, Mermaid flow, or copy-paste snippet) and run the shortest quickstart command? | Unverified/missing commands, buried install steps, internal architecture before usage |
| **3-Minute Deep Dive** | Are deep details (full layout, env vars, architecture, agent contract) cleanly folded or routed to `docs/` / `AGENTS.md`? | 300-line flat dump mixing user guide with maintainer checklists |
| **Dark/Light & Privacy** | Are diagrams and transparent PNGs legible on both light and dark GitHub themes? Are screenshots free of personal emails, tokens, or local paths? | Dark-on-dark invisible logo, hardcoded Mermaid light theme, real username/IP in screenshot |
| **Bilingual Parity (if applicable)** | Do `README.md` and `README.zh-CN.md` share the exact same commands, version requirements, links, and license? | Stale Chinese/English commands or broken mutual switcher |
