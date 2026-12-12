#!/usr/bin/env python3

from __future__ import annotations

import argparse
import sys

if sys.version_info < (3, 10):
    sys.exit("Long Narde AI needs Python 3.10 or newer.")

from narde.server.app import serve


def main() -> None:
    parser = argparse.ArgumentParser(description="Long Narde AI – game and AI algorithm explorer")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    serve(args.host, args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    main()
