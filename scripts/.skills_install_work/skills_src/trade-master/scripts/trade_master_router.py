#!/usr/bin/env python3
"""
trade_master_router.py — The Main Router for Trade Master

Detects user intent from natural language and routes to the appropriate
sibling skill(s). Manages the 5 workflows and project state.

Usage:
  python trade_master_router.py "I want to build a scalping bot for BTC 1m"
  python trade_master_router.py --interactive
"""
import argparse
import sys
import json
from dataclasses import asdict
from typing import Optional

# Import intent detector
from intent_detector import detect_intent, detect_trading_style, detect_asset, detect_timeframe
from project_manager import ProjectState, generate_project_id


# Sibling skill routing messages
ROUTING_MESSAGES = {
    'futures-trading-pro': "Routing to futures-trading-pro for general trading discipline, risk management, and psychology.",
    'indicator-forge': "Routing to indicator-forge to design novel indicators with mathematical derivation + Pine Script + Python.",
    'ai-trade-brain': "Routing to ai-trade-brain for ML-based predictions with calibrated probabilities and SHAP explainability.",
    'perp-scalper-pro': "Routing to perp-scalper-pro for 1m/5m scalping with 6 setups, 5 filters, and aggressive risk model.",
    'backtest-forge': "Routing to backtest-forge for full testing suite (4 test types, 5 validation methods, complete fee modeling).",
}


def route_request(user_input: str, existing_project: Optional[ProjectState] = None) -> dict:
    """Route a user request to the appropriate workflow and skills.

    Args:
        user_input: user's natural language request
        existing_project: optional existing project to resume

    Returns:
        dict with routing decision
    """
    # Detect intent
    intent = detect_intent(user_input)

    # Detect additional context
    style = detect_trading_style(user_input)
    asset = detect_asset(user_input)
    timeframe = detect_timeframe(user_input)

    # Build routing result
    result = {
        'input': user_input,
        'workflow': intent.workflow,
        'confidence': intent.confidence,
        'is_ambiguous': intent.is_ambiguous,
        'required_skills': intent.required_skills,
        'detected_keywords': intent.detected_keywords,
        'context': {
            'style': style,
            'asset': asset,
            'timeframe': timeframe,
        },
        'routing_messages': [],
        'clarifying_questions': intent.clarifying_questions,
    }

    # Generate routing messages for each required skill
    for skill in intent.required_skills:
        if skill in ROUTING_MESSAGES:
            result['routing_messages'].append({
                'skill': skill,
                'message': ROUTING_MESSAGES[skill],
            })

    # Generate workflow plan
    if not intent.is_ambiguous:
        result['workflow_plan'] = generate_workflow_plan(intent.workflow, style, asset, timeframe)

    # Handle existing project
    if existing_project:
        result['project'] = {
            'id': existing_project.project_id,
            'name': existing_project.name,
            'current_stage': existing_project.current_stage,
        }

    return result


def generate_workflow_plan(workflow: str, style: str, asset: str, timeframe: str) -> list:
    """Generate a plan for the detected workflow."""
    if workflow == 'build_bot':
        return [
            {'stage': 1, 'name': 'Requirements Gathering', 'skill': 'trade-master'},
            {'stage': 2, 'name': 'Indicator Design', 'skill': 'indicator-forge'},
            {'stage': 3, 'name': 'Strategy Design',
             'skill': 'perp-scalper-pro' if style == 'scalping' else 'futures-trading-pro'},
            {'stage': 4, 'name': 'ML Enhancement (optional)', 'skill': 'ai-trade-brain'},
            {'stage': 5, 'name': 'Testing and Validation', 'skill': 'backtest-forge'},
            {'stage': 6, 'name': 'Deployment Preparation', 'skill': 'trade-master'},
        ]
    elif workflow == 'test_bot':
        return [
            {'stage': 1, 'name': 'Receive Strategy File', 'skill': 'trade-master'},
            {'stage': 2, 'name': 'Run Full Test Suite', 'skill': 'backtest-forge'},
            {'stage': 3, 'name': 'Interpret Results', 'skill': 'trade-master'},
            {'stage': 4, 'name': 'Recommend Next Steps', 'skill': 'trade-master'},
        ]
    elif workflow == 'improve_strategy':
        return [
            {'stage': 1, 'name': 'Diagnose the Problem', 'skill': 'backtest-forge'},
            {'stage': 2, 'name': 'Identify the Fix', 'skill': 'trade-master'},
            {'stage': 3, 'name': 'Apply the Fix', 'skill': 'varies'},
            {'stage': 4, 'name': 'Re-test', 'skill': 'backtest-forge'},
        ]
    elif workflow == 'live_analysis':
        return [
            {'stage': 1, 'name': 'Determine Trading Style', 'skill': 'trade-master'},
            {'stage': 2, 'name': 'Generate Live Signals',
             'skill': 'perp-scalper-pro' if style == 'scalping' else 'futures-trading-pro'},
            {'stage': 3, 'name': 'Present Signals', 'skill': 'trade-master'},
        ]
    elif workflow == 'learning':
        return [
            {'stage': 1, 'name': 'Determine User Level', 'skill': 'trade-master'},
            {'stage': 2, 'name': 'Identify Learning Topic', 'skill': 'trade-master'},
            {'stage': 3, 'name': 'Recommend Learning Path', 'skill': 'varies'},
            {'stage': 4, 'name': 'Track Progress', 'skill': 'trade-master'},
        ]
    return []


def format_routing_result(result: dict) -> str:
    """Format the routing result for display."""
    lines = [
        "=== TRADE MASTER ROUTING ===",
        "",
        f"Input: {result['input']}",
        f"Workflow: {result['workflow']}",
        f"Confidence: {result['confidence']:.0%}",
    ]

    if result['is_ambiguous']:
        lines.append("\n⚠️  Intent is ambiguous. Clarification needed:")
        for q in result['clarifying_questions']:
            lines.append(f"  {q}")
        return "\n".join(lines)

    # Context
    ctx = result['context']
    if ctx['style'] != 'unknown':
        lines.append(f"  Style: {ctx['style']}")
    if ctx['asset'] != 'unknown':
        lines.append(f"  Asset: {ctx['asset']}")
    if ctx['timeframe'] != 'unknown':
        lines.append(f"  Timeframe: {ctx['timeframe']}")

    # Detected keywords
    if result['detected_keywords']:
        lines.append(f"\nDetected keywords: {', '.join(result['detected_keywords'])}")

    # Required skills
    lines.append(f"\nRequired Skills:")
    for skill in result['required_skills']:
        lines.append(f"  → {skill}")

    # Routing messages
    lines.append(f"\nRouting:")
    for rm in result['routing_messages']:
        lines.append(f"  [{rm['skill']}]")
        lines.append(f"  {rm['message']}")

    # Workflow plan
    if 'workflow_plan' in result:
        lines.append(f"\nWorkflow Plan:")
        for stage in result['workflow_plan']:
            lines.append(f"  Stage {stage['stage']}: {stage['name']} → {stage['skill']}")

    return "\n".join(lines)


def interactive_mode():
    """Run Trade Master in interactive mode."""
    print("=" * 60)
    print("  TRADE MASTER — Interactive Mode")
    print("  Type your request, or 'exit' to quit")
    print("=" * 60)

    current_project = None

    while True:
        print()
        user_input = input("🤖 > ").strip()

        if user_input.lower() in ['exit', 'quit', 'q']:
            print("Goodbye!")
            break

        if not user_input:
            continue

        # Check for project commands
        if user_input.lower().startswith('list projects'):
            projects = ProjectState.list_all()
            if not projects:
                print("No projects found.")
            else:
                print("\nYour Projects:")
                for p in projects:
                    print(f"  {p['project_id']}  {p['name']}  [{p['status']}]")
            continue

        if user_input.lower().startswith('resume project'):
            parts = user_input.split()
            if len(parts) >= 3:
                project_id = parts[2]
                current_project = ProjectState.load(project_id)
                if current_project:
                    print(f"\nResumed project: {current_project.name}")
                    print(current_project.summary())
                else:
                    print(f"Project not found: {project_id}")
            continue

        # Route the request
        result = route_request(user_input, current_project)

        print()
        print(format_routing_result(result))

        # If workflow detected, offer to start
        if not result['is_ambiguous'] and 'workflow_plan' in result:
            print()
            confirm = input("\nStart this workflow? (y/n): ").strip().lower()
            if confirm == 'y':
                if current_project is None:
                    project_id = generate_project_id()
                    name = f"{result['workflow']} - {result['context'].get('asset', 'unknown')}"
                    current_project = ProjectState(
                        project_id=project_id,
                        name=name,
                        type=result['workflow'],
                    )
                    current_project.save()
                    print(f"\n✓ Project created: {project_id}")
                    print(f"  Use 'resume project {project_id}' to continue later")

                print(f"\n→ Starting {result['workflow']} workflow...")
                print(f"  Stage 1: {result['workflow_plan'][0]['name']}")
                print(f"  → Route to: {result['workflow_plan'][0]['skill']}")
                print(f"\n  (In a full implementation, this would invoke the sibling skill)")


def main():
    parser = argparse.ArgumentParser(description="Trade Master Router")
    parser.add_argument('input', nargs='*', help="User's natural language request")
    parser.add_argument('--interactive', '-i', action='store_true',
                        help="Run in interactive mode")
    parser.add_argument('--json', action='store_true',
                        help="Output as JSON")
    args = parser.parse_args()

    if args.interactive:
        interactive_mode()
        return

    if not args.input:
        parser.print_help()
        sys.exit(1)

    user_input = ' '.join(args.input)
    result = route_request(user_input)

    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        print(format_routing_result(result))


if __name__ == '__main__':
    main()
