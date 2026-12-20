"""Discover agent skills and reveal their instructions only when selected."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re


SKILLS_DIR = Path(__file__).resolve().parents[1] / "skills"


@dataclass(frozen=True)
class AgentSkill:
    name: str
    description: str
    path: Path

    def instructions(self) -> str:
        return self.path.read_text(encoding="utf-8").split("---", 2)[2].strip()


def discover_skills(directory: Path = SKILLS_DIR) -> dict[str, AgentSkill]:
    skills: dict[str, AgentSkill] = {}
    for path in sorted(directory.glob("*/SKILL.md")):
        parts = path.read_text(encoding="utf-8").split("---", 2)
        if len(parts) != 3 or parts[0].strip():
            raise ValueError(f"Invalid skill front matter: {path}")
        metadata = dict(line.split(":", 1) for line in parts[1].strip().splitlines() if ":" in line)
        name = metadata.get("name", "").strip()
        description = metadata.get("description", "").strip()
        if not name or not description or name != path.parent.name or not parts[2].strip():
            raise ValueError(f"Invalid skill definition: {path}")
        skills[name] = AgentSkill(name, description, path)
    return skills


MONTHS = {
    "января": 1, "февраля": 2, "марта": 3, "апреля": 4, "мая": 5, "июня": 6,
    "июля": 7, "августа": 8, "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12,
}


def course_catalog_for_skill(path: Path, today: date | None = None) -> str:
    """Keep the facts needed for recommendations within the model token budget."""
    sections = re.split(r"(?=^## )", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
    summaries = []
    current_day = today or date.today()
    for section in sections:
        if not section.startswith("## ") or section.startswith("## Как устроены курсы"):
            continue
        lines = section.splitlines()
        facts = [
            line for line in lines[1:]
            if line.startswith(("- Старт:", "- Цена:", "- Для кого:", "- Нужно заранее:", "- Программа:", "- Нужна"))
        ]
        start = re.search(r"^- Старт: (\d{1,2}) ([а-я]+) (\d{4})", section, flags=re.MULTILINE)
        if start and date(int(start[3]), MONTHS[start[2]], int(start[1])) < current_day:
            continue
        summaries.append("\n".join([lines[0], *facts]))
    return "\n\n".join(summaries)
