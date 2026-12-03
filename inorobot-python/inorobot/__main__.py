import argparse
from dataclasses import asdict
import json
import sys

from . import COMMANDS, Client, ControllerError
from .demo import run_demo
from .desktop import Desktop
from .local import alarm, instructions, project_files
from .reference import reference
from .config import connection_options
from .shell import run_shell


def main(argv=None):
    parser = argparse.ArgumentParser(prog="inorobot")
    sub = parser.add_subparsers(dest="operation", required=True)
    sub.add_parser("demo", help="exercise a local loopback peer")
    catalog = sub.add_parser("catalog", help="list Ethernet verbs with appendix row numbers")
    catalog.add_argument("term", nargs="?", default="")
    catalog.add_argument("--access", choices=("read", "control", "session"))
    for op in ("query", "status", "pose", "joints", "shell"):
        network = sub.add_parser(op)
        network.add_argument("--env-file", help="connection file (default: .env in current directory)")
        network.add_argument("--host")
        network.add_argument("--port", type=int)
        network.add_argument("--timeout", type=float)
        network.add_argument("--encoding")
        if op == "query":
            network.add_argument("name")
            network.add_argument("arguments", nargs="*")
    for op in ("instructions", "alarm", "desktop", "reference"):
        local = sub.add_parser(op)
        local.add_argument("--install", required=True)
        if op in ("instructions", "alarm"):
            local.add_argument("--language", choices=("zh", "en"), default="zh")
        if op == "instructions":
            local.add_argument("term", nargs="?", default="")
        elif op == "alarm":
            local.add_argument("code", help="hexadecimal fault code")
        elif op == "reference":
            local.add_argument("name")
            local.add_argument("--archiver", help="7-Zip executable")
        else:
            local.add_argument("--pid", type=int, required=True)
            local.add_argument("--name")
            local.add_argument("--msaa", action="store_true")
    sub.add_parser("project").add_argument("descriptor")
    args = parser.parse_args(argv)
    op = args.operation
    try:
        if op == "demo":
            result = run_demo()
        elif op == "catalog":
            result = [asdict(c) for c in COMMANDS.values()
                      if any(args.term.casefold() in term.casefold() for term in (c.name, *c.native_functions)) and
                      (not args.access or c.access == args.access)]
        elif op == "instructions":
            result = instructions(args.install, args.term, args.language)
        elif op == "alarm":
            result = alarm(args.install, args.code, args.language)
        elif op == "project":
            result = project_files(args.descriptor)
        elif op == "desktop":
            ui = Desktop(args.install, args.pid)
            if args.msaa:
                result = [item for item in ui.legacy_elements() if not args.name or item["Name"] == args.name]
            else:
                result = ui.elements(name=args.name)
        elif op == "reference":
            result = reference(args.install, args.name, archiver=args.archiver)
        else:
            if op == "query" and (args.name not in COMMANDS or COMMANDS[args.name].access != "read"):
                parser.error("query requires a catalogued read command")
            with Client(**connection_options(args)) as client:
                if op == "shell":
                    return run_shell(client)
                if op == "query":
                    result = client.query(args.name, *args.arguments)
                elif op == "status":
                    result = client.status()
                else:
                    result = asdict(getattr(client, op)())
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, KeyError, OSError, ControllerError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
