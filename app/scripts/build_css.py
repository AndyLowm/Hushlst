"""Build app/static/css/output.css with the Tailwind CLI.

Usage: uv run python -m app.scripts.build_css [--watch]

The Tailwind binary is downloaded on the first run.
"""

import argparse
import sys
from pathlib import Path

import pytailwindcss
from pytailwindcss.exceptions import PyTailwindCssException

TAILWIND_VERSION = "v4.3.5"

# Worked out here rather than imported from config, so a deploy can build CSS without DATABASE_URL
CSS_DIR = Path(__file__).resolve().parents[1] / "static" / "css"


def tailwind_args(watch: bool) -> list[str]:
    args = ["-i", str(CSS_DIR / "input.css"), "-o", str(CSS_DIR / "output.css")]
    args.append("--watch" if watch else "--minify")
    return args


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the site's CSS with Tailwind.")
    parser.add_argument("--watch", action="store_true", help="keep running and rebuild when templates change")
    args = parser.parse_args(argv)

    try:
        result = pytailwindcss.run(
            tailwind_args(args.watch),
            version=TAILWIND_VERSION,
            auto_install=True,
            live_output=True,
        )
    except PyTailwindCssException as err:
        print(f"Could not build the CSS: {err}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:  # Ctrl+C is how --watch is stopped
        return 130
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
