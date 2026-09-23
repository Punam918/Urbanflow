from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _format_value(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def build_markdown_report(
    title: str,
    metadata: dict[str, Any],
    sections: dict[str, dict[str, Any]],
    output: str | Path,
) -> Path:
    lines = [f"# {title}", "", "## Run metadata", ""]
    lines.extend(f"- **{key}:** {_format_value(value)}" for key, value in metadata.items())
    for section_name, values in sections.items():
        lines.extend(["", f"## {section_name}", "", "| Metric | Value |", "|---|---:|"])
        for key, value in values.items():
            if isinstance(value, (dict, list)):
                rendered = f"`{json.dumps(value, sort_keys=True)}`"
            else:
                rendered = _format_value(value)
            lines.append(f"| {key} | {rendered} |")
    lines.extend(
        [
            "",
            "## Interpretation rules",
            "",
            "Results are valid only for the recorded hardware, software versions, dataset split, and configuration.",
            "Do not label the system real-time unless sustained per-stream FPS and p95 "
            "end-to-end latency satisfy the declared target.",
            "Report failed runs and domain slices; do not select only the best random seed.",
        ]
    )
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
