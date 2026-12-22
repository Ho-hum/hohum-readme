# hohum-readme

[English](./README.md) | **简体中文**

一套零第三方依赖（Python 3.11+ 标准库）的 GitHub 仓库 README 工程化 Skill 与确定性校验工具，帮助你把粗糙的内部笔记重构为清晰、易扫读、长期防漂移的项目前门。

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB.svg)](./scripts/lint_readme.py)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](./LICENSE)

```mermaid
flowchart LR
    A["阶段 0<br/>事实盘点"] --> B["阶段 1<br/>仓库分型"]
    B --> C["阶段 2-3<br/>起草与同步"]
    C --> D["阶段 4<br/>静态门禁"]
    D --> E["人工复核<br/>浅深色验收"]
```

核心分工：**脚本验证事实，Agent 判断语义与结构，人工验收最终呈现。**

## 快速开始

在任意本地仓库上直接运行只读盘点与确定性校验（零第三方包安装）：

```bash
# 1. 只读盘点仓库事实（已声明命令、现有文档、现成视觉素材）
python scripts/inventory_repo.py /path/to/your-repo

# 2. 校验本地断链、大小写、敏感泄露、锚点与双语关键事实一致性
python scripts/lint_readme.py /path/to/your-repo
```

运行本仓库自带单元测试套件：

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

## 安装为 Agent Skill

将本仓库目录复制（或通过软链接 / Windows Junction 挂载）到对应 Agent 的技能目录：

- **Antigravity**：`~/.gemini/config/skills/hohum-readme/`
- **Claude Code**：`~/.claude/skills/hohum-readme/`
- **项目级共享**：`<repo>/.agents/skills/hohum-readme/`

### 示例提示词

> 先阅读 `hohum-readme/SKILL.md`。对当前仓库执行阶段 0 只读盘点与 README 体检，指出可读性与文档漂移的核心问题，再给出重构方案，把过长的内部架构细节下沉到 `docs/` 或折叠块中。

## 核心能力

- **事实先行只读盘点**：静态提取 `package.json`、`pyproject.toml`、`Cargo.toml`、`Makefile`、`scripts/`、已有文档与视觉素材，绝不自动执行目标仓库代码。
- **四大仓库分型路由**：区分 `product-app`、`cli-lib`、`agent-skill-spec`、`brand-hub`，各自匹配最直接的首屏视觉证据与 Diátaxis 文档边界。
- **三级门禁 + `UNVERIFIED`**：仅对确定性事实错误阻断（本地断链、Windows/Linux 大小写错配、路径越界、脱敏后的本机路径/密钥泄露、`<picture>` 缺兜底）；文风建议永不默认阻断，超出语法子集的构造透明标记为 `UNVERIFIED` 杜绝误报。
- **存量 Baseline 与双语关键事实同步**：支持 `--baseline` 仅阻断新增错误，适合老仓渐进治理；双语模式下重点比对命令、本地链接与许可等客观事实，允许自然本地化表述。

<details>
<summary><strong>目录结构与校验退出码说明</strong></summary>

```text
hohum-readme/
├── SKILL.md                           # 精炼主工作流（渐进式披露入口）
├── README.md                          # 英文主入口
├── README.zh-CN.md                    # 简体中文同步版本
├── references/
│   ├── writing-and-gfm-guide.md       # 四大分型、GFM 暗黑适配、去 AI 腔、npm/PyPI 规范
│   └── review-and-ci-guide.md         # 3秒/30秒/3分钟量表、规则分级、baseline 与固定版本 CI
├── templates/
│   ├── readme-blueprint.md            # 共享核心骨架 + 四组分型可选模块
│   └── github-readme-lint.yml         # 固定版本 CI 模板 + 周度外部死链巡检
├── scripts/
│   ├── _common.py                     # GFM 围栏状态机、路径越界与大小写校验
│   ├── inventory_repo.py              # 阶段 0 只读事实盘点器
│   ├── lint_readme.py                 # 阶段 4 确定性门禁校验器（含本地 SVG 静态体检）
│   └── preview_svg.py                 # 离线 GitHub 浅/深色 + 375px SVG 双底预览生成器
└── tests/
    └── test_readme_tools.py           # 正反例 fixtures 单元测试
```

| 退出码 | 含义 |
| :--- | :--- |
| `0` | 通过（无阻断级发现） |
| `1` | 门禁未通过（存在 `error`，或被 `--fail-on` / `--fail-on-warning` 升级的 `warning`） |
| `3` | 工具运行时异常（Python `< 3.11`、参数错误、目标文件缺失、baseline JSON 损坏） |

</details>

## 文档与模板导航

- [Skill 主流程（`SKILL.md`）](./SKILL.md) — 面向 AI Agent 的五阶段执行 SOP
- [写作、分型与 GFM 视觉指南](./references/writing-and-gfm-guide.md) — 首屏证据、`<picture>` 暗黑适配、去 AI 腔、双语与 npm/PyPI 发布差异
- [验收量表、Baseline 与 CI 指南](./references/review-and-ci-guide.md) — 三级规则策略、行内豁免、Mode C 增量治理与固定版本 CI
- [共享 README 骨架蓝图](./templates/readme-blueprint.md) — 核心骨架与四类仓库模块
- [GitHub Actions CI 模板](./templates/github-readme-lint.yml) — 本地确定性门禁 + 定时外部链接巡检

## 许可协议

[MIT](./LICENSE)

---

<p align="center">
  <a href="https://hohum.cc/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./docs/assets/cat-ho-hum-night.svg" />
      <source media="(prefers-color-scheme: light)" srcset="./docs/assets/cat-ho-hum-day.svg" />
      <img alt="ho-hum — 人只管睡，事交给猫" src="./docs/assets/cat-ho-hum-day.svg" width="136" />
    </picture>
  </a>
</p>
