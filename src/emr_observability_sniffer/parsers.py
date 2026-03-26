from __future__ import annotations

from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET


def parse_properties_file(path: str) -> dict[str, str]:
    file_path = Path(path)
    if not file_path.exists():
        return {}

    properties: dict[str, str] = {}
    for raw_line in file_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition(" ")
        if not _:
            key, _, value = line.partition("=")
        if key:
            properties[key.strip()] = value.strip()
    return properties


def parse_shell_env(path: str) -> dict[str, str]:
    file_path = Path(path)
    if not file_path.exists():
        return {}

    env_vars: dict[str, str] = {}
    for raw_line in file_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :]
        key, value = line.split("=", 1)
        env_vars[key.strip()] = value.strip().strip('"').strip("'")
    return env_vars


def parse_hadoop_xml(path: str) -> dict[str, Any]:
    file_path = Path(path)
    if not file_path.exists():
        return {}

    tree = ET.parse(file_path)
    root = tree.getroot()
    properties: dict[str, Any] = {}
    for prop in root.findall("property"):
        name = prop.findtext("name")
        value = prop.findtext("value")
        if name:
            properties[name] = value
    return properties
