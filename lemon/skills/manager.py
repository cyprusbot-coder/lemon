"""Skills system — load, install, list, remove skills.

Skill structure on disk:
  ~/.lemon/skills/<name>/
      manifest.yaml   — metadata
      skill.py        — Python handler (optional)
      SKILL.md        — human-readable description

manifest.yaml fields:
  name: str
  version: str
  description: str
  author: str
  trust: builtin | official | trusted | community
  tool_schema: dict   — optional, exposes skill as agent tool
  entry: str          — python dotted path to handler function (optional)
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Callable

import httpx
import yaml

from ..config import LEMON_DIR

SKILLS_DIR = LEMON_DIR / "skills"
BUILTIN_DIR = Path(__file__).parent / "builtin"


class SkillsManager:
    def __init__(self, hub_url: str = "") -> None:
        self.hub_url = hub_url.rstrip("/")
        self._loaded: dict[str, dict] = {}

    # ── Loading ────────────────────────────────────────────────────────────

    def load_all(self) -> dict[str, Any]:
        """Load builtin skills + user-installed skills."""
        self._loaded = {}
        self._load_from_dir(BUILTIN_DIR, trust="builtin")
        if SKILLS_DIR.exists():
            self._load_from_dir(SKILLS_DIR, trust="community")
        return self._loaded

    def _load_from_dir(self, base: Path, trust: str) -> None:
        if not base.exists():
            return
        for skill_dir in sorted(base.iterdir()):
            if not skill_dir.is_dir():
                continue
            manifest_path = skill_dir / "manifest.yaml"
            if not manifest_path.exists():
                continue
            try:
                with open(manifest_path) as f:
                    manifest = yaml.safe_load(f) or {}
                manifest.setdefault("trust", trust)
                name = manifest.get("name", skill_dir.name)
                handler = self._load_handler(skill_dir, manifest)
                if handler:
                    manifest["handler"] = handler
                self._loaded[name] = manifest
            except Exception as e:
                print(f"[lemon] Ошибка загрузки скилла {skill_dir.name}: {e}")

    def _load_handler(self, skill_dir: Path, manifest: dict) -> Callable | None:
        entry = manifest.get("entry")
        skill_py = skill_dir / "skill.py"
        if not skill_py.exists():
            return None
        spec = importlib.util.spec_from_file_location(
            f"lemon_skill_{skill_dir.name}", skill_py
        )
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        func_name = entry or "run"
        return getattr(mod, func_name, None)

    # ── Hub: install / list / info ─────────────────────────────────────────

    async def hub_list(self) -> list[dict]:
        if not self.hub_url:
            return []
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{self.hub_url}/index.yaml")
            resp.raise_for_status()
            data = yaml.safe_load(resp.text) or {}
            return data.get("skills", [])

    async def hub_install(self, name: str) -> bool:
        if not self.hub_url:
            print("Hub URL не настроен. Укажите skills_hub_url в config.yaml.")
            return False

        dest = SKILLS_DIR / name
        dest.mkdir(parents=True, exist_ok=True)

        async with httpx.AsyncClient(timeout=30) as client:
            for filename in ("manifest.yaml", "skill.py", "SKILL.md"):
                url = f"{self.hub_url}/skills/{name}/{filename}"
                try:
                    resp = await client.get(url)
                    if resp.status_code == 200:
                        (dest / filename).write_text(resp.text, encoding="utf-8")
                except Exception:
                    pass

        return (dest / "manifest.yaml").exists()

    def installed_list(self) -> list[dict]:
        result = []
        for skill_dir in sorted(SKILLS_DIR.iterdir()) if SKILLS_DIR.exists() else []:
            mf = skill_dir / "manifest.yaml"
            if mf.exists():
                with open(mf) as f:
                    result.append(yaml.safe_load(f) or {})
        return result

    def remove(self, name: str) -> bool:
        import shutil
        skill_dir = SKILLS_DIR / name
        if skill_dir.exists():
            shutil.rmtree(skill_dir)
            return True
        return False

    def get(self, name: str) -> dict | None:
        return self._loaded.get(name)
