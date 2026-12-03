"""Offline wire conformance check against the user's installed CHM examples."""

import argparse
from collections import defaultdict
from pathlib import Path
import re
import socket
import sys
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inorobot import COMMANDS, Client
from inorobot.reference import _guide_rows


def check(install, archiver):
    captured = Mock(spec=socket.socket)
    captured.recv.return_value = b"##ok$$"
    rows = defaultdict(list)
    with patch("socket.create_connection", return_value=captured), Client("offline") as client:
        for cells in _guide_rows(install, archiver):
            if len(cells) != 3 or not cells[0].isdecimal() or int(cells[0]) < 3:
                continue
            # Each row may list alternatives; take the first documented request.
            first = re.sub(r"^(?:\(1\)|1\.)\s*", "", cells[-1])
            first = re.split(r"\s*(?:\(2\)|\s2\.)\s*(?=[A-Za-z])", first, maxsplit=1)[0]
            name, *args = first.split()
            if name == "UserLogin":
                args = ["1", "test-only"]  # no credential from the manual
            access = COMMANDS[name].access
            if access == "read":
                client.query(name, *args)
            elif access == "control":
                client.acquire()
                client.control(name, *args)
            elif name == "UserLogin":
                client.login(int(args[0]), args[1])
            else:
                {"AcqPermit": client.acquire, "RemovePermit": client.release,
                 "UserLogout": client.logout}[name]()
            expected = ("@@" + " ".join([name, *args]) + "$$").encode("utf-8")
            captured.sendall.assert_called_with(expected)
            rows[name].append(int(cells[0]))
    assert {name: tuple(ids) for name, ids in rows.items()} == {
        name: spec.manual_rows for name, spec in COMMANDS.items()
    }
    print(f"Offline wire serialization verified: {sum(map(len, rows.values()))} rows, {len(rows)} verbs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", required=True)
    parser.add_argument("--archiver")
    args = parser.parse_args()
    check(args.install, args.archiver)
