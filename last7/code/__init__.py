"""Interactive workspace terminal for LAST7 Code."""
from __future__ import annotations

import argparse
import os
import re
import sys
from contextlib import closing, nullcontext
from dataclasses import replace
from time import perf_counter_ns
from pathlib import Path

from .. import __version__, checkpoint, store, ui
from .intelligence import NOTE_TYPES, Pipeline
from .timing import capture, create as create_timing
from .providers import AUTH_STATES, AUTH_UNAVAILABLE, UNSUPPORTED_AUTH, ProviderError, providers, thread_id
from .session import Engine, LocalState, valid_model, workspace
from .terminal_input import can_edit, editor

HELP = """  /connect [codex|claude]   Open provider sign-in
  /switch codex|claude     Select a provider
  /model [name|default]    Show or set the provider model
  /start                   Open the provider's coding terminal
  /resume [native|workspace [ID|latest]]  Recover a provider thread or select a workspace checkpoint
  /status                  Show provider, auth, model and engine state
  /capabilities            Show available paths and effective controls
  /doctor                  Check both provider binaries and their auth status
  /checkpoint [list|show ID]  Save, list, or inspect a workspace checkpoint
  /handoff [share|cancel]   Preview, approve, or cancel a workspace handoff
  /note TYPE TEXT          Save objective, decision, constraint, done, pending, evidence or next
  /context [on|off]        Include metadata in supported new sessions
  /memory [on|off]         Opt in to local retrieval on fresh Codex turns
  /observe [on|off]        Toggle content-free structured Codex timing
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
        self.approved_handoff = None
        self.checkpoint_selection = None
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
        self.first_run = preference not in adapters and not self.state.has_preferences(adapters)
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
                result = provider.status(self.root)
                status = result if isinstance(result, str) and result in AUTH_STATES else AUTH_UNAVAILABLE
            except (ProviderError, OSError):
                status = AUTH_UNAVAILABLE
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
        self.clear_handoff()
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

    def provider_details(self, provider):
        if not provider.detect():
            return f"{provider.label}: missing from PATH"
        try:
            version = provider.version(self.root)
        except (ProviderError, OSError):
            version = None
        version = version if isinstance(version, str) and re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,6}){2}", version) else "unknown version"
        return f"{provider.label} {version}: {self.auth(provider)}"

    def onboarding(self, *, keys=False):
        if not self.first_run:
            return
        self.say(f"LAST7 {__version__} · first setup in this workspace")
        self.say("Choose a provider with F2 or /switch." if keys else "Choose a provider with /switch.")
        self.say("If signed out, use /connect codex or /connect claude. Use /start for native coding.")
        self.say("Sign-in status does not establish model access or included usage.")
        for name in self.adapters:
            self.install_hint(name)
        if self.interactive and self.save_default and self.provider.detect():
            try:
                self.state.write("selection", provider=self.session.provider)
            except (OSError, store.StoreError):
                self.say("Provider selection could not be saved. You can continue in this session.")

    def connect(self, name):
        self.require_terminal()
        if name:
            self.select(name)
        if not self.provider.detect():
            self.auth(self.provider)
            if not name:
                self.install_hint(self.session.provider)
            return
        if self.auth(self.provider) == UNSUPPORTED_AUTH:
            self.say("This provider CLI lacks the expected account command. Update the official CLI and try /doctor.")
            return
        try:
            with self.external():
                result = self.provider.connect(self.root)
        except KeyboardInterrupt:
            self.say("Sign-in cancelled. Use /connect to try again.")
            return
        except (ProviderError, OSError):
            self.say("Official sign-in could not start. Check the provider CLI with /doctor.")
            return
        self.say(f"{self.provider.label} · {self.auth(self.provider)}")
        if result:
            self.say(f"Sign-in command exited with status {result}. Use /connect to try again.")

    def dashboard(self, *, probe):
        for name, provider in self.adapters.items():
            selected = " [selected]" if name == self.session.provider else ""
            if probe:
                state = self.auth(provider)
            else:
                state = "auth unchecked" if provider.detect() else "missing from PATH"
            self.say(f"  {provider.label}{selected} · {state}")

    def require_model_preference(self):
        if self.session.invalid_model:
            raise ProviderError("Saved model preference is invalid. Use /model with an ID or /model default to reset it.")

    def describe_model(self):
        if self.session.invalid_model:
            self.say("Saved model preference is invalid. Choose /model with an ID or /model default before running.")
            return
        model = self.session.model
        self.say(f"Model: {model or 'provider default'}")
        if model:
            progress = self.state.read(f"{self.session.provider}-progress")
            if progress.get("mode") == "structured" and progress.get("requested_model") == model:
                if progress.get("outcome") == "completed":
                    self.say("Last structured turn completed with this model request. Resolved model unreported.")
                    return
                if progress.get("outcome") == "failed":
                    self.say("Last structured turn failed with this model request. Cause and availability unverified.")
                    return
            self.say("Saved model request. Provider availability and plan access are unverified.")
        else:
            self.say("The provider chooses the model. LAST7 does not resolve its default.")

    def observation_requested(self):
        override = os.environ.get("LAST7_CODE_TIMING")
        if override in ("0", "1"):
            return override == "1"
        return self.state.read("observe").get("enabled") is True

    def capabilities(self):
        name = self.session.provider
        context = self.state.context_enabled()
        memory = self.state.read("memory").get("enabled") is True
        observe = self.observation_requested()
        selected = "invalid preference" if self.session.invalid_model else self.session.model or "provider default"
        self.say(f"{self.provider.label} · model {selected}")
        self.say("Native execution and resume use the official provider CLI.")
        if name == "codex":
            self.say("Structured read-only Codex is validated. Built-in tool results stay provider-managed.")
            self.say("Native Codex uses manual handoff.")
            context_effect = "fresh adaptive preparation" if memory else "fresh metadata"
            if self.session.thread:
                context_effect = "automatic attachment skipped on this resumed thread"
            memory_effect = "eligible on fresh structured turns" if not self.session.thread else "skipped on this resumed thread"
        else:
            self.say("Claude uses its native terminal.")
            context_effect = "fresh native startup metadata"
            memory_effect = "unsupported for this provider"
        self.say(f"Context: requested {'on' if context else 'off'} · {context_effect if context else 'disabled'}.")
        if name == "codex" and not context:
            memory_effect = "blocked while context is off"
        self.say(f"Memory: requested {'on' if memory else 'off'} · "
                 f"{memory_effect if memory or name != 'codex' else 'disabled'}.")
        supported = getattr(self.provider, "supports_timing", False)
        effective = "observe-only on structured turns" if supported and observe else (
            "disabled" if supported else "unsupported on this provider")
        self.say(f"Runtime observation: requested {'on' if observe else 'off'} · {effective}.")
        if os.environ.get("LAST7_CODE_TIMING") in ("0", "1"):
            self.say("LAST7_CODE_TIMING overrides the saved observation setting.")
        progress = self.state.read(f"{name}-progress")
        attachment = {
            "fresh_metadata_attached": "fresh metadata locally dispatched",
            "reviewed_handoff_attached": "reviewed handoff locally dispatched",
            "resumed_metadata_skipped": "automatic metadata skipped on resume",
            "metadata_disabled": "disabled", "attachment_failed": "failed",
            "optional_context_not_needed": "optional context unnecessary",
        }.get(progress.get("attachment")) if isinstance(progress.get("attachment"), str) else None
        if attachment:
            self.say(f"Last context attachment: {attachment}.")
        if isinstance(progress.get("performance"), dict):
            self.say("Last timing record is local and content-free.")
        selection = self.checkpoint_selection or "latest"
        self.say(f"Workspace checkpoint: {selection}. Use /checkpoint list and /resume workspace ID.")
        self.say("Continuity: provider thread recovery and reviewed workspace handoff are separate.")
        self.say("Claude live validation remains pending.")
        self.say("Guard/Precision and Reduce/Apex candidate checks: experimental, offline only.")
        self.say("Gateway replacement is disabled. Tools retain their original results.")

    def status(self):
        self.dashboard(probe=True)
        self.describe_model()
        self.capabilities()
        progress = self.state.read(f"{self.session.provider}-progress")
        mode, outcome = progress.get("mode"), progress.get("outcome")
        if mode in ("native", "structured") and outcome in ("completed", "failed", "cancelled", "returned"):
            self.say(f"Last session: {mode} · {outcome}")
        self.recovery_hint()

    def prepare(self, task="", *, automatic=False, reviewed=None, native=False,
                preparation="unsupported", retrieve=False, timing=None, source_cues=False):
        started = perf_counter_ns()
        try:
            return self.pipeline.prepare(task, automatic=automatic, reviewed=reviewed,
                                         native=native, preparation=preparation, retrieve=retrieve, timing=timing,
                                         source_cues=source_cues)
        except (OSError, checkpoint.CheckpointError):
            self.say("LAST7 workspace metadata unavailable. Continuing without it.")
            fallback = self.pipeline.prepare(task, native=native, preparation="preparation_failed")
            retrieval = {"fallback_reason": "workspace_metadata_unavailable"} if retrieve else None
            return replace(fallback, before=None, elapsed_ns=perf_counter_ns() - started,
                           retrieval=retrieval)

    def usage(self):
        data = self.state.read(f"{self.session.provider}-progress")

        def measured(mapping, key):
            value = mapping.get(key)
            return value if type(value) is int and value >= 0 else "unknown"

        self.say(f"{self.provider.label} · Last observed session")
        self.say("Local computation")
        elapsed = measured(data, "prepare_ns")
        if type(elapsed) is int:
            self.say(f"Local context preparation: {elapsed / 1_000_000:.3f} ms")
        else:
            self.say("Local context preparation: unknown")
        self.say(f"Metadata bytes: {measured(data, 'context_before')} before · "
                 f"{measured(data, 'context_after')} prepared · "
                 f"{measured(data, 'context_dispatched')} locally dispatched")
        self.say(f"Estimated local metadata tokens: {measured(data, 'estimated_context_tokens')} (bytes / 4)")
        self.say("Candidate and delivered tool-output bytes: unknown on this execution path.")
        retrieval = data.get("retrieval")
        if isinstance(retrieval, dict):
            if "candidate_records" in retrieval:
                self.say(f"Memory records: {measured(retrieval, 'candidate_records')} candidates"
                         f" · {measured(retrieval, 'selected_records')} selected"
                         f" · {measured(retrieval, 'excluded_records')} excluded")
                self.say(f"Memory bytes: {measured(retrieval, 'original_bytes')} original"
                         f" · {measured(retrieval, 'selected_bytes')} prepared"
                         f" · budget {measured(retrieval, 'budget_bytes')} bytes")
            elapsed = measured(retrieval, "latency_ns")
            if type(elapsed) is int:
                self.say(f"Memory retrieval: {elapsed / 1_000_000:.3f} ms")
            if "source_cue_count" in retrieval:
                self.say(f"Verified source cues prepared: {measured(retrieval, 'source_cue_count')}")
                cue_status = retrieval.get("source_cue_status")
                reasons = {"checkpoint_head_unverified": "checkpoint freshness unavailable",
                           "ambiguous_sources": "source pointers ambiguous",
                           "no_source_pointer": "no eligible source pointers",
                           "source_unverified": "source is missing, changed, or unverified",
                           "source_budget_exceeded": "source pointers exceeded context budget"}
                if isinstance(cue_status, str) and cue_status in reasons:
                    self.say(f"Source cue fallback: {reasons[cue_status]}.")
            if retrieval.get("fallback_reason"):
                self.say("Memory fallback occurred. Use /handoff to inspect the workspace checkpoint.")
        self.say("Provider telemetry")
        execution = measured(data, "execution_ns")
        if type(execution) is int:
            self.say(f"Observed provider process time: {execution / 1_000_000_000:.3f} s")
        else:
            self.say("Observed provider process time: unknown")
        perf = data.get("performance")
        observed = perf.get("observed") if isinstance(perf, dict) else None
        if isinstance(observed, dict):
            self.say(f"Observed supported tool completions: {measured(observed, 'tool_completions')}"
                     + (" (partial coverage)" if observed.get("tool_data_truncated") else ""))
        else:
            self.say("Observed supported tool completions: unknown")
        tokens = data.get("provider_tokens")
        if isinstance(tokens, dict) and tokens:
            labels = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")
            entries = [f"{key.replace('_tokens', '').replace('_', ' ')} {tokens[key]}"
                       for key in labels if type(measured(tokens, key)) is int]
            self.say("Provider-reported turn tokens: " + (" · ".join(entries) or "unavailable"))
            total, cached = measured(tokens, "input_tokens"), measured(tokens, "cached_input_tokens")
            if type(total) is int and type(cached) is int and cached <= total:
                self.say(f"Derived uncached provider input tokens: {total - cached}")
            else:
                self.say("Derived uncached provider input tokens: unknown")
        else:
            self.say("Provider-reported turn tokens unavailable.")
        self.say("Account usage")
        self.say("Subscription allowance, five-hour usage, weekly usage and billing: unknown here.")
        self.say("Local byte counts do not measure provider context or subscription savings.")

    def clear_handoff(self):
        self.queued_handoff = None
        self.approved_handoff = None

    def show_handoff(self, share=False):
        if share:
            self.clear_handoff()
        preview = self.pipeline.review(self.checkpoint_selection)
        if not preview:
            self.say("No LAST7 checkpoint in this workspace. Use /checkpoint or /note to save one.")
            return
        self.say(preview)
        if not share:
            return
        self.require_terminal()
        if self.session.provider != "codex":
            self.say("Review this text before copying it into the native provider yourself. Nothing was sent.")
            return
        if not self.state.context_enabled():
            raise ProviderError("Context is off. Enable /context on before approving an attachment.")
        try:
            answer = self.read_line("Type codex to attach this reviewed handoff to your next Codex prompt: ")
        except KeyboardInterrupt:
            answer = None
        if answer == "codex":
            self.queued_handoff = preview
            self.approved_handoff = (self.session.provider, self.checkpoint_selection)
            self.say("Reviewed handoff queued for one structured Codex prompt.")
        else:
            self.say("Handoff stays local.")

    def workspace_checkpoint(self, checkpoint_id):
        # Validate before updating the selected checkpoint or clearing consent.
        selected = checkpoint_id if checkpoint_id not in ("", "latest") else None
        if selected:
            self.engine.selected_checkpoint(selected)
        self.checkpoint_selection = selected
        self.clear_handoff()
        self.say("Workspace recovery selected for review. The provider thread is unchanged.")
        self.show_handoff()

    def take_handoff(self, enabled):
        reviewed = self.queued_handoff
        approval = self.approved_handoff
        self.clear_handoff()
        if not enabled or not reviewed:
            return None, False
        if approval:
            try:
                unchanged = (approval == (self.session.provider, self.checkpoint_selection)
                             and self.pipeline.review(self.checkpoint_selection) == reviewed)
            except (OSError, checkpoint.CheckpointError, ProviderError):
                unchanged = False
            if not unchanged:
                self.say("The reviewed checkpoint or destination changed. Use /handoff share to review again.")
                return None, True
        return reviewed, False

    def native(self, action):
        self.require_terminal()
        self.require_model_preference()
        self.say(f"Opening {self.provider.label}. Verify the active plan there before sending a prompt.")
        automatic = (action == "start" and "native metadata" in self.provider.capabilities
                     and self.state.context_enabled())
        preparation = "unsupported"
        if not self.state.context_enabled():
            preparation = "metadata_disabled"
        elif action == "resume":
            preparation = "resumed_metadata_skipped"
        prepared = self.prepare(automatic=automatic, native=True, preparation=preparation)
        if prepared.text:
            self.say("LAST7 workspace metadata prepared for this native launch.")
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
        self.require_model_preference()
        if "structured read-only" not in self.provider.capabilities:
            raise ProviderError("Claude Code takes prompts in its native terminal. Use /start.")
        if len(prompt.encode("utf-8")) > 32_768:
            raise ProviderError("Prompt exceeds 32 KiB. Use /start for larger input.")
        timing = None
        if getattr(self.provider, "supports_timing", False) and self.observation_requested():
            timing = create_timing()
        enabled = self.state.context_enabled()
        reviewed, review_changed = self.take_handoff(enabled)
        if self.view:
            self.view.activity("Preparing context")
        preparation = "resumed_metadata_skipped" if enabled else "metadata_disabled"
        if review_changed:
            preparation = "review_approval_stale"
        automatic = enabled and self.session.thread is None and not reviewed and not review_changed
        if timing is not None:
            capture(timing, "mark", "prepare_start")
        prepared = self.prepare(prompt, automatic=automatic, reviewed=reviewed,
                                preparation=preparation,
                                retrieve=automatic and self.state.read("memory").get("enabled") is True,
                                timing=timing, source_cues=True)
        if timing is not None:
            capture(timing, "mark", "prepare_end")
        if prepared.retrieval:
            reason = prepared.retrieval.get("fallback_reason")
            if reason:
                self.say(f"No retrieved memory attached ({reason.replace('_', ' ')})."
                         " Use /handoff to review saved context locally.")
            elif prepared.retrieval["budget_excluded_records"]:
                self.say("Some optional memory records exceeded the budget. Use /handoff to review saved context.")
        if self.view:
            self.view.prepared(prepared)
        mode = "resuming thread" if self.session.thread else "starting thread"
        attachment = " · Reviewed handoff prepared" if prepared.preparation == "reviewed_handoff_prepared" else (
            " · LAST7 workspace metadata prepared" if prepared.text else "")
        self.say(f"Codex read-only · {mode} · Ctrl-C to cancel{attachment}")
        try:
            with closing(self.pipeline.structured(self.provider, self.session, prompt, prepared,
                                                  cancel=cancel, timing=timing)) as events:
                for event in events:
                    if event.kind == "message" and self.view:
                        self.view.write(event.value, "reply")
                    elif event.kind in ("message", "notice"):
                        self.say(event.value)
        except ProviderError:
            if self.session.model:
                self.say("The requested model was kept. Use /model to inspect it or /model default to reset it explicitly.")
            raise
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
        from .updater import GitHubReleases, Installation, UpdateError, Updater, release_channel, version_key

        try:
            installation = Installation.detect()
        except UpdateError as exc:
            self.say(f"Installed: LAST7 {__version__} · {release_channel(__version__)}")
            self.say(f"Compatibility: unsupported here. {exc}")
            self.say("Update availability: not checked.")
            return
        current = installation.version
        channel = release_channel(current)
        self.say(f"Installed: LAST7 {current} · {installation.kind} · {channel}")
        if channel != "stable":
            self.say("Compatibility: this updater manages stable releases only.")
            self.say("Update availability: not checked. Manage this experimental installation explicitly with its original installer.")
            return
        self.say("Compatibility: supported private installation. Stable channel only.")
        if self.queued_handoff:
            self.say("Finish or cancel the approved handoff before updating or rolling back.")
            return

        source = GitHubReleases()
        updater = Updater(installation, source)
        try:
            if rollback:
                destination = updater.rollback_version()
                self.say(f"Verified-cache rollback target: {destination}. Wheel checks run before installation.")
            else:
                release = source.release()
                destination = release.version
                self.say(f"Official stable release: {destination}")
                if version_key(destination) <= version_key(current):
                    self.say("This installation is up to date.")
                    return
                if release.wheel is None:
                    raise UpdateError("The official release has no wheel with a published digest.")
                self.say(f"Candidate SHA-256: {release.wheel.digest}")
                self.say("Both wheels require integrity and publisher provenance verification before installation.")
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
        except KeyboardInterrupt:
            self.say("Installation cancelled. Check /rollback if an interrupted operation was recorded.")
        except UpdateError as exc:
            self.say(str(exc))
        except OSError:
            self.say("Update storage is unavailable. Use /rollback to check for a recorded recovery or use the original installer.")

    def doctor(self):
        for provider in self.adapters.values():
            self.say(self.provider_details(provider))
            if provider.detect():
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
            self.connect(arg)
        elif command == "/model":
            if arg:
                if arg != "default" and not valid_model(arg):
                    raise ProviderError("Enter a provider model identifier or default.")
                model = None if arg == "default" else arg
                self.state.write(f"{self.session.provider}-model", model=model)
                self.session.model = model
                self.session.invalid_model = False
            self.describe_model()
        elif command == "/status" and not arg:
            self.status()
        elif command == "/doctor" and not arg:
            self.doctor()
        elif command == "/start" and not arg:
            self.native("start")
        elif command == "/resume" and (arg in ("", "native", "workspace") or arg.startswith("workspace ")):
            if arg == "workspace" or arg.startswith("workspace "):
                self.workspace_checkpoint(arg.partition(" ")[2])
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
        elif command == "/checkpoint" and arg == "list":
            recent = list(self.engine.recent(scan_limit=12))
            for cp in recent:
                self.say(f"{cp['id']} · {cp['created_at']}")
            self.say("Use /checkpoint show ID or /resume workspace ID." if recent else "No workspace checkpoints found.")
        elif command == "/checkpoint" and arg.startswith("show "):
            self.say(self.pipeline.review(arg.partition(" ")[2]))
        elif command == "/handoff" and arg == "cancel":
            self.clear_handoff()
            self.say("Handoff cancelled. Nothing was sent.")
        elif command == "/handoff" and arg in ("", "share"):
            self.show_handoff(share=arg == "share")
        elif command == "/note":
            kind, _, value = arg.partition(" ")
            if kind not in NOTE_TYPES or not value.strip():
                raise ProviderError("Use /note objective|decision|constraint|done|pending|evidence|next TEXT.")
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
                    self.clear_handoff()
            status = "on" if self.state.context_enabled() else "off"
            self.say(f"Workspace context: {status} for new supported sessions.")
        elif command == "/memory" and arg in ("", "on", "off"):
            if arg:
                self.state.write("memory", enabled=arg == "on")
            status = "on" if self.state.read("memory").get("enabled") is True else "off"
            self.say(f"Workspace memory: {status}. When context is on, fresh Codex turns can send"
                     " selected checkpoint objectives, decisions and annotations to Codex.")
        elif command == "/capabilities" and not arg:
            self.capabilities()
        elif command == "/observe" and arg in ("", "on", "off"):
            if arg:
                self.state.write("observe", enabled=arg == "on")
            self.capabilities()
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
        self.onboarding()
        if self.first_run and self.interactive:
            for provider in self.adapters.values():
                if provider.detect():
                    self.say(self.provider_details(provider))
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
