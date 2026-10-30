import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

from deploylens.engine import analyze
from deploylens.models import MAX_FILE_BYTES, IncidentRequest, SourceFile
from deploylens.parser import InputError
from deploylens.report import markdown


def main():
    parser = argparse.ArgumentParser(description="DeployLens · Kubernetes incident investigation")
    subparsers = parser.add_subparsers(dest="command", required=True)
    server = subparsers.add_parser("serve", help="Run the dashboard and API")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8000)
    command = subparsers.add_parser("analyze", help="Analyze exported JSON/YAML and log files")
    command.add_argument("files", type=Path, nargs="+")
    command.add_argument("--title", default="CLI investigation")
    command.add_argument("--format", choices=("markdown", "json"), default="markdown")
    command.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.command == "serve":
        import uvicorn

        uvicorn.run("deploylens.api:app", host=args.host, port=args.port)
        return
    try:
        files = []
        for path in args.files:
            with path.open("rb") as handle:
                data = handle.read(MAX_FILE_BYTES + 1)
            if len(data) > MAX_FILE_BYTES:
                raise InputError("Each input file must be at most 200,000 bytes.")
            files.append(SourceFile(name=path.name, content=data.decode("utf-8")))
        incident = analyze(IncidentRequest(title=args.title, files=files))
        report = incident.model_dump_json(indent=2) if args.format == "json" else markdown(incident)
        if args.output:
            args.output.write_text(report + "\n", encoding="utf-8")
            print(f"Report written to {args.output}")
        else:
            print(report)
    except (OSError, UnicodeError):
        print("Cannot read an input file as UTF-8 or write the report.", file=sys.stderr)
        sys.exit(2)
    except ValidationError as exc:
        print(
            "Invalid input: " + "; ".join(error["msg"] for error in exc.errors()), file=sys.stderr
        )
        sys.exit(2)
    except InputError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
