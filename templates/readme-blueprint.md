# Shared README Blueprint & Archetype Modules

Use the **Core Skeleton** for every repository, then plug in the matching **Archetype Module** below. Remove all `[placeholder]` instructions before committing.

---

## Core Skeleton (Shared Across All Archetypes)

```markdown
# <project-name>

**English** | [简体中文](./README.zh-CN.md)

<One plain sentence: what this project does and for whom (no buzzwords).>

<!-- Keep badges <= 4 high-signal items (e.g., CI, release/version, license) -->
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](./LICENSE)

<!-- Insert the Archetype Primary Proof right here (screenshot / code snippet / Mermaid diagram) -->

## Quick Start

```bash
# Shortest verified install + run path from Stage 0 inventory
```

## Key Capabilities

- **<Short outcome label>**: <Concrete behavior or boundary in 1–2 lines.>
- **<Short outcome label>**: <Concrete behavior or boundary in 1–2 lines.>
- **<Short outcome label>**: <Concrete behavior or boundary in 1–2 lines.>

<!-- Insert Archetype-Specific Section(s) here -->

## Documentation

- [Architecture](./docs/ARCHITECTURE.md) — <when to read>
- [Agent Workflow](./AGENTS.md) — <when to read>

## License

[MIT](./LICENSE)
```

---

## Archetype Module A: `product-app`

Insert right below the 1-liner:

```markdown
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/preview-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="./assets/preview-light.png">
  <img alt="<Describe what the screenshot demonstrates>" src="./assets/preview-light.png" width="840">
</picture>
```

Fold secondary operational/dev details under `<details>`:

```markdown
<details>
<summary><strong>Development commands, environment variables &amp; deployment</strong></summary>

| Command | Purpose |
| :--- | :--- |
| `<cmd>` | <Verified description> |

</details>
```

---

## Archetype Module B: `cli-lib`

Insert right below the 1-liner (**Immediate Proof**):

```markdown
```bash
# 1. Install
<one-line install command>

# 2. Run on a real input
<minimal command>
# -> <concise expected output>
```
```

Add a compact command/API table:

```markdown
## Command Reference

| Command | What It Does |
| :--- | :--- |
| `<tool subcmd>` | <Single-line behavior> |
```

---

## Archetype Module C: `agent-skill-spec`

Insert right below the 1-liner (concise Mermaid diagram without hardcoded theme):

````markdown
```mermaid
flowchart LR
    A["Stage 1: Fact Inventory"] --> B["Stage 2: Structure & Draft"]
    B --> C["Stage 3: Deterministic Gate"]
    C --> D["Stage 4: Human Review"]
```
````

Include multi-agent installation paths + one concrete prompt example:

```markdown
## Install

Copy or symlink this skill directory into your agent host:
- Antigravity: `~/.gemini/config/skills/<skill-name>/`
- Claude Code: `~/.claude/skills/<skill-name>/`
- Project-scoped: `<repo>/.agents/skills/<skill-name>/`

## Example Prompt

> Read `<skill-name>/SKILL.md` and run Stage 0 inventory on this repository before proposing edits.
```

---

## Archetype Module D: `brand-hub`

Insert right below the 1-liner (fast routing table):

```markdown
## Index

| Path | Purpose | Read When |
| :--- | :--- | :--- |
| [`specs/...`](./specs/) | Core standards | Starting new pages or copy |
| [`assets/...`](./assets/) | Approved visual masters | Exporting icons or covers |
```
