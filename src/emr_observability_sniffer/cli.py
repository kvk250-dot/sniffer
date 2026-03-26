from __future__ import annotations

import argparse

from .config import SnifferConfig
from .logging_utils import configure_logging
from .service import SnifferService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="EMR Spark step observability sniffer")
    parser.add_argument(
        "command",
        choices=["run"],
        help="Run the sniffer loop",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    config = SnifferConfig.from_env()
    configure_logging(config.log_level)

    if args.command == "run":
        SnifferService(config).run_forever()
