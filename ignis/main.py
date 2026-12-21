"""Starlight Shell entry point."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def main() -> None:
    try:
        from ignis.app import IgnisApp

        IgnisApp.init()
    except Exception as exc:
        print(f"ignis.init failed: {exc}", file=__import__("sys").stderr)
        raise SystemExit(1) from exc

    try:
        from modules.wallpaperpicker import init as wp_init

        wp_init()
    except Exception as exc:
        import logging

        logging.getLogger("wpick").debug("wpick init failed: %s", exc)


if __name__ == "__main__":
    main()


def boot():
    """Startup bootstrap hook used by the launcher wrapper."""
    try:
        from ignis.app import IgnisApp

        IgnisApp.init()
    except Exception as exc:
        print(f"ignis.boot failed: {exc}", file=__import__("sys").stderr)
        raise SystemExit(1) from exc
