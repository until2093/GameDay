#!/usr/bin/env python3
try:
    from gameday.web import main
except ModuleNotFoundError as exc:
    raise SystemExit(f"Missing package {exc.name!r}. Install the requirements first: pip install -r requirements.txt")

if __name__ == "__main__":
    raise SystemExit(main())
