"""Wire verbs and their row numbers in the bundled Ethernet guide, appendix 2."""

import csv
from dataclasses import dataclass
from importlib.resources import files
from types import MappingProxyType


@dataclass(frozen=True)
class Command:
    name: str
    access: str
    manual_rows: tuple[int, ...]
    native_functions: tuple[str, ...]


def _load():
    with files(__package__).joinpath("commands.tsv").open(encoding="utf-8") as source:
        rows = csv.DictReader(source, delimiter="\t")
        entries = {}
        for row in rows:
            cmd = Command(row["name"], row["access"],
                          tuple(map(int, row["manual_rows"].split(","))),
                          tuple(filter(None, (row["native_functions"] or "").split(","))))
            entries[cmd.name] = cmd
        return entries


COMMANDS = MappingProxyType(_load())
