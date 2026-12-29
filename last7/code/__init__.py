"""Interactive workspace terminal for LAST7 Code."""
from __future__ import annotations

import argparse
import os
import sys
from contextlib import closing, nullcontext
from pathlib import Path

from .. import __version__, checkpoint, store, ui
from .intelligence import NOTE_TYPES, Pipeline
from .providers import ProviderError, providers, thread_id
from .session import Engine, LocalState, MODEL, workspace
from .terminal_input import can_edit, editor

HELP = """  /connect [codex|claude]   Open provider sign-in
  /switch codex|claude     Select a provider
  /model [name|default]    Show or set the provider model
  /start                   Open the provider's coding terminal
  /resume [native|workspace]  Recover a thread, native session, or workspace
  /status                  Show provider, auth, model and engine state
  /doctor                  Check both provider binaries and their auth status
  /checkpoint              Save a LAST7 workspace checkpoint
  /handoff [share]         Preview or approve a workspace handoff
  /note TYPE TEXT          Save objective, decision, done, pending, evidence or next
  /context [on|off]        Include metadata in supported new sessions
  /usage                   Show observed local and provider measurements
  /multiline               Enter a prompt across multiple lines
  /update                  Check and install an attested LAST7 release
  /rollback                Restore the previous verified release
  /new                     Start a fresh structured Codex thread
  /help                    Show terminal commands
  /exit                    Close LAST7 Code

Type a prompt to run a read-only Codex turn. Use /start for interactive coding.
Claude Code streams in its own terminal. Use Ctrl-C to cancel a Codex turn."""

COMMANDS = tuple(line.split()[0] for line in HELP.splitlines() if line.startswith("  /"))
INSTALL = {"codex": "https://developers.openai.com/codex/cli",
           "claude": "https://code.claude.com/docs/en/setup"}


def visible(text: str) -> str:
    return "".join(char for char in text if char.isprintable() or char in "\n\t")


class Terminal:
    def __init__(self, root, adapters, choice=None, *, plain=False, stdin=None, stdout=None):
        self.root = root
        self.adapters = adapters
        self.state = LocalState(root)
        self.engine = Engine(root)
        self.pipeline = Pipeline(self.engine, self.state)
        self.queued_handoff = None
        self.stdin = sys.stdin if stdin is None else stdin
        self.stdout = sys.stdout if stdout is None else stdout
        self.interactive = self.stdin.isatty() and self.stdout.isatty()
        self.plain = plain
        self.restart = None
        self.read_edited = None
        self.view = None
        preference = self.state.selection()
        selected = choice or (preference if preference in adapters else None)
        if selected is None:
            selected = next((name for name, provider in adapters.items() if provider.detect()),
                            next(iter(adapters)))
        self.first_run = preference not in adapters
        self.save_default = choice is None
        self.session = self.state.session(selected)

    @property
    def provider(self):
        return self.adapters[self.session.provider]

    def say(self, text):
        text = visible(text)
        if self.view:
            self.view.write(text)
        else:
            print(text, file=self.stdout, flush=True)

    def auth(self, provider):
        if not provider.detect():
            status = "missing from PATH"
        else:
            try:
                status = provider.status(self.root)
            except ProviderError as exc:
                status = str(exc)
        if self.view:
            self.view.auth_result(provider.executable, status)
        return status

    def external(self):
        return self.view.external() if self.view else nullcontext()

    def select(self, name):
        if name not in self.adapters:
            raise ProviderError("Choose codex or claude.")
        session = self.state.session(name)
        self.state.write("selection", provider=name)
        self.session = session
        self.queued_handoff = None
        self.say(f"Selected {self.provider.label}.")
        if self.engine.latest():
            self.say("A workspace checkpoint is available across providers. Use /resume workspace.")
        self.install_hint(name)
        self.recovery_hint()

    def require_terminal(self):
        if not self.interactive:
            raise ProviderError("Native provider actions require an interactive terminal.")

    def install_hint(self, name):
        if not self.adapters[name].detect():
            self.say(f"Install the official {self.adapters[name].label} CLI: {INSTALL[name]}")

    def recovery_hint(self):
        if self.session.thread:
            self.say(f"Codex thread {self.session.thread} selected for the next turn.")
        elif self.state.recover(self.session.provider):
            self.say("A saved Codex thread is available. Use /resume.")

    def dashboard(self, *, probe):
        for name, provider in self.adapters.items():
            selected = " [selected]" if name == self.session.provider else ""
            if probe:
                state = self.auth(provider)
            else:
                state = "auth unchecked" if provider.detect() else "missing from PATH"
            self.say(f"  {provider.label}{selected} · {state}")

    def status(self):
        self.dashboard(probe=True)
        self.say(f"Model: {self.session.model or 'provider default'}")
        enabled = "on" if self.state.context_enabled() else "off"
        self.say(f"Automatic metadata: {enabled} for fresh structured Codex and native Claude sessions.")
        self.say("Project notes and paths require handoff review. Native Codex uses manual handoff.")
        progress = self.state.read(f"{self.session.provider}-progress")
        mode, outcome = progress.get("mode"), progress.get("outcome")
        if mode in ("native", "structured") and outcome in ("completed", "failed", "cancelled", "returned"):
            self.say(f"Last session: {mode} · {outcome}")
        self.recovery_hint()

    def prepare(self, task="", *, automatic=False, reviewed=None, native=False):
        try:
            return self.pipeline.prepare(task, automatic=automatic, reviewed=reviewed, native=native)
        except (OSError, checkpoint.CheckpointError):
            self.say("LAST7 workspace metadata unavailable. Continuing without it.")
            return self.pipeline.prepare(task, reviewed=reviewed, native=native)

    def usage(self):
        data = self.state.read(f"{self.session.provider}-progress")
        self.say(f"{self.provider.label} · Last observed session")
        elapsed = data.get("prepare_ns")
        if type(elapsed) is int and elapsed >= 0:
            self.say(f"Local context preparation: {elapsed / 1_000_000:.3f} ms")
            self.say(f"Task class: {data.get('task', 'unavailable')}")
            self.say(f"Context bytes: {data.get('context_before')} before · {data.get('context_after')} prepared")
            self.say(f"Estimated context tokens: {data.get('estimated_context_tokens')} (UTF-8 bytes / 4, approximate)")
        else:
            self.say("Local context measurements unavailable.")
        execution = data.get("execution_ns")
        if type(execution) is int and execution >= 0:
            self.say(f"Observed provider process time: {execution / 1_000_000_000:.3f} s")
        tokens = data.get("provider_tokens")
        if isinstance(tokens, dict) and tokens:
            labels = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")
            entries = [f"{key.replace('_tokens', '').replace('_', ' ')} {tokens[key]}"
                       for key in labels if type(tokens.get(key)) is int]
            self.say("Provider-reported turn tokens: " + (" · ".join(entries) or "unavailable"))
        else:
            self.say("Provider-reported turn tokens unavailable.")
        self.say("Provider account usage and billing unavailable here.")

    def show_handoff(self, share=False):
        if share:
            self.queued_handoff = None
        preview = self.pipeline.review()
        if not preview:
            self.say("No LAST7 checkpoint in this workspace. Use /checkpoint or /note to save one.")
            return
        self.say(preview)
        if not share:
            return
        self.require_terminal()
        if self.session.provider != "codex":
            self.say("To consent to transfer, copy the reviewed text into the native provider yourself.")
            return
        if not self.state.context_enabled():
            raise ProviderError("Context is off. Enable /context on before approving an attachment.")
        answer = self.read_line("Type codex to attach this reviewed handoff to your next Codex prompt: ")
        if answer == "codex":
            self.queued_handoff = preview
            self.say("Reviewed handoff queued for one structured Codex prompt.")
        else:
            self.say("Handoff stays local.")

    def native(self, action):
        self.require_terminal()
        self.say(f"Opening {self.provider.label}. Verify the active plan there before sending a prompt.")
        automatic = (action == "start" and "native metadata" in self.provider.capabilities
                     and self.state.context_enabled())
        prepared = self.prepare(automatic=automatic, native=True)
        if prepared.text:
            self.say("Attaching LAST7 workspace metadata to this native session.")
        else:
            self.say("Use /handoff to preview workspace context for a manual transfer.")
        with self.external():
            result = self.pipeline.native(self.provider, self.session, action, prepared)
        if result:
            self.say(f"{self.provider.label} exited with status {result}.")
        else:
            self.say(f"Returned from {self.provider.label}.")
            try:
                path = self.engine.preserve(f"{self.provider.label} terminal returned to LAST7 Code.")
                self.say(f"Workspace checkpoint saved · {path.stem} · /handoff")
            except (OSError, checkpoint.CheckpointError):
                self.say("Could not save the workspace checkpoint.")

    def run_prompt(self, prompt, *, cancel=None):
        if "structured read-only" not in self.provider.capabilities:
            raise ProviderError("Claude Code takes prompts in its native terminal. Use /start.")
        if len(prompt.encode("utf-8")) > 32_768:
            raise ProviderError("Prompt exceeds 32 KiB. Use /start for larger input.")
        enabled = self.state.context_enabled()
        reviewed = self.queued_handoff if enabled else None
        self.queued_handoff = None
        if self.view:
            self.view.activity("Preparing context")
        prepared = self.prepare(prompt, automatic=enabled and self.session.thread is None, reviewed=reviewed)
        if self.view:
            self.view.prepared(prepared)
        mode = "resuming thread" if self.session.thread else "starting thread"
        attachment = " · Including reviewed handoff" if reviewed else (
            " · Including LAST7 workspace metadata" if prepared.text else "")
        self.say(f"Codex read-only · {mode} · Ctrl-C to cancel{attachment}")
        with closing(self.pipeline.structured(self.provider, self.session, prompt, prepared,
                                              cancel=cancel)) as events:
            for event in events:
                if event.kind == "message" and self.view:
                    self.view.write(event.value, "reply")
                elif event.kind in ("message", "notice"):
                    self.say(event.value)
        self.say("Turn complete." + (" · /resume after restart" if self.session.thread else ""))

    def read_line(self, prompt, *, commands=False):
        if self.view:
            return self.view.read_line(prompt)
        if self.read_edited:
            return self.read_edited(prompt, command_history=commands)
        if self.interactive:
            print(prompt, end="", file=self.stdout, flush=True)
        line = self.stdin.readline()
        return line.rstrip("\r\n") if line else None

    def multiline(self):
        self.say("Enter your prompt. A line containing only . sends it. Ctrl-C cancels.")
        lines = []
        size = 0
        while True:
            line = self.read_line("  | ")
            if line is None:
                self.say("Multiline prompt discarded.")
                return
            if line == ".":
                if lines and any(line.strip() for line in lines):
                    self.run_prompt("\n".join(lines))
                return
            size += len(line.encode("utf-8")) + bool(lines)
            if size > 32_768:
                self.say("Prompt exceeds 32 KiB. Discarding it through the next . line.")
                while line is not None and line != ".":
                    line = self.read_line("  | ")
                return
            lines.append(line)

    def maintenance(self, rollback):
        from .updater import GitHubReleases, Installation, UpdateError, Updater, version_key

        source = GitHubReleases()
        try:
            try:
                installation = Installation.detect()
            except UpdateError as exc:
                if rollback:
                    raise
                installation = None
                self.say(f"Current version: LAST7 {__version__} · {exc}")
            updater = Updater(installation, source) if installation else None
            if rollback:
                destination = updater.rollback_version()
            else:
                release = source.release()
                destination = release.version
            current = installation.version if installation else __version__
            kind = f" ({installation.kind})" if installation else ""
            label = "Rollback" if rollback else "Official release"
            self.say(f"Installed: {current}{kind} · {label}: {destination}")
            if not updater:
                return
            if not rollback and version_key(destination) <= version_key(current):
                self.say("This installation is up to date.")
                return
            if not rollback and release.wheel is None:
                raise UpdateError("The official release has no wheel with a published digest.")
            self.require_terminal()
            answer = self.read_line(f"Type {destination} to confirm installation: ")
            if answer is None or answer.strip() != destination:
                self.say("Installation cancelled.")
                return
            if rollback:
                installed = updater.rollback(self.engine.preserve, expected_version=destination)
            else:
                installed = updater.update(release, self.engine.preserve)
            self.say(f"LAST7 {installed} validated. Restarting this workspace.")
            self.restart = installation.python
        except UpdateError as exc:
            self.say(str(exc))

    def doctor(self):
        for provider in self.adapters.values():
            if not provider.detect():
                self.say(f"{provider.label}: missing from PATH")
                continue
            try:
                version = provider.version(self.root)
            except ProviderError:
                version = "unknown"
            self.say(f"{provider.label} {version}: {self.auth(provider)}")
            self.say("  " + ", ".join(sorted(provider.capabilities)))
        self.say(f"Local metadata: {store.runtime_dir(self.root, 'code')}")

    def command(self, line):
        command, _, arg = line.partition(" ")
        arg = arg.strip()
        if command == "/exit" and not arg:
            return False
        if command == "/help" and not arg:
            self.say(HELP)
        elif command == "/switch":
            self.select(arg)
        elif command == "/connect":
            self.require_terminal()
            if arg:
                self.select(arg)
            with self.external():
                result = self.provider.connect(self.root)
            self.say(f"{self.provider.label} · {self.auth(self.provider)}")
            if result:
                self.say(f"Sign-in command exited with status {result}.")
        elif command == "/model":
            if arg:
                if not MODEL.fullmatch(arg):
                    raise ProviderError("Enter a provider model identifier or default.")
                model = None if arg == "default" else arg
                self.state.write(f"{self.session.provider}-model", model=model)
                self.session.model = model
            self.say(f"Model: {self.session.model or 'provider default'}")
        elif command == "/status" and not arg:
            self.status()
        elif command == "/doctor" and not arg:
            self.doctor()
        elif command == "/start" and not arg:
            self.native("start")
        elif command == "/resume" and arg in ("", "native", "workspace"):
            if arg == "workspace":
                self.show_handoff()
            elif arg == "native" or "thread recovery" not in self.provider.capabilities:
                self.native("resume")
            else:
                thread = self.state.recover(self.session.provider)
                if thread is None:
                    self.say("No saved structured thread. Use /resume workspace or /resume native.")
                else:
                    self.session.thread = thread
                    self.say(f"Thread {thread} selected. Type a follow-up prompt.")
        elif command == "/new" and not arg:
            self.session.thread = None
            self.say("The next structured prompt starts a new thread.")
        elif command == "/checkpoint" and not arg:
            path = self.engine.preserve()
            self.say(f"Saved LAST7 checkpoint {path.stem}.")
        elif command == "/handoff" and arg in ("", "share"):
            self.show_handoff(share=arg == "share")
        elif command == "/note":
            kind, _, value = arg.partition(" ")
            if kind not in NOTE_TYPES or not value.strip():
                raise ProviderError("Use /note objective|decision|done|pending|evidence|next TEXT.")
            try:
                path = self.engine.preserve(annotation=(kind, value))
            except checkpoint.CheckpointError as exc:
                raise ProviderError(str(exc)) from exc
            self.say(f"{NOTE_TYPES[kind]} saved locally · {path.stem}")
        elif command == "/usage" and not arg:
            self.usage()
        elif command == "/context" and arg in ("", "on", "off"):
            if arg:
                self.state.write("context", enabled=arg == "on")
                if arg == "off":
                    self.queued_handoff = None
            status = "on" if self.state.context_enabled() else "off"
            self.say(f"Workspace context: {status} for new supported sessions.")
        elif command == "/multiline" and not arg:
            self.multiline()
        elif command in ("/update", "/rollback") and not arg:
            self.maintenance(rollback=command == "/rollback")
            if self.restart:
                return False
        else:
            raise ProviderError("Unknown command or arguments. See /help.")
        return True

    def run(self):
        title = "LAST7 CODE"
        if not self.plain:
            title = ui.paint(title, "brand", self.stdout)
        print(title, file=self.stdout)
        self.say(f"Workspace: {self.root}")
        self.dashboard(probe=False)
        if self.first_run:
            self.say(ui.wrap(["Use /connect codex or /connect claude to sign in, "
                              "then /start to begin coding."]))
            for name in self.adapters:
                self.install_hint(name)
            if self.interactive and self.save_default:
                self.state.write("selection", provider=self.session.provider)
        self.recovery_hint()
        self.say("/help for commands · /status to check sign-in")
        enabled = self.interactive and not self.plain and can_edit(self.stdin, self.stdout)
        with editor(enabled, COMMANDS) as read_edited:
            self.read_edited = read_edited
            try:
                return self.loop()
            finally:
                self.read_edited = None

    def loop(self):
        while True:
            try:
                line = self.read_line(f"last7/{self.session.provider}> ", commands=True)
            except KeyboardInterrupt:
                self.say("\nUse /exit to close LAST7 Code.")
                continue
            if line is None:
                return 0
            line = line.strip()
            if not line:
                continue
            try:
                if line.startswith("/"):
                    if not self.command(line):
                        return 0
                else:
                    self.run_prompt(line)
            except KeyboardInterrupt:
                self.say("\nCancelled.")
            except ProviderError as exc:
                self.say(str(exc))
            except (checkpoint.CheckpointError, store.StoreError, OSError):
                self.say("Local operation failed. Check workspace access and provider installation.")

    def restart_args(self):
        args = [str(self.restart), "-I", "-m", "last7", "code", "--path", str(self.root),
                "--provider", self.session.provider]
        if self.plain:
            args.append("--plain")
        if self.session.thread:
            args.extend(["--restore-thread", self.session.thread])
        return args


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(prog="last7 code", description="Local AI coding terminal.")
    parser.add_argument("--path", default=".", help="workspace directory")
    parser.add_argument("--provider", choices=("codex", "claude"), help="provider for this launch")
    parser.add_argument("--plain", action="store_true", help="disable LAST7 color")
    parser.add_argument("--restore-thread", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if os.name != "posix":
        print("last7 code: the coding terminal supports macOS and Linux.", file=sys.stderr)
        return 2
    try:
        root = workspace(Path(args.path))
        terminal = Terminal(root, providers(), args.provider, plain=args.plain)
        if args.restore_thread and terminal.session.provider == "codex":
            terminal.session.thread = thread_id(args.restore_thread)
        if terminal.interactive and not terminal.plain and ui.terminal_enabled(terminal.stdout):
            try:
                from .tui import run
            except ImportError:
                result = terminal.run()
            else:
                result = run(terminal)
        else:
            result = terminal.run()
        if terminal.restart:
            try:
                os.execv(terminal.restart, terminal.restart_args())
            except OSError:
                print("LAST7 installation validated but process restart failed. Run last7 code.",
                      file=sys.stderr)
                return 2
        return result
    except (OSError, ValueError, store.StoreError):
        print("last7 code: cannot open the workspace or its local state.", file=sys.stderr)
        return 2
