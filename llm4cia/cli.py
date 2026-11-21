"""Command-line entry point for the local analysis interface."""

from __future__ import annotations

import argparse
from pathlib import Path

from .config import ConfigurationError, Settings
from .graph import GraphQueryError
from .web import create_app


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="llm4cia", description="Start the local change impact analysis interface.",
    )
    parser.add_argument(
        "--config-dir", type=Path, default=Path.cwd(),
        help="directory for environment files and relative graph paths (default: current directory)",
    )
    parser.add_argument("--port", type=int, default=1992, help="local HTTP port (default: 1992)")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if not args.config_dir.is_dir():
        parser.error("--config-dir must be an existing directory")
    try:
        settings = Settings.from_env(root=args.config_dir)
        app = create_app(settings=settings)
    except (ConfigurationError, GraphQueryError) as error:
        parser.error(str(error))
    app.run(host="127.0.0.1", port=args.port, debug=False)
