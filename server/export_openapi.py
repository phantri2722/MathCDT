"""Export the public API contract without database or provider credentials."""

from argparse import ArgumentParser
from pathlib import Path

import yaml

from server.src.app import create_app


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check the committed contract for drift.")
    args = parser.parse_args()
    target = Path(__file__).resolve().parents[1] / "openapi.yaml"
    schema = create_app("unused", bytes(32)).openapi()
    if args.check:
        if not target.is_file() or yaml.safe_load(target.read_text(encoding="utf-8")) != schema:
            parser.exit(1, "openapi.yaml is stale. Run uv run --locked python -m server.export_openapi.\n")
        return

    target.write_text(yaml.safe_dump(schema, sort_keys=False, allow_unicode=True), encoding="utf-8")


if __name__ == "__main__":
    main()
