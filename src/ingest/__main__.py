"""Ingest the corpus: python -m src.ingest --schemes all"""

import argparse

from src.ingest.pipeline import run_ingest


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Download and index the mutual fund corpus.")
    parser.add_argument(
        "--schemes",
        default="all",
        help="all, or a comma-separated list of scheme ids",
    )
    args = parser.parse_args(argv)
    schemes = None if args.schemes.strip() == "all" else [item.strip() for item in args.schemes.split(",")]
    result = run_ingest(schemes=schemes)
    failures = [record for record in result.fetches if not record.ok]
    print(f"urls {len(result.fetches)}, failures {len(failures)}, facts {len(result.facts)}, chunks {len(result.chunks)}")
    for record in failures:
        print(f"failed {record.status_code or '-'} {record.requested_url} {record.error}")


if __name__ == "__main__":
    main()
