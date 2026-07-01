"""
Skill loader — reads YAML skill files from project and user directories.
"""

import sys
from pathlib import Path
from dataclasses import dataclass
from typing import List, Optional

try:
    import yaml
except ImportError:
    print("[SkillLoader] PyYAML not installed. Install with: pip install PyYAML")
    yaml = None


@dataclass
class Skill:
    name: str
    label: str
    description: str
    system_prompt: str
    source: str  # file path for debugging


# Skill file directories (project-level first, then user-level)
SKILLS_DIRS = [
    Path(__file__).parent.parent / "skills",           # Echo-write-ai/skills/
    Path.home() / ".echowrite" / "skills",              # ~/.echowrite/skills/
]


def _scan_skills_dir(path: Path) -> dict:
    """Scan a directory for .yaml skill files, return {name: skill_dict}."""
    if not path.exists():
        return {}
    skills = {}
    for f in path.iterdir():
        if not f.suffix.lower() in (".yaml", ".yml"):
            continue
        try:
            if yaml is None:
                continue
            with open(f, "r", encoding="utf-8") as fh:
                data = yaml.safe_load(fh)
            if not isinstance(data, dict):
                print(f"[SkillLoader] Skipping {f}: not a mapping")
                continue
            name = data.get("name")
            if not name:
                print(f"[SkillLoader] Skipping {f}: missing 'name'")
                continue
            if "label" not in data:
                print(f"[SkillLoader] Skipping {f}: missing 'label'")
                continue
            if "system_prompt" not in data:
                print(f"[SkillLoader] Skipping {f}: missing 'system_prompt'")
                continue
            data["source"] = str(f)
            skills[name] = data
        except Exception as e:
            print(f"[SkillLoader] Error loading {f}: {e}")
            continue
    return skills


def list_skills() -> List[dict]:
    """Return all available skills as {name, label, description} dicts (no system_prompt)."""
    all_skills = {}
    for d in SKILLS_DIRS:
        for name, s in _scan_skills_dir(d).items():
            all_skills[name] = s  # later dirs override earlier ones
    return [
        {
            "name": s["name"],
            "label": s.get("label", s["name"]),
            "description": s.get("description", ""),
        }
        for s in sorted(all_skills.values(), key=lambda x: x.get("label", x["name"]))
    ]


def load_skill(name: str) -> Optional[Skill]:
    """Load a specific skill by name. Returns None if not found."""
    for d in SKILLS_DIRS:
        if not d.exists():
            continue
        for ext in (".yaml", ".yml"):
            f = d / f"{name}{ext}"
            if f.exists():
                try:
                    if yaml is None:
                        return None
                    with open(f, "r", encoding="utf-8") as fh:
                        data = yaml.safe_load(fh)
                    return Skill(
                        name=data.get("name", name),
                        label=data.get("label", name),
                        description=data.get("description", ""),
                        system_prompt=data.get("system_prompt", ""),
                        source=str(f),
                    )
                except Exception as e:
                    print(f"[SkillLoader] Error loading {f}: {e}")
                    return None
    return None
