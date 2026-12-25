"""Export AnnotaBench OpenAPI 3.1 schema to docs/openapi.json."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from annotabench.api import app  # noqa: E402


def main():
    output = ROOT / "docs" / "openapi.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    schema = app.openapi()
    output.write_text(json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Exported {len(schema.get('paths', {}))} paths to {output}")


if __name__ == "__main__":
    main()
