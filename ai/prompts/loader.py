"""Versioned prompt files: front-matter (version) + `## SYSTEM` / `## USER` sections."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).parent


@lru_cache
def load(name: str) -> dict:
    text = (DIR / f"{name}.md").read_text()
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    meta, body = (m.group(1), m.group(2)) if m else ("", text)
    version = (re.search(r"version:\s*(\S+)", meta) or [None, "0"])[1]
    sys_m = re.search(r"## SYSTEM\n(.*?)(?=\n## USER|\Z)", body, re.S)
    usr_m = re.search(r"## USER\n(.*)", body, re.S)
    return {"name": name, "version": version, "system": sys_m.group(1).strip() if sys_m else "",
            "user": usr_m.group(1).strip() if usr_m else body.strip()}
