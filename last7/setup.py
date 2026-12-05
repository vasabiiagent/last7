"""Project-local setup and removal using the existing Claude integration."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import git, guard, ui
from .handoff import clean

PROFILES = {
    "smart-guard": "Advisories, observation, local reports and optional recovery thresholds.",
    "monitor-only": "Usage and operation observation without advisory messages or automatic checkpoints.",
    "continuity-only": "Manual handoffs and checkpoints without project Claude integration.",
}


def project(path: Path) -> Path:
    top = git.run(path, "rev-parse", "--show-toplevel")
    return Path(top.strip()).resolve() if top else path


def claude_check() -> None:
    exe, version = guard.claude_version()
    if not exe:
        print(ui.status("warn", "Claude Code unavailable on PATH. Integration will be inactive."))
    elif not version or version < guard.MIN_TESTED:
        print(ui.status("warn", "Claude Code compatibility unverified. Some readings may be unavailable."))
    else:
        print(ui.status("ok", "Claude Code " + ".".join(map(str, version))))


def launcher_ready(root: Path) -> bool:
    try:
        result = subprocess.run([sys.executable, "-I", "-m", "last7", "--version"],
                                cwd=root, capture_output=True, timeout=5)
        return result.returncode == 0 and result.stdout.strip() == f"LAST7 v{ui.__version__}".encode()
    except (OSError, subprocess.TimeoutExpired):
        return False


def remove_integration(a, root: Path, confirm, *, continuity: bool = False) -> int:
    plan = guard.plan_uninstall(root)
    entries, messages = plan
    print("Planned changes")
    for level, message in messages:
        print(ui.status(level, message))
    if not entries:
        print("No project integration entries to remove.")
    else:
        print("Local checkpoints, reports and runtime records are kept.")
        if not a.dry_run:
            if not (a.yes or confirm("Apply this change?")):
                print("Run with --yes to apply non-interactively.")
                return 5
            guard.uninstall(root, plan=plan)
            if guard.plan_uninstall(root)[0]:
                raise ValueError("could not verify removal of project integration")
            print(ui.status("ok", "Project integration removed and verified."))
    if guard.configuration(root)["hooks"]:
        # On dry runs, the displayed settings still include the pending removals.
        if not a.dry_run:
            print(ui.status("warn", "LAST7 hooks still exist in settings outside the removal plan."))
    if continuity:
        print("Next: last7 checkpoint")
    else:
        print("Package removal: pipx uninstall last7 (or python -m pip uninstall last7 in its environment)")
    return 0


def initialize(a, root: Path, confirm) -> int:
    interactive = ui.terminal_enabled()
    width = max(1, shutil.get_terminal_size((80, 24)).columns - 1)
    project_line = "Project  " + clean(str(root), 200)
    if interactive:
        print(ui.heading("Project setup", width) + "\n")
        print(ui.wrap([project_line, "Configure local Claude Code observation for this project."], width))
    else:
        print(ui.banner(), end="")
        print(project_line)
        print("LAST7 observes Claude Code locally, flags repeated work, and records verified "
              "objectives. It also creates handoffs and checkpoints for your next session.")
    print(ui.status("ok", f"Python {sys.version.split()[0]}"))
    claude_check()
    if interactive:
        if a.profile is None and not a.yes:
            print("\n" + ui.panel_grid([("Choose a profile", [
                "smart-guard       Watch usage and see repeat advisories (default)",
                "monitor-only      Watch usage silently",
                "continuity-only   Save checkpoints and handoffs manually",
            ])], width))
    else:
        for profile, description in PROFILES.items():
            print(f"  {profile.upper().replace('-', ' ')}  {description}")
    profile = a.profile
    if profile is None and not a.yes and sys.stdin.isatty():
        profile = input("Profile [smart-guard]: ").strip().lower() or "smart-guard"
    profile = profile or "smart-guard"
    if profile not in PROFILES:
        raise ValueError("choose smart-guard, monitor-only, or continuity-only")
    print(f"Selected  {profile.upper().replace('-', ' ')}")
    if a.checkpoint_at is not None and (profile != "smart-guard" or not 0 < a.checkpoint_at <= 100):
        raise ValueError("--checkpoint-at requires smart-guard and a threshold above 0 and at most 100")
    if profile == "continuity-only":
        return remove_integration(a, root, confirm, continuity=True)
    ready = launcher_ready(root)
    if not ready:
        print(ui.status("warn", "Hook launcher cannot import this version from a clean shell. Install LAST7 first."))
    plan = guard.plan_install(root, checkpoint_at=a.checkpoint_at,
                              observe_only=profile == "monitor-only", setup=True)
    for level, message in plan["notes"]:
        print(ui.status(level, message))
    print("Planned changes to .claude/settings.local.json")
    print("  Configure five tool and session hooks with the absolute Python launcher.")
    if plan["action"] != "skip-conflict":
        print("  Configure the LAST7 statusline."
              + (f" Create a recovery checkpoint at {a.checkpoint_at:g}% utilization of a quota window."
                 if a.checkpoint_at is not None else ""))
    if guard.diff_text(plan, root) and not a.dry_run:
        if not (a.yes or confirm("Apply this change?")):
            print("Run with --yes to apply non-interactively.")
            return 5
        if not ready:
            raise ValueError("install LAST7 in this Python environment before applying setup")
        guard.apply_install(root, plan)
    if a.dry_run:
        print("Preview only.")
    else:
        if guard._load(plan["path"]) != json.loads(plan["new_text"]) or not ready:
            raise ValueError("could not verify project settings and hook launcher")
        print(ui.status("ok", "Project settings and hook launcher verified."))
        config = guard.configuration(root)
        if config["state"] != "configured":
            print(ui.status("warn", config["state"]))
        print("In Claude Code, check /status and /hooks to verify settings loaded.")
    if interactive:
        print("\n" + ui.panel_grid([("Next", ["last7 live     View the local dashboard",
                                              "last7 report   Review recorded evidence"])], width))
    else:
        print("Next: last7 live")
    return 0


def settings(root: Path) -> int:
    config = guard.configuration(root)
    print(ui.banner(), end="")
    print("Project  " + clean(str(root), 200))
    claude_check()
    print("Guard  " + config["state"])
    print(f"LAST7 hook handlers  {len(config['hooks'])}")
    for mode, flag in (("Observation only", "--observe-only"), ("Context injection", "--inject-context")):
        print(f"{mode} handlers  {sum(flag in command for _, command in config['hooks'])}")
    line = config["statusline"]
    if line:
        scope, command = line
        print(f"Statusline  {'LAST7' if command else 'external'} ({scope})")
        threshold = command.partition("--checkpoint-at ")[2] if command else ""
        print(f"Automatic checkpoint threshold  {threshold + '%' if threshold else 'off'}")
    else:
        print("Statusline  unconfigured")
    for warning in config["warnings"]:
        print(ui.status("warn", warning))
    print("Capabilities  local reports, receipts, mission evidence, handoff and checkpoints")
    print("Privacy  project-local runtime; no telemetry, uploads or AI requests")
    print("Scope  settings on disk; managed and per-session overrides are unknown")
    return 0
