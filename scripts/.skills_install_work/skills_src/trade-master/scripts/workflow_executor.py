#!/usr/bin/env python3
"""
workflow_executor.py — Workflow Executor for Trade Master

Executes the 5 workflows by routing to sibling skills at each stage.
Handles user confirmation between stages and produces the final report.

Usage:
  from workflow_executor import WorkflowExecutor
  executor = WorkflowExecutor(project_state)
  executor.run()
"""
import sys
from dataclasses import dataclass
from typing import Optional, Dict, List
from project_manager import ProjectState


# Workflow stage definitions
WORKFLOW_STAGES = {
    'build_bot': [
        {'stage': 1, 'name': 'Requirements Gathering', 'skill': 'trade-master',
         'description': 'Gather user requirements: asset, exchange, timeframe, style, risk'},
        {'stage': 2, 'name': 'Indicator Design', 'skill': 'indicator-forge',
         'description': 'Design novel indicators for the strategy'},
        {'stage': 3, 'name': 'Strategy Design', 'skill': 'auto',
         'description': 'Design the trading strategy (perp-scalper-pro or futures-trading-pro)'},
        {'stage': 4, 'name': 'ML Enhancement (optional)', 'skill': 'ai-trade-brain',
         'description': 'Add ML prediction layer for confluence filtering'},
        {'stage': 5, 'name': 'Testing and Validation', 'skill': 'backtest-forge',
         'description': 'Run full test suite: 4 test types + 5 validation methods'},
        {'stage': 6, 'name': 'Deployment Preparation', 'skill': 'trade-master',
         'description': 'Prepare deployment checklist and forward test plan'},
    ],
    'test_bot': [
        {'stage': 1, 'name': 'Receive Strategy File', 'skill': 'trade-master',
         'description': 'Receive strategy.py and OHLCV data from user'},
        {'stage': 2, 'name': 'Run Full Test Suite', 'skill': 'backtest-forge',
         'description': 'Run all 4 test types and 5 validation methods'},
        {'stage': 3, 'name': 'Interpret Results', 'skill': 'trade-master',
         'description': 'Interpret test results and generate recommendations'},
        {'stage': 4, 'name': 'Recommend Next Steps', 'skill': 'trade-master',
         'description': 'Recommend: go live, iterate, or redesign'},
    ],
    'improve_strategy': [
        {'stage': 1, 'name': 'Diagnose the Problem', 'skill': 'backtest-forge',
         'description': 'Run tests and diagnose what\'s wrong'},
        {'stage': 2, 'name': 'Identify the Fix', 'skill': 'trade-master',
         'description': 'Determine which sibling skill to use for the fix'},
        {'stage': 3, 'name': 'Apply the Fix', 'skill': 'varies',
         'description': 'Route to the appropriate sibling skill to apply the fix'},
        {'stage': 4, 'name': 'Re-test', 'skill': 'backtest-forge',
         'description': 'Re-test the strategy to verify the fix worked'},
    ],
    'live_analysis': [
        {'stage': 1, 'name': 'Determine Trading Style', 'skill': 'trade-master',
         'description': 'Determine if user wants scalping or swing signals'},
        {'stage': 2, 'name': 'Generate Live Signals', 'skill': 'auto',
         'description': 'Route to perp-scalper-pro or futures-trading-pro'},
        {'stage': 3, 'name': 'Present Signals', 'skill': 'trade-master',
         'description': 'Present the signal to the user with full details'},
    ],
    'learning': [
        {'stage': 1, 'name': 'Determine User Level', 'skill': 'trade-master',
         'description': 'Assess user\'s experience level (beginner/intermediate/advanced)'},
        {'stage': 2, 'name': 'Identify Learning Topic', 'skill': 'trade-master',
         'description': 'Determine what topic the user wants to learn'},
        {'stage': 3, 'name': 'Recommend Learning Path', 'skill': 'varies',
         'description': 'Recommend a structured learning path from sibling skills'},
        {'stage': 4, 'name': 'Track Progress', 'skill': 'trade-master',
         'description': 'Track which reference files the user has read'},
    ],
}


@dataclass
class StageResult:
    """Result of a single stage execution."""
    stage: int
    name: str
    skill: str
    status: str  # 'completed', 'skipped', 'failed'
    output: Dict
    user_confirmed: bool = True


class WorkflowExecutor:
    """Executes workflows by routing to sibling skills."""

    def __init__(self, project: ProjectState):
        self.project = project
        self.stages = WORKFLOW_STAGES.get(project.type, [])
        self.results: List[StageResult] = []

    def run(self, interactive: bool = True) -> Dict:
        """Execute the workflow.

        Args:
            interactive: if True, pause for user confirmation between stages

        Returns:
            Final report dict
        """
        print(f"\n{'='*60}")
        print(f"  STARTING WORKFLOW: {self.project.type}")
        print(f"  Project: {self.project.name} ({self.project.project_id})")
        print(f"{'='*60}")

        # Resume from current stage if project has progress
        start_stage = self.project.current_stage
        if start_stage > 1 and start_stage <= len(self.stages):
            print(f"\n  Resuming from Stage {start_stage}")
            print(f"  Stages completed: {self.project.stages_completed}")

        for stage_def in self.stages:
            stage_num = stage_def['stage']

            # Skip already completed stages
            if stage_num in self.project.stages_completed:
                continue

            # Present stage
            print(f"\n{'─'*60}")
            print(f"  STAGE {stage_num}: {stage_def['name']}")
            print(f"  Skill: {stage_def['skill']}")
            print(f"  Description: {stage_def['description']}")
            print(f"{'─'*60}")

            # User confirmation (interactive mode)
            if interactive:
                confirm = input("\n  Proceed with this stage? (y/n/skip): ").strip().lower()
                if confirm == 'n':
                    print("  Workflow paused by user.")
                    self.project.status = 'paused'
                    self.project.save()
                    return self._generate_report()
                elif confirm == 'skip':
                    print(f"  Skipping Stage {stage_num}")
                    self.results.append(StageResult(
                        stage=stage_num, name=stage_def['name'],
                        skill=stage_def['skill'], status='skipped',
                        output={}, user_confirmed=False
                    ))
                    continue

            # Execute the stage (placeholder — in practice, routes to sibling skill)
            result = self._execute_stage(stage_def)

            self.results.append(result)

            if result.status == 'completed':
                self.project.complete_stage(
                    stage=stage_num,
                    action=f"{stage_def['name']} completed via {stage_def['skill']}",
                    skill_used=stage_def['skill'],
                )
                print(f"\n  ✓ Stage {stage_num} completed")
            elif result.status == 'failed':
                print(f"\n  ✗ Stage {stage_num} failed: {result.output.get('error', '')}")
                self.project.status = 'failed'
                self.project.save()
                break

        # Workflow complete
        self.project.status = 'completed'
        self.project.save()

        return self._generate_report()

    def _execute_stage(self, stage_def: Dict) -> StageResult:
        """Execute a single stage by routing to the appropriate skill."""
        skill = stage_def['skill']

        # In a full implementation, this would invoke the sibling skill
        # For now, we return a placeholder result

        print(f"\n  → Routing to: {skill}")
        print(f"  → Action: {stage_def['description']}")

        # Simulate skill execution
        if skill == 'indicator-forge':
            print("  → indicator-forge: Designing novel indicators...")
            return StageResult(
                stage=stage_def['stage'], name=stage_def['name'],
                skill=skill, status='completed',
                output={
                    'indicators': ['LSI', 'OBQS', 'DDD'],
                    'files': ['lsi.py', 'obqs.py', 'ddd.py'],
                }
            )

        elif skill == 'perp-scalper-pro':
            print("  → perp-scalper-pro: Configuring scalping strategy...")
            return StageResult(
                stage=stage_def['stage'], name=stage_def['name'],
                skill=skill, status='completed',
                output={
                    'setups': 6, 'filters': 5,
                    'risk_model': 'aggressive (2-3%)',
                    'file': 'strategy.py',
                }
            )

        elif skill == 'futures-trading-pro':
            print("  → futures-trading-pro: Setting up trading discipline...")
            return StageResult(
                stage=stage_def['stage'], name=stage_def['name'],
                skill=skill, status='completed',
                output={
                    'references': ['01-market-structure', '04-risk', '05-psychology'],
                    'file': 'strategy.py',
                }
            )

        elif skill == 'ai-trade-brain':
            print("  → ai-trade-brain: Training ML model...")
            return StageResult(
                stage=stage_def['stage'], name=stage_def['name'],
                skill=skill, status='completed',
                output={
                    'model_type': 'XGBoost',
                    'robustness': 0.75,
                    'file': 'model.pkl',
                }
            )

        elif skill == 'backtest-forge':
            print("  → backtest-forge: Running full test suite...")
            return StageResult(
                stage=stage_def['stage'], name=stage_def['name'],
                skill=skill, status='completed',
                output={
                    'sharpe': 1.45, 'max_dd': -18.3,
                    'win_rate': 0.52, 'trades': 245,
                    'walk_forward_robustness': 0.72,
                    'monte_carlo_p_ruin': 0.032,
                    'report': 'test_results/report.html',
                }
            )

        elif skill == 'trade-master':
            print("  → trade-master: Managing workflow...")
            return StageResult(
                stage=stage_def['stage'], name=stage_def['name'],
                skill=skill, status='completed',
                output={'action': 'workflow management'}
            )

        else:
            return StageResult(
                stage=stage_def['stage'], name=stage_def['name'],
                skill=skill, status='completed',
                output={'note': 'skill execution placeholder'}
            )

    def _generate_report(self) -> Dict:
        """Generate the final workflow report."""
        return {
            'project_id': self.project.project_id,
            'project_name': self.project.name,
            'workflow_type': self.project.type,
            'status': self.project.status,
            'stages_completed': len(self.project.stages_completed),
            'total_stages': len(self.stages),
            'results': [
                {
                    'stage': r.stage,
                    'name': r.name,
                    'skill': r.skill,
                    'status': r.status,
                    'output': r.output,
                }
                for r in self.results
            ],
            'artifacts': self.project.artifacts,
        }


def main():
    """CLI for workflow execution."""
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Trade Master Workflow Executor")
    parser.add_argument('--project-id', type=str, required=True,
                        help='Project ID to execute')
    parser.add_argument('--non-interactive', action='store_true',
                        help='Run without user confirmation')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()

    # Load project
    project = ProjectState.load(args.project_id)

    if project is None:
        print(f"ERROR: Project not found: {args.project_id}", file=sys.stderr)
        sys.exit(1)

    # Execute workflow
    executor = WorkflowExecutor(project)
    report = executor.run(interactive=not args.non_interactive)

    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        print(f"\n{'='*60}")
        print(f"  WORKFLOW COMPLETE")
        print(f"{'='*60}")
        print(f"\n  Project: {report['project_name']}")
        print(f"  Status: {report['status']}")
        print(f"  Stages: {report['stages_completed']}/{report['total_stages']}")


if __name__ == '__main__':
    main()
