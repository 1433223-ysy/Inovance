"""Read installations and exported projects without starting RobotLab."""

import re
from pathlib import Path
import xml.etree.ElementTree as ET


def instructions(install, term="", language="zh"):
    filename = {"zh": "ZH-CN_Interpreter.xml", "en": "EN_Interpreter.xml"}[language]
    root = ET.parse(Path(install) / "Config" / filename).getroot()
    return [{"name": node.attrib["Name"],
             "signatures": [s.text or "" for s in node.findall("Syntax/SyntaxTip")],
             "notes": [s.text or "" for s in node.findall("Syntax/Annotation")]}
            for node in root.findall("Instruction")
            if term.casefold() in node.attrib["Name"].casefold()]


def alarm(install, code, language="zh"):
    number = code if type(code) is int else int(str(code).strip().lower().removesuffix("h"), 16)
    root = ET.parse(Path(install) / "Config" / "ErroCodeInfo.xml").getroot()
    locale = {"zh": "2052", "en": "1033"}[language]
    for item in root.findall("ErrorCode"):
        text = (item.findtext("Id") or "").strip()
        if re.fullmatch(r"(?:0x)?[0-9a-fA-F]+", text) and int(text, 16) == number:
            return {k: (item.findtext(f"{k}[@LcId='{locale}']") or "").strip()
                    for k in ("Description", "Reason", "Resolvent")}
    raise KeyError(f"Unknown alarm 0x{number:04X}")


def project_files(project):
    """Inspect the files actually present beside a selected .prj descriptor."""
    project = Path(project)
    if not project.is_file() or project.suffix.lower() != ".prj":
        raise ValueError("Expected an exported .prj file")
    root = project.parent
    entries = sorted((f for f in root.rglob("*") if f.is_file()),
                     key=lambda p: p.as_posix().casefold())
    return {"project": project.name,
            "programs": [p.relative_to(root).as_posix() for p in entries if p.suffix.lower() == ".pro"],
            "points": [p.relative_to(root).as_posix() for p in entries if p.suffix.lower() == ".pts"],
            "data": [p.relative_to(root).as_posix() for p in entries
                     if p.suffix.lower() in {".jsn", ".dat"}]}
