#!/usr/bin/env python3
"""Generate an offline dual-theme (GitHub Light & Dark) + narrow-width SVG preview HTML page.

Zero third-party dependencies (Python 3.11+ stdlib only).
"""
from __future__ import annotations

import argparse
import base64
import html
import sys
from pathlib import Path

from _common import check_python_version


def collect_svgs(inputs: list[Path]) -> list[Path]:
    found: list[Path] = []
    for p in inputs:
        rp = p.resolve()
        if rp.is_file() and rp.suffix.lower() == ".svg":
            found.append(rp)
        elif rp.is_dir():
            for child in sorted(rp.rglob("*.svg")):
                found.append(child.resolve())
        else:
            raise FileNotFoundError(f"SVG file or directory not found: {p}")
    if not found:
        raise FileNotFoundError("No .svg files found in the provided paths.")
    return found


def build_preview_html(svg_files: list[Path], out_file: Path) -> str:
    sections: list[str] = []
    for svg in svg_files:
        raw_bytes = svg.read_bytes()
        size_kib = round(len(raw_bytes) / 1024, 1)
        b64 = base64.b64encode(raw_bytes).decode("ascii")
        data_uri = f"data:image/svg+xml;base64,{b64}"
        esc_name = html.escape(svg.name)
        sections.append(
            f"""
    <section class="asset-group">
      <h2><code>{esc_name}</code> <span class="meta">({size_kib} KiB)</span></h2>
      <div class="stage light">
        <div class="label">GitHub Light (#ffffff · 896px main column)</div>
        <div class="canvas"><img src="{data_uri}" alt="{esc_name} on light background"></div>
      </div>
      <div class="stage dark">
        <div class="label">GitHub Dark (#0d1117 · 896px main column)</div>
        <div class="canvas"><img src="{data_uri}" alt="{esc_name} on dark background"></div>
      </div>
      <div class="stage mobile">
        <div class="label">Narrow / Mobile Preview (375px width)</div>
        <div class="canvas narrow"><img src="{data_uri}" alt="{esc_name} mobile width"></div>
      </div>
    </section>"""
        )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>hohum-readme SVG Dual-Theme Preview</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 28px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
      background: #eceef1;
      color: #1f2328;
    }}
    h1 {{ margin: 0 0 8px; font-size: 20px; }}
    p.hint {{ margin: 0 0 24px; color: #59636e; font-size: 14px; }}
    .asset-group {{ margin-bottom: 36px; }}
    h2 {{ margin: 0 0 12px; font-size: 16px; }}
    .meta {{ font-weight: 400; color: #59636e; font-size: 13px; }}
    .stage {{
      border-radius: 8px;
      padding: 16px 20px 22px;
      margin-bottom: 16px;
      border: 1px solid #d0d7de;
      max-width: 940px;
    }}
    .stage.light {{ background: #ffffff; color: #1f2328; }}
    .stage.dark {{ background: #0d1117; color: #e6edf3; border-color: #30363d; }}
    .stage.mobile {{ background: #ffffff; color: #1f2328; max-width: 420px; }}
    .label {{ font-size: 12px; opacity: 0.72; margin-bottom: 12px; font-family: ui-monospace, SFMono-Regular, Consolas, monospace; }}
    .canvas {{ width: 100%; max-width: 896px; }}
    .canvas.narrow {{ max-width: 375px; }}
    .canvas img {{ display: block; max-width: 100%; height: auto; }}
  </style>
</head>
<body>
  <h1>SVG Dual-Theme &amp; Responsive Visual Audit</h1>
  <p class="hint">Check text legibility, border contrast, and zero clipping across GitHub Light (#ffffff), GitHub Dark (#0d1117), and 375px narrow widths.</p>
  {''.join(sections)}
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    try:
        check_python_version()
    except RuntimeError as exc:
        print(f"[TOOL ERROR] {exc}", file=sys.stderr)
        return 3

    parser = argparse.ArgumentParser(description="Generate a dual-theme GitHub SVG preview HTML page.")
    parser.add_argument("paths", nargs="+", help="One or more .svg files or directories containing .svg files")
    parser.add_argument("--out", required=True, help="Output HTML file path")
    args = parser.parse_args(argv)

    try:
        svgs = collect_svgs([Path(p) for p in args.paths])
        out_path = Path(args.out).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(build_preview_html(svgs, out_path), encoding="utf-8")
    except Exception as exc:
        print(f"[TOOL ERROR] {exc}", file=sys.stderr)
        return 3

    print(f"Preview written to {out_path} ({len(svgs)} SVG file(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
