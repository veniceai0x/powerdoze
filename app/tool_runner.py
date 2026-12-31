import json
import sys

from .config import get_settings
from .tools import run_tool


def main() -> None:
    if len(sys.argv) != 2:
        sys.stdout.write(json.dumps({"ok": False, "error": "Expected one JSON payload"}))
        raise SystemExit(2)
    try:
        payload = json.loads(sys.argv[1])
        if not isinstance(payload, dict):
            raise ValueError("Payload must be a JSON object")
        result = run_tool(str(payload.get("tool", "")), payload, get_settings())
    except Exception as exc:
        sys.stdout.write(json.dumps({"ok": False, "error": str(exc)}))
        raise SystemExit(2)
    sys.stdout.write(json.dumps({"ok": True, "result": result}))


if __name__ == "__main__":
    main()
