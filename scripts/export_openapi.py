"""Write the live OpenAPI spec + a Markdown endpoint table to docs/api/ (run after changing any route).
usage: .venv\Scripts\python scripts\export_openapi.py"""
import json, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("LEWS_LIVE", "0")
from backend.app.main import app  # noqa: E402

spec = app.openapi()
out = ROOT / "docs" / "api"; out.mkdir(parents=True, exist_ok=True)
(out / "openapi.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
lines = ["# API endpoints (generated from code by scripts/export_openapi.py - do not edit by hand)", "",
         "| Method | Path | Summary |", "|---|---|---|"]
for path, ops in sorted(spec["paths"].items()):
    for method, op in ops.items():
        doc = (op.get("description") or op.get("summary") or "").strip().splitlines()[0] if (op.get("description") or op.get("summary")) else ""
        lines.append(f"| {method.upper()} | `{path}` | {doc.replace('|', '/')} |")
(out / "endpoints.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(len(lines) - 4, "operations ->", out)
