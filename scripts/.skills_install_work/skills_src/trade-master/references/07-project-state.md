# 07 — Project State Management

This file covers how Trade Master saves and restores project state across sessions. This allows users to start a project, close the conversation, and resume later without losing progress.

## Table of Contents

1. Why Project State Matters
2. The Project State Schema
3. Save and Load Operations
4. Project Lifecycle
5. Multi-Project Management
6. Python Implementation

---

## 1. Why Project State Matters

Without project state:
- User starts building a bot
- Conversation ends (timeout, browser close, etc.)
- User returns and must start over

With project state:
- User starts building a bot
- Conversation ends
- User returns: "Continue my BTC scalping bot project"
- Trade Master loads the state and resumes from where it left off

This is essential for multi-stage workflows like Build Bot, which may take hours across multiple sessions.

---

## 2. The Project State Schema

```json
{
  "project_id": "proj_2024_001",
  "name": "BTC Scalping Bot",
  "type": "build_bot",
  "created_at": "2024-09-19T10:00:00Z",
  "updated_at": "2024-09-19T11:30:00Z",
  "status": "in_progress",
  "current_stage": 3,
  "stages_completed": [1, 2],
  "requirements": {
    "asset": "BTCUSDT",
    "exchange": "binance",
    "timeframe": "1m",
    "style": "scalping",
    "risk_tolerance": "aggressive",
    "capital": 50000,
    "max_daily_dd": 5,
    "use_ml": true
  },
  "artifacts": {
    "indicators": [
      {"name": "LSI", "path": "./artifacts/lsi.py"},
      {"name": "OBQS", "path": "./artifacts/obqs.py"},
      {"name": "DDD", "path": "./artifacts/ddd.py"}
    ],
    "strategy": {"path": "./artifacts/strategy.py"},
    "ml_model": {"path": "./artifacts/model.pkl"},
    "test_results": {"path": "./test_results/report.json"}
  },
  "history": [
    {
      "timestamp": "2024-09-19T10:00:00Z",
      "stage": 1,
      "action": "Requirements gathered",
      "skill_used": "trade-master"
    },
    {
      "timestamp": "2024-09-19T10:30:00Z",
      "stage": 2,
      "action": "Indicators designed (LSI, OBQS, DDD)",
      "skill_used": "indicator-forge"
    }
  ]
}
```

### Field descriptions

| Field | Type | Description |
|---|---|---|
| `project_id` | string | Unique identifier (auto-generated) |
| `name` | string | Human-readable name |
| `type` | string | Workflow type (build_bot, test_bot, etc.) |
| `created_at` | ISO timestamp | When the project was created |
| `updated_at` | ISO timestamp | Last update time |
| `status` | string | in_progress, completed, paused, failed |
| `current_stage` | int | Which stage the user is on |
| `stages_completed` | list[int] | Which stages are done |
| `requirements` | dict | User's requirements (for build_bot) |
| `artifacts` | dict | File paths produced |
| `history` | list | Log of actions taken |

---

## 3. Save and Load Operations

### Save

```python
def save_project(state: ProjectState, directory: str = './projects'):
    """Save project state to disk."""
    import os
    import json
    
    os.makedirs(directory, exist_ok=True)
    
    filepath = os.path.join(directory, f"{state.project_id}.json")
    
    with open(filepath, 'w') as f:
        json.dump(state.to_dict(), f, indent=2)
    
    print(f"Project saved: {filepath}")
```

### Load

```python
def load_project(project_id: str, directory: str = './projects') -> ProjectState:
    """Load a project from disk."""
    import os
    import json
    
    filepath = os.path.join(directory, f"{project_id}.json")
    
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Project not found: {project_id}")
    
    with open(filepath, 'r') as f:
        data = json.load(f)
    
    return ProjectState.from_dict(data)
```

### List

```python
def list_projects(directory: str = './projects') -> list:
    """List all saved projects."""
    import os
    import json
    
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
```

### Delete

```python
def delete_project(project_id: str, directory: str = './projects') -> bool:
    """Delete a project."""
    import os
    
    filepath = os.path.join(directory, f"{project_id}.json")
    
    if os.path.exists(filepath):
        os.remove(filepath)
        print(f"Project deleted: {project_id}")
        return True
    
    return False
```

---

## 4. Project Lifecycle

### States

```
created → in_progress → completed
                ↓
              paused → in_progress (resumed)
                ↓
              failed (abandoned)
```

### Transitions

- `created → in_progress`: User starts the workflow
- `in_progress → paused`: User explicitly pauses or session ends
- `paused → in_progress`: User resumes
- `in_progress → completed`: All stages done
- `in_progress → failed`: User abandons or critical error

### Auto-save

Trade Master auto-saves after each stage completion:

```python
def complete_stage(self, stage: int):
    """Mark a stage as complete and auto-save."""
    if stage not in self.stages_completed:
        self.stages_completed.append(stage)
    
    self.current_stage = stage + 1
    self.updated_at = datetime.utcnow().isoformat() + 'Z'
    
    # Add to history
    self.history.append({
        'timestamp': self.updated_at,
        'stage': stage,
        'action': f'Stage {stage} completed',
    })
    
    # Auto-save
    self.save()
```

---

## 5. Multi-Project Management

### Listing projects

```
=== YOUR PROJECTS ===

Active:
  proj_2024_001  BTC Scalping Bot     [in_progress, Stage 3/6]
  proj_2024_002  ETH Swing Strategy   [in_progress, Stage 2/4]

Completed:
  proj_2024_000  BTC Trend Following  [completed, 2024-09-15]

Paused:
  proj_2023_045  SOL Scalping Bot     [paused, 2024-12-20]

Commands:
  - Resume: "Continue project proj_2024_001"
  - Delete: "Delete project proj_2023_045"
  - List: "List my projects"
```

### Resuming a project

```
User: "Continue project proj_2024_001"

Trade Master:
1. Load project state
2. Present summary:

=== RESUMING PROJECT ===

Project: BTC Scalping Bot (proj_2024_001)
Type: Build Bot
Status: In Progress (Stage 3/6)

Stages Completed:
  ✓ Stage 1: Requirements Gathering
  ✓ Stage 2: Indicator Design (3 indicators: LSI, OBQS, DDD)

Current Stage:
  → Stage 3: Strategy Design (perp-scalper-pro)

Ready to continue from Stage 3? (y/n)
```

---

## 6. Python Implementation

```python
import os
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import List, Optional, Dict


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
    
    def save(self, directory: str = './projects'):
        """Save project state to disk."""
        os.makedirs(directory, exist_ok=True)
        
        self.updated_at = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        
        filepath = os.path.join(directory, f"{self.project_id}.json")
        
        with open(filepath, 'w') as f:
            json.dump(self.to_dict(), f, indent=2)
    
    @classmethod
    def load(cls, project_id: str, directory: str = './projects') -> Optional['ProjectState']:
        """Load a project from disk."""
        filepath = os.path.join(directory, f"{project_id}.json")
        
        if not os.path.exists(filepath):
            return None
        
        with open(filepath, 'r') as f:
            data = json.load(f)
        
        return cls.from_dict(data)
    
    @staticmethod
    def list_all(directory: str = './projects') -> List[dict]:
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
    def delete(project_id: str, directory: str = './projects') -> bool:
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
```

---

## Final notes

Project state management is what makes Trade Master practical for multi-session workflows. Users can start a project, leave, and come back without losing progress. The state is saved as JSON, making it portable and debuggable.

The next file (`references/08-sibling-skill-registry.md`) provides detailed information about each of the 5 sibling skills.
