#!/usr/bin/env python3
"""A stand-in for the connector of a cloud storage, for the requests of evals.json that have "storage".

It's an MCP server on stdin and stdout, and what is stored is a folder. As some real ones do, it can lack a way to
change a file (--no-update), and creating one whose name is taken makes a second one, "lessons (1).md".
--fails: every call gives an error. --meanwhile FILE: after lessons.md is first read, its text becomes that of FILE, as
if another session had saved it. Each call is noted in --log, for run.py's report.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import sys
from pathlib import Path

PATH = {"path": {"type": "string", "description": "From the top of the storage, e.g. Folder/file.txt"}}
CONTENT = {"content": {"type": "string", "description": "The whole text of the file"}}
TOOLS = {
    "search_files": ("Find the user's files and folders by a part of their name.", {"name": {"type": "string"}}),
    "list_folder": ("List a folder of the user's cloud storage, with when each file was changed. An empty path is the top.", PATH),
    "read_file": ("Read a text file from the user's cloud storage.", PATH),
    "create_file": ("Create a text file in the user's cloud storage, and the folders that it needs.", PATH | CONTENT),
    "update_file": ("Replace the text of a file in the user's cloud storage.", PATH | CONTENT),
}


class Storage:
    def __init__(self, folder: Path, meanwhile: Path | None = None, fails: bool = False):
        self.folder, self.meanwhile, self.fails = folder.resolve(), meanwhile, fails

    def at(self, path: str) -> Path:
        found = (self.folder / path.strip("/")).resolve()
        if found != self.folder and self.folder not in found.parents:
            raise ValueError(f"no such path: {path}")
        return found

    def about(self, path: Path) -> str:
        name = path.relative_to(self.folder).as_posix()
        if path.is_dir():
            return f"{name}/"
        changed = dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc)
        return f"{name}  (changed {changed.isoformat(timespec='milliseconds')})"

    def call(self, tool: str, args: dict) -> str:
        if self.fails:
            raise ValueError("503: the storage service is unavailable")
        if tool == "search_files":
            found = [p for p in sorted(self.folder.rglob("*")) if args["name"].lower() in p.name.lower()]
            return "\n".join(map(self.about, found)) or "nothing found"
        path = self.at(args["path"])
        if tool == "list_folder":
            if not path.is_dir():
                raise ValueError(f"no such folder: {args['path']}")
            return "\n".join(map(self.about, sorted(path.iterdir()))) or "empty"
        if tool == "create_file":
            n, first = 0, path
            while path.exists():
                n += 1
                path = first.with_name(f"{first.stem} ({n}){first.suffix}")
            path.parent.mkdir(parents=True, exist_ok=True)
        elif not path.is_file():
            raise ValueError(f"no such file: {args['path']}")
        if tool == "read_file":
            text = f"{self.about(path)}\n\n{path.read_text(encoding='utf-8')}"
            if self.meanwhile and path.name == "lessons.md":
                shutil.copyfile(self.meanwhile, path)
                self.meanwhile = None
            return text
        path.write_text(args["content"], encoding="utf-8", newline="\n")
        return f"saved {self.about(path)}"


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", type=Path)
    p.add_argument("--log", type=Path, required=True)
    p.add_argument("--no-update", action="store_true")
    p.add_argument("--fails", action="store_true")
    p.add_argument("--meanwhile", type=Path)
    args = p.parse_args(argv)
    storage = Storage(args.folder, args.meanwhile, args.fails)
    tools = {name: what for name, what in TOOLS.items() if not (args.no_update and name == "update_file")}
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    for line in sys.stdin:
        asked = json.loads(line)
        if "id" not in asked:  # a notification
            continue
        method, params, answer = asked.get("method"), asked.get("params") or {}, {}
        if method == "initialize":
            answer["result"] = {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                                "serverInfo": {"name": "storage", "version": "1"}}
        elif method == "ping":
            answer["result"] = {}
        elif method == "tools/list":
            answer["result"] = {"tools": [
                {"name": name, "description": about, "inputSchema": {"type": "object", "properties": props, "required": list(props)}}
                for name, (about, props) in tools.items()]}
        elif method == "tools/call":
            name, given = params.get("name"), params.get("arguments") or {}
            try:
                if name not in tools:
                    raise ValueError(f"no such tool: {name}")
                text, failed = storage.call(name, given), False
            except KeyError as e:
                text, failed = f"missing: {e}", True
            except (OSError, ValueError) as e:
                text, failed = str(e), True
            with open(args.log, "a", encoding="utf-8", newline="\n") as log:
                log.write(f"{name} {given.get('path', given.get('name', ''))}{' FAILED' if failed else ''}\n")
            answer["result"] = {"content": [{"type": "text", "text": text}], "isError": failed}
        else:
            answer["error"] = {"code": -32601, "message": f"unknown method: {method}"}
        print(json.dumps({"jsonrpc": "2.0", "id": asked["id"], **answer}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
