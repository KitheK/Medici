"""``python -m medici.cli review <posting-file>``: print a review card. Nothing is ever sent."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from medici.cli.card import format_card
from medici.cli.demo import BANNER, demo_stages
from medici.cli.review import ReviewError, Stages, run_review
from medici.fetch import Fetcher
from medici.model import ModelError
from medici.model.anthropic_client import AnthropicModelClient


def default_stages() -> Stages:
    """Stages for a normal run. They never fall back to fixtures or the fake model."""
    try:
        client = AnthropicModelClient.from_env()
    except ModelError:
        raise ReviewError(
            "No model is set up. Set ANTHROPIC_API_KEY, or add --demo to see an invented example."
        ) from None
    return Stages(client=client, fetcher=Fetcher())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="medici", description="Review people for one posting.")
    commands = parser.add_subparsers(dest="command", required=True)
    review = commands.add_parser("review", help="print a review card for one job posting")
    review.add_argument("posting_file", type=Path, help="text file holding the job posting")
    review.add_argument(
        "--demo",
        action="store_true",
        help="use invented people, a local test site and a fake model (no key, no internet)",
    )
    return parser


def _read_posting(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, ValueError):
        raise ReviewError("The posting file could not be read as a UTF-8 text file.") from None
    if not text.strip():
        raise ReviewError("The posting file is empty.")
    return text


def main(
    argv: Sequence[str] | None = None, *, make_stages: Callable[[], Stages] = default_stages
) -> int:
    args = build_parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # an old Windows console cannot print every name
    try:
        text = _read_posting(args.posting_file)
        if args.demo:
            print(BANNER + "\n", flush=True)
            with demo_stages(text) as stages:
                card = format_card(run_review(text, stages))
        else:
            card = format_card(run_review(text, make_stages()))
    except ReviewError as err:
        print(f"medici: {err}", file=sys.stderr)
        return 1
    except Exception as err:  # noqa: BLE001 - a trace could print names from a page or posting
        print(f"medici: unexpected error ({type(err).__name__}).", file=sys.stderr)
        return 1
    print(card)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
