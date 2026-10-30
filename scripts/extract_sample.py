"""Extract a trusted bundled scenario into ordinary diagnostic files."""

import argparse
import json
from importlib.resources import files
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "sample",
        choices=[
            path.name.removesuffix(".json")
            for path in files("deploylens").joinpath("samples").iterdir()
            if path.name.endswith(".json")
        ],
    )
    parser.add_argument("--output", type=Path, default=Path("demo-input"))
    args = parser.parse_args()
    data = json.loads(files("deploylens").joinpath("samples", args.sample + ".json").read_text())
    args.output.mkdir(parents=True, exist_ok=True)
    for source in data["files"]:
        destination = args.output / source["name"]
        if destination.exists():
            parser.error(f"Refusing to overwrite {destination}; choose an empty output directory.")
    for source in data["files"]:
        destination = args.output / source["name"]
        destination.write_text(source["content"], encoding="utf-8")
        print(destination)


if __name__ == "__main__":
    main()
