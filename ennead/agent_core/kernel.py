"""Manifest-driven skill discovery and loading (Python standard library only)."""
from __future__ import annotations
import importlib
import importlib.util
import json
import re
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

class SkillLoadError(RuntimeError):
    """Invalid or unloadable skill package."""

@dataclass
class SkillDescriptor:
    """Fallback Python object for a manifest-only skill."""
    name: str
    version: str
    skill_type: str
    skill_dir: Path
    manifest: dict[str, Any]
    skill_md_path: Path

class AgentKernel:
    """Find skill packages under a directory and expose them by manifest name.

    A package may declare `module` and `class` in manifest.json. Without these,
    a SkillDescriptor is returned so documentation-only skills remain discoverable.
    """
    def __init__(self, skills_dir: str | Path):
        self.skills_dir = Path(skills_dir).expanduser().resolve()
        self.skills: dict[str, Any] = {}
        self.errors: list[dict[str, str]] = []

    def scan(self, *, strict: bool = False) -> dict[str, Any]:
        self.skills.clear()
        self.errors.clear()
        if not self.skills_dir.is_dir():
            raise SkillLoadError(f"Skills directory does not exist: {self.skills_dir}")
        for manifest_path in sorted(self.skills_dir.rglob('manifest.json')):
            if any(part.startswith('.') or part == '__pycache__' for part in manifest_path.relative_to(self.skills_dir).parts):
                continue
            try:
                skill = self._load_manifest(manifest_path)
                if skill.name in self.skills:
                    raise SkillLoadError(f"Duplicate skill name: {skill.name}")
                self.skills[skill.name] = skill
            except Exception as exc:
                item = {'path': str(manifest_path), 'error': f'{type(exc).__name__}: {exc}'}
                self.errors.append(item)
                if strict:
                    raise SkillLoadError(item['error']) from exc
        return dict(self.skills)

    def _load_manifest(self, manifest_path: Path) -> Any:
        skill_dir = manifest_path.parent.resolve()
        if not skill_dir.is_relative_to(self.skills_dir):
            raise SkillLoadError('Manifest resolves outside skills directory')
        try:
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError) as exc:
            raise SkillLoadError(f'Cannot read valid manifest JSON: {exc}') from exc
        if not isinstance(manifest, dict):
            raise SkillLoadError('Manifest root must be a JSON object')
        name = manifest.get('name')
        if not isinstance(name, str) or not re.fullmatch(r'[a-zA-Z0-9_-]+', name):
            raise SkillLoadError('Manifest requires a valid name')
        version = manifest.get('version', '0.0.0')
        skill_type = manifest.get('type', 'general')
        if not isinstance(version, str) or not isinstance(skill_type, str):
            raise SkillLoadError('Manifest version and type must be strings')
        md_path = skill_dir / str(manifest.get('skill_md', 'SKILL.md'))
        if not md_path.is_file() or not md_path.resolve().is_relative_to(skill_dir):
            raise SkillLoadError('SKILL.md is missing or resolves outside skill directory')
        module_rel = manifest.get('module')
        class_name = manifest.get('class')
        if module_rel is None:
            return SkillDescriptor(name, version, skill_type, skill_dir, manifest, md_path)
        if not isinstance(module_rel, str) or not isinstance(class_name, str) or not class_name:
            raise SkillLoadError('A module entry requires a non-empty class entry')
        module_path = (skill_dir / module_rel).resolve()
        if not module_path.is_file() or not module_path.is_relative_to(skill_dir):
            raise SkillLoadError('Skill module is missing or resolves outside skill directory')
        package_name = f'_agent_skill_{re.sub("[^a-zA-Z0-9_]", "_", name)}_{uuid.uuid4().hex[:8]}'
        init_path = skill_dir / '__init__.py'
        if init_path.exists():
            spec = importlib.util.spec_from_file_location(package_name, init_path,
                submodule_search_locations=[str(skill_dir)])
        else:
            spec = importlib.util.spec_from_file_location(package_name, module_path)
        if spec is None or spec.loader is None:
            raise SkillLoadError(f'Cannot create import spec for {module_path}')
        module = importlib.util.module_from_spec(spec)
        sys.modules[package_name] = module
        try:
            spec.loader.exec_module(module)
            if init_path.exists() and module_path != init_path:
                relative = module_path.relative_to(skill_dir).with_suffix('')
                submodule = package_name + '.' + '.'.join(relative.parts)
                module = importlib.import_module(submodule)
            cls = getattr(module, class_name)
            try:
                return cls(skill_dir=skill_dir, manifest=manifest)
            except TypeError:
                return cls()
        except Exception:
            # Avoid leaving a half-imported top-level package behind.
            for key in [k for k in sys.modules if k == package_name or k.startswith(package_name + '.')]:
                sys.modules.pop(key, None)
            raise

    def get_skill(self, name: str) -> Any:
        try:
            return self.skills[name]
        except KeyError as exc:
            raise KeyError(f"Unknown skill {name!r}; call scan() first") from exc
