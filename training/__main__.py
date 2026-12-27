"""CLI entry: `python -m training <command> [args]`. Commands are added per module."""
import sys

COMMANDS: dict[str, str] = {
    "config": "training.config",
    "dashboard": "training.dashboard",
    "decoupling": "training.decoupling",
    "garmin": "training.garmin",
    "import": "training.fitimport",
    "insights": "training.insights",
    "lint": "training.lint",
    "pace": "training.pace",
    "plangate": "training.plangate",
    "race": "training.race",
    "readiness": "training.readiness",
    "report": "training.report",
    "route": "training.route",
    "rules": "training.rules",
    "schedule": "training.schedule.cli",
    "session": "training.session",
    "statuslog": "training.statuslog",
    "verify": "training.verify",
    "view": "training.view",
    "weekend": "training.weekend",
    "workout": "training.workout_fit",
    "zones": "training.zones",
}


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in COMMANDS:
        print(f"usage: training <{'|'.join(sorted(COMMANDS)) or 'command'}> ...", file=sys.stderr)
        return 2
    mod = __import__(COMMANDS[argv[0]], fromlist=["main"])
    return mod.main(argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
