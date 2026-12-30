"""In-process delivery contract for trusted local executors. No hook registration."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from subprocess import CompletedProcess
from time import perf_counter_ns

from .. import store


@dataclass(frozen=True)
class Execution:
    provider: str
    version: str
    workspace: Path
    session: str
    call: str
    command: str


@dataclass(frozen=True)
class ExecutionReceipt:
    execution: Execution
    status: int
    stdout_sha256: str
    stderr_sha256: str

    @classmethod
    def from_completed(cls, execution: Execution, completed: CompletedProcess):
        """Call inside the trusted runner with its actual captured process result.

        Hook payloads and serialized receipts are not trusted inputs to this API.
        The runner owns execution identity and must never manufacture completion.
        """
        command = execution.command.removesuffix(" 2>&1")
        if (not isinstance(completed.args, (tuple, list))
                or tuple(completed.args) != tuple(command.split())
                or type(completed.returncode) is not int
                or not isinstance(completed.stdout, bytes) or not isinstance(completed.stderr, bytes)):
            raise ValueError("Completion must match the executed command and contain both byte streams.")
        return cls(execution, completed.returncode, sha256(completed.stdout).hexdigest(),
                   sha256(completed.stderr).hexdigest())

    def matches(self, execution, stdout, stderr):
        return (self.execution == execution and self.stdout_sha256 == sha256(stdout).hexdigest()
                and self.stderr_sha256 == sha256(stderr).hexdigest())


@dataclass(frozen=True)
class DeliveryPolicy:
    mode: str = "disabled"
    verified_boundaries: frozenset[tuple[str, str, str]] = frozenset()

    def allows(self, execution, boundary):
        return ((execution.provider, execution.version, boundary) in self.verified_boundaries
                and self.mode in ("observe", "replace"))


@dataclass(frozen=True)
class Candidate:
    receipt: ExecutionReceipt
    boundary: str
    stdout: str
    sha256: str
    recovery: Path


def approve_candidate(receipt, boundary, stdout, recovery):
    """Seal the exact candidate returned by the retention and recovery assessor."""
    return Candidate(receipt, boundary, stdout, sha256(stdout.encode()).hexdigest(), recovery)


def check_delivery(candidate, receipt, execution, stdout, stderr, policy):
    """Recheck approval and recovery immediately before assembling a response."""
    if policy.mode != "replace" or not policy.allows(execution, candidate.boundary):
        return "replacement_disabled", None
    if candidate.receipt != receipt or not receipt.matches(execution, stdout, stderr):
        return "execution_mismatch", None
    if type(receipt.status) is not int or receipt.status != 0:
        return "nonzero_exit", None
    if sha256(candidate.stdout.encode()).hexdigest() != candidate.sha256:
        return "candidate_mismatch", None
    started = perf_counter_ns()
    path = candidate.recovery
    directory = store.runtime_dir(execution.workspace, "spill")
    try:
        # Match the content-addressed spill to this execution and re-read at the gate.
        valid = (path == directory / (receipt.stdout_sha256[:24] + ".txt")
                 and not directory.is_symlink() and not path.is_symlink()
                 and path.is_file() and store.owner_only(directory) and store.owner_only(path)
                 and path.stat().st_size == len(stdout) and path.read_bytes() == stdout)
    except OSError:
        valid = False
    return (None if valid else "recovery_unverified"), perf_counter_ns() - started
