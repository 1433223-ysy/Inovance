"""Look up argument and reply details in a user's local vendor help file."""

from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import subprocess

from .catalog import COMMANDS


class _Table(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag == "td" and self.row is not None:
            self.cell = []

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag == "td" and self.cell is not None:
            self.row.append(" ".join(" ".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row:
            self.rows.append(self.row)
            self.row = None


def _guide_rows(install, archiver=None):
    guide = Path(install) / "Manuals/ZH-CN/远程以太网手册.chm"
    if not guide.is_file():
        raise FileNotFoundError(guide)
    executable = archiver or shutil.which("7z") or shutil.which("7zz")
    if not executable:
        raise FileNotFoundError("Pass the path of 7z.exe with --archiver")
    proc = subprocess.run([str(executable), "x", "-so", str(guide), "18.html"],
                          capture_output=True, timeout=30, check=False)
    if proc.returncode or not proc.stdout:
        raise ValueError("Cannot extract appendix 2 from the selected local guide")
    table = _Table()
    table.feed(proc.stdout.decode("gb18030"))
    table.close()
    return table.rows


def reference(install, name, *, archiver=None):
    cmd = COMMANDS[name]
    matches = []
    current = None
    for cells in _guide_rows(install, archiver):
        if len(cells) == 3:
            number, _, example = cells
            verb = re.sub(r"^(?:\(1\)|1\.)\s*", "", example).split()
            current = None
            if number.isdecimal() and int(number) in cmd.manual_rows and verb[:1] == [name]:
                current = {"row": int(number), "format": example}
                matches.append(current)
        elif current is not None and len(cells) == 2:
            current[cells[0]] = cells[1]
    if not matches:
        raise ValueError("The local guide does not match this catalog")
    return matches
