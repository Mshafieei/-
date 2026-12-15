#!/usr/bin/env python3
"""
project_manager.py — Project State Manager for Trade Master

Save, load, list, and delete projects. Each project tracks:
  - id, name, type (workflow)
  - current_stage, stages_completed
  - requirements, artifacts, history
  - created_at, updated_at

Usage:
  python project_manager.py --action save --name "BTC Bot" --type build_bot
  python project_manager.py --action list
  python project_manager.py --action load --id proj_2024_001
  python project_manager.py --action delete --id proj_2024_001
"""
import argparse
import os
import json
import sys
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import List, Optional, Dict


PROJECTS_DIR = os.path.expanduser('./projects')


@dataclass
class ProjectState:
    """Project state for Trade Master workflows."""
    project_id: str
    name: str
    type: str  # 'build_bot', 'test_bot', 'improve_strategy', 'live_analysis', 'learning'
    created_at: str = ""
    updated_at: str = ""
    status: str = "in_progress"
    current_stage: int = 1
    stages_completed: List[int] = field(default_factory=list)
    requirements: Dict = field(default_factory=dict)
    artifacts: Dict = field(default_factory=dict)
    history: List[Dict] = field(default_factory=list)

    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        if not self.updated_at:
            self.updated_at = self.created_at

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> 'ProjectState':
        return cls(**data)

    def save(self, directory: str = PROJECTS_DIR):
        """Save project state to disk."""
        os.makedirs(directory, exist_ok=True)
        self.updated_at = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        filepath = os.path.join(directory, f"{self.project_id}.json")
        with open(filepath, 'w') as f:
            json.dump(self.to_dict(), f, indent=2)
        return filepath

    @classmethod
    def load(cls, project_id: str, directory: str = PROJECTS_DIR) -> Optional['ProjectState']:
        """Load a project from disk."""
        filepath = os.path.join(directory, f"{project_id}.json")
        if not os.path.exists(filepath):
            return None
        with open(filepath, 'r') as f:
            data = json.load(f)
        return cls.from_dict(data)

    @staticmethod
    def list_all(directory: str = PROJECTS_DIR) -> List[dict]:
        """List all saved projects."""
        if not os.path.exists(directory):
            return []
        projects = []
        for filename in os.listdir(directory):
            if filename.endswith('.json'):
                filepath = os.path.join(directory, filename)
                with open(filepath, 'r') as f:
                    data = json.load(f)
                projects.append({
                    'project_id': data['project_id'],
                    'name': data['name'],
                    'type': data['type'],
                    'status': data['status'],
                    'updated_at': data['updated_at'],
                    'current_stage': data.get('current_stage', 0),
                })
        return projects

    @staticmethod
    def delete(project_id: str, directory: str = PROJECTS_DIR) -> bool:
        """Delete a project."""
        filepath = os.path.join(directory, f"{project_id}.json")
        if os.path.exists(filepath):
            os.remove(filepath)
            return True
        return False

    def complete_stage(self, stage: int, action: str = "", skill_used: str = ""):
        """Mark a stage as complete and auto-save."""
        if stage not in self.stages_completed:
            self.stages_completed.append(stage)
        self.current_stage = stage + 1
        self.history.append({
            'timestamp': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            'stage': stage,
            'action': action or f'Stage {stage} completed',
            'skill_used': skill_used,
        })
        self.save()

    def add_artifact(self, key: str, artifact: dict):
        """Add an artifact to the project."""
        self.artifacts[key] = artifact
        self.save()

    def summary(self) -> str:
        """Generate a project summary."""
        lines = [
            f"Project: {self.name} ({self.project_id})",
            f"Type: {self.type}",
            f"Status: {self.status} (Stage {self.current_stage})",
            f"Created: {self.created_at}",
            f"Updated: {self.updated_at}",
            "",
            f"Stages Completed: {len(self.stages_completed)}",
        ]
        if self.requirements:
            lines.append("\nRequirements:")
            for k, v in self.requirements.items():
                lines.append(f"  {k}: {v}")
        if self.artifacts:
            lines.append(f"\nArtifacts: {len(self.artifacts)}")
            for key, art in self.artifacts.items():
                lines.append(f"  {key}: {art}")
        return "\n".join(lines)


def generate_project_id() -> str:
    """Generate a unique project ID."""
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    return f"proj_{timestamp}"


def main():
    parser = argparse.ArgumentParser(description="Trade Master Project Manager")
    parser.add_argument('--action', type=str, required=True,
                        choices=['save', 'load', 'list', 'delete'],
                        help='Action to perform')
    parser.add_argument('--id', type=str, default=None,
                        help='Project ID (for load/delete)')
    parser.add_argument('--name', type=str, default='Untitled Project',
                        help='Project name (for save)')
    parser.add_argument('--type', type=str, default='build_bot',
                        choices=['build_bot', 'test_bot', 'improve_strategy',
                                 'live_analysis', 'learning'],
                        help='Workflow type (for save)')
    parser.add_argument('--dir', type=str, default=PROJECTS_DIR,
                        help='Projects directory')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()

    if args.action == 'save':
        project = ProjectState(
            project_id=generate_project_id(),
            name=args.name,
            type=args.type,
        )
        filepath = project.save(args.dir)

        if args.json:
            print(json.dumps(project.to_dict(), indent=2))
        else:
            print(f"Project saved: {filepath}")
            print(f"  ID: {project.project_id}")
            print(f"  Name: {project.name}")
            print(f"  Type: {project.type}")

    elif args.action == 'load':
        if not args.id:
            print("ERROR: --id required for load", file=sys.stderr)
            sys.exit(1)

        project = ProjectState.load(args.id, args.dir)

        if project is None:
            print(f"ERROR: Project not found: {args.id}", file=sys.stderr)
            sys.exit(1)

        if args.json:
            print(json.dumps(project.to_dict(), indent=2))
        else:
            print(project.summary())

    elif args.action == 'list':
        projects = ProjectState.list_all(args.dir)

        if args.json:
            print(json.dumps(projects, indent=2))
        else:
            if not projects:
                print("No projects found.")
            else:
                print("\n=== YOUR PROJECTS ===\n")
                for p in projects:
                    print(f"  {p['project_id']}  {p['name']:30s}  "
                          f"[{p['status']}, Stage {p['current_stage']}]  "
                          f"({p['type']})")
                print(f"\nTotal: {len(projects)} projects")

    elif args.action == 'delete':
        if not args.id:
            print("ERROR: --id required for delete", file=sys.stderr)
            sys.exit(1)

        if ProjectState.delete(args.id, args.dir):
            print(f"Project deleted: {args.id}")
        else:
            print(f"ERROR: Project not found: {args.id}", file=sys.stderr)
            sys.exit(1)


if __name__ == '__main__':
    main()
