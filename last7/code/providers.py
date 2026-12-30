"""Provider-owned auth and execution using the official local binaries."""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional
from uuid import UUID

from .timing import capture


def executable_path() -> str:
    """Ignore cwd-relative PATH entries before selecting or launching helper tools."""
    return os.pathsep.join(part for part in os.get_exec_path() if os.path.isabs(part))


def find_executable(name: str) -> Optional[str]:
    path = executable_path()
    return shutil.which(name, path=path) if path else None


def process_environment() -> dict:
    return {**os.environ, "PATH": executable_path() or os.defpath}


AUTH_UNAVAILABLE = "authentication status unavailable"
UNSUPPORTED_AUTH = "unsupported CLI version for account status"
AUTH_STATES = frozenset({
    "account signed in", "signed out", "other or unrecognized authentication",
    "Claude account signed in; subscription unverified", "account sign-in expired",
    "authentication expiry unavailable", AUTH_UNAVAILABLE, UNSUPPORTED_AUTH,
})


def _unsupported_account_command(result):
    if not result.returncode:
        return False
    return any(re.search(
        r"(?i)\b(?:unknown|unrecognized|invalid) (?:sub)?command\s+['\"`]?\s*(?:login|auth|status)\b", line
    ) for line in (result.stdout + "\n" + result.stderr).splitlines())


class ProviderError(Exception):
    pass


def thread_id(value: object) -> Optional[str]:
    if not isinstance(value, str) or len(value) != 36:
        return None
    try:
        return str(UUID(value))
    except ValueError:
        return None


@dataclass(frozen=True)
class Event:
    kind: str
    value: str = ""
    usage: Optional[dict] = None


class Provider:
    executable = ""
    label = ""
    capabilities = frozenset({"native", "resume"})
    login_args: tuple = ()
    auth_env: frozenset = frozenset()

    def detect(self) -> Optional[str]:
        return find_executable(self.executable)

    def _command(self, *args: str) -> list:
        path = self.detect()
        if path is None:
            raise ProviderError(f"{self.label} is missing from PATH.")
        return [path, *args]

    def _environment(self) -> dict:
        if self.auth_env.intersection(os.environ):
            raise ProviderError(f"{self.label} has alternate authentication or routing configured "
                                "in the environment. Use a shell configured for account sign-in.")
        return process_environment()

    def _probe(self, root: Path, *args: str, account: bool = True):
        try:
            return subprocess.run(self._command(*args), cwd=root,
                                  env=self._environment() if account else process_environment(),
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, errors="replace", timeout=5)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ProviderError(f"{self.label} could not complete its local probe.") from exc

    def version(self, root: Path) -> str:
        result = self._probe(root, "--version", account=False)
        version = re.search(r"\b\d+\.\d+\.\d+\b", result.stdout)
        return version.group() if result.returncode == 0 and version else "unknown"

    def status(self, root: Path) -> str:
        raise NotImplementedError

    def connect(self, root: Path) -> int:
        return self._native(root, self.login_args)

    def _check_account(self, root: Path) -> None:
        status = self.status(root)
        if status != "account signed in":
            raise ProviderError(f"{self.label}: {status}. Use /connect for account sign-in.")

    def _native(self, root: Path, args: tuple) -> int:
        # Keep the child in the foreground so the provider owns input and Ctrl-C.
        with subprocess.Popen(self._command(*args), cwd=root, env=self._environment()) as child:
            while True:
                try:
                    return child.wait()
                except KeyboardInterrupt:
                    continue

    def model_args(self, model: Optional[str]) -> tuple:
        return ("--model", model) if model else ()

    def start(self, root: Path, model: Optional[str]) -> int:
        self._check_account(root)
        return self._native(root, self.model_args(model))

    def resume(self, root: Path, model: Optional[str]) -> int:
        raise NotImplementedError

    def stream(self, root: Path, model: Optional[str], prompt: str,
               session_id: Optional[str]) -> Iterator[Event]:
        raise ProviderError(f"{self.label} streams in its native terminal. Use /start.")

    def cancel(self, child: subprocess.Popen) -> None:
        """Stop the structured child and its process group, including tool subprocesses."""
        if os.name == "posix":
            def send(sig):
                try:
                    os.killpg(child.pid, sig)
                except ProcessLookupError:
                    pass

            send(signal.SIGTERM)
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass
            finally:
                send(signal.SIGKILL)
                child.wait()
        elif child.poll() is None:
            child.kill()
            child.wait()


class Codex(Provider):
    executable = "codex"
    label = "OpenAI Codex"
    capabilities = Provider.capabilities | {"structured read-only", "thread recovery"}
    supports_timing = True
    login_args = ("login",)
    routing = ("-c", 'model_provider="openai"')
    account = routing + ("-c", 'forced_login_method="chatgpt"')
    auth_env = frozenset({"OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL",
                          "OPENAI_IDENTITY_TOKEN", "OPENAI_IDENTITY_TOKEN_FILE",
                          "CODEX_ACCESS_TOKEN", "CODEX_CHATGPT_ACCESS_TOKEN"})

    def status(self, root: Path) -> str:
        # Use the provider's report before enforcing an account on execution. The
        # enforcement switch can log out a credential of the wrong type.
        result = self._probe(root, "login", "status")
        if _unsupported_account_command(result):
            return UNSUPPORTED_AUTH
        lines = (result.stdout + "\n" + result.stderr).splitlines()
        if result.returncode == 0 and "Logged in using ChatGPT" in {x.strip() for x in lines}:
            return "account signed in"
        if result.returncode == 0:
            return "other or unrecognized authentication"
        if any(line.strip() == "Not logged in" for line in lines):
            return "signed out"
        return "authentication status unavailable"

    def start(self, root: Path, model: Optional[str]) -> int:
        self._check_account(root)
        return self._native(root, self.account + self.model_args(model))

    def resume(self, root: Path, model: Optional[str]) -> int:
        self._check_account(root)
        return self._native(root, self.account + ("resume",) + self.model_args(model))

    def stream(self, root: Path, model: Optional[str], prompt: str,
               session_id: Optional[str], *, cancel=None, timing=None) -> Iterator[Event]:
        if cancel is not None and cancel.is_set():
            raise KeyboardInterrupt
        self._check_account(root)
        if cancel is not None and cancel.is_set():
            raise KeyboardInterrupt
        args = ("exec", "--json", "--sandbox", "read-only") + self.model_args(model)
        if session_id is not None:
            if thread_id(session_id) is None:
                raise ProviderError("Invalid Codex thread ID.")
            args += ("resume", session_id)
        cmd = self._command(*self.account, "-c", 'sandbox_mode="read-only"', *args, "-")
        env = self._environment()
        if timing is not None:
            capture(timing, "mark", "process_launch")
        with subprocess.Popen(cmd, cwd=root, env=env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, encoding="utf-8",
                              errors="replace", start_new_session=True) as child:
            if timing is not None:
                capture(timing, "mark", "process_started")
            prompt_dispatched = threading.Event()

            def write_prompt():
                try:
                    with child.stdin:
                        written = child.stdin.write(prompt)
                    if written == len(prompt):
                        prompt_dispatched.set()
                except OSError:
                    pass
                finally:
                    if timing is not None:
                        capture(timing, "mark", "stdin_dispatched" if prompt_dispatched.is_set() else "stdin_failed")

            diagnostics = set()

            def read_diagnostics():
                with child.stderr:
                    for line in iter(lambda: child.stderr.readline(8192), ""):
                        if ("failed to initialize in-process app-server client" in line
                                and ("Operation not permitted" in line or "Permission denied" in line)):
                            diagnostics.add("restricted startup")

            done = threading.Event()

            def watch_cancel():
                while not done.wait(0.05):
                    if cancel.is_set():
                        if child.poll() is None:
                            self.cancel(child)
                        return

            watcher = threading.Thread(target=watch_cancel, daemon=True) if cancel is not None else None
            writer = threading.Thread(target=write_prompt, daemon=True)
            stderr = threading.Thread(target=read_diagnostics, daemon=True)
            finished = False
            completed = False
            failed = False
            try:
                stderr.start()
                writer.start()
                if watcher:
                    watcher.start()
                for line in child.stdout:
                    event = decode_event(line) if timing is None else decode_event(line, timing)
                    if event is None:
                        continue
                    completed |= event.kind == "completed"
                    failed |= event.kind == "failed"
                    yield event
                result = child.wait()
                if timing is not None:
                    capture(timing, "mark", "process_exit")
                finished = True
                writer.join()
                yield Event("prompt_dispatched" if prompt_dispatched.is_set() else "prompt_dispatch_failed")
                stderr.join()
                if cancel is not None and cancel.is_set():
                    raise KeyboardInterrupt
                if "restricted startup" in diagnostics and (result or not completed):
                    raise ProviderError("Codex could not initialize its app-server: operation not permitted. "
                                        "Check the parent terminal's runtime restrictions with codex doctor.")
                if result or failed or not completed:
                    raise ProviderError(f"Codex did not complete the turn (exit {result}). "
                                        "Use codex doctor for provider diagnostics.")
            finally:
                done.set()
                if watcher and watcher.ident is not None:
                    watcher.join()
                try:
                    if not finished:
                        self.cancel(child)
                        if timing is not None and child.poll() is not None:
                            capture(timing, "mark", "process_exit")
                finally:
                    if writer.ident is not None:
                        writer.join()
                    if stderr.ident is not None:
                        stderr.join()


def decode_event(line: str, timing=None) -> Optional[Event]:
    try:
        data = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    if timing is not None:
        capture(timing, "event", data)
    kind = data.get("type")
    if kind == "thread.started":
        sid = thread_id(data.get("thread_id"))
        return Event("thread", sid) if sid else None
    if kind == "item.completed":
        item = data.get("item")
        if isinstance(item, dict) and item.get("type") == "agent_message":
            text = item.get("text")
            if isinstance(text, str):
                return Event("message", text)
    if kind == "turn.completed":
        raw = data.get("usage")
        usage = ({key: raw[key] for key in ("input_tokens", "cached_input_tokens",
                                          "output_tokens", "reasoning_output_tokens")
                  if type(raw.get(key)) is int and raw[key] >= 0}
                 if isinstance(raw, dict) else {})
        return Event("completed", usage=usage or None)
    if kind in ("turn.failed", "error"):
        return Event("failed")
    return None


class Claude(Provider):
    executable = "claude"
    label = "Anthropic Claude Code"
    capabilities = Provider.capabilities | {"native metadata"}
    login_args = ("auth", "login", "--claudeai")
    auth_env = frozenset({"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                          "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK",
                          "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
                          "ANTHROPIC_PROFILE", "ANTHROPIC_FEDERATION_RULE_ID",
                          "ANTHROPIC_ORGANIZATION_ID", "ANTHROPIC_IDENTITY_TOKEN_FILE"})

    def status(self, root: Path) -> str:
        result = self._probe(root, "auth", "status", "--json")
        if _unsupported_account_command(result):
            return UNSUPPORTED_AUTH
        try:
            data = json.loads(result.stdout)
        except (ValueError, RecursionError):
            return "authentication status unavailable"
        if not isinstance(data, dict):
            return "authentication status unavailable"
        if result.returncode == 1 and data.get("loggedIn") is False:
            return "signed out"
        if result.returncode != 0 or data.get("loggedIn") is not True:
            return "authentication status unavailable"
        if data.get("authMethod") != "claude.ai" or data.get("apiProvider") != "firstParty":
            return "other or unrecognized authentication"
        tier = data.get("subscriptionType")
        if not isinstance(tier, str) or tier.lower() not in {
            "free", "pro", "max", "ultra", "team", "enterprise",
        }:
            return "Claude account signed in; subscription unverified"
        expires = data.get("loginExpiresAt")
        if expires is not None:
            try:
                if datetime.fromisoformat(expires.replace("Z", "+00:00")) <= datetime.now(timezone.utc):
                    return "account sign-in expired"
            except (TypeError, ValueError, AttributeError):
                return "authentication expiry unavailable"
        return "account signed in"

    def start(self, root: Path, model: Optional[str], *, context: Optional[str] = None) -> int:
        self._check_account(root)
        args = self.model_args(model)
        if context:
            args += ("--append-system-prompt", context)
        return self._native(root, args)

    def resume(self, root: Path, model: Optional[str]) -> int:
        self._check_account(root)
        return self._native(root, ("--resume",) + self.model_args(model))


def providers() -> dict:
    return {"codex": Codex(), "claude": Claude()}
