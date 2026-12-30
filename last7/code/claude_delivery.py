"""Offline-only assembly of a Claude Bash PostToolUse replacement."""

from collections.abc import Mapping
from pathlib import Path

from ..reduce import MAX_SPILL_FILE
from .delivery import DeliveryPolicy, Execution, ExecutionReceipt, approve_candidate, check_delivery
from .observation import _assess_unittest

BOUNDARY = "bash_post_tool_use"
_RESPONSE_FIELDS = {"stdout", "stderr", "interrupted", "isImage"}


def prepare_bash_replacement(root: Path, payload: object, *, task: str, receipt=None,
                             policy=DeliveryPolicy(), critical=(), mission=None, events=(),
                             usage_sample=None):
    """Return a proposed hook response and telemetry without delivering either."""
    def decline(reason):
        return None, {"mode": "offline_adapter", "reason": reason, "raw_fallback": True,
                      "candidate_bytes": None, "replacement_stdout_bytes": None,
                      "delivered_bytes": None}

    if policy.mode not in ("observe", "replace"):
        return decline("replacement_disabled")
    if not isinstance(receipt, ExecutionReceipt) or type(receipt.status) is not int:
        return decline("exit_status_unavailable")
    if receipt.status:
        return decline("nonzero_exit")
    if not isinstance(payload, Mapping) or not isinstance(task, str):
        return decline("malformed_payload")
    if payload.get("hook_event_name") != "PostToolUse" or payload.get("tool_name") != "Bash":
        return decline("unsupported_event")
    if any(not isinstance(payload.get(key), str) or not payload[key]
           for key in ("session_id", "tool_use_id", "cwd")):
        return decline("missing_event_identity")
    try:
        root = root.resolve(strict=True)
        cwd = Path(payload["cwd"])
        if not cwd.is_absolute() or cwd.resolve(strict=True) != root or not root.is_dir():
            return decline("workspace_mismatch")
    except (OSError, RuntimeError, ValueError):
        return decline("workspace_unavailable")

    tool_input = payload.get("tool_input")
    response = payload.get("tool_response")
    if (not isinstance(tool_input, Mapping) or not isinstance(tool_input.get("command"), str)
            or not isinstance(response, dict) or set(response) != _RESPONSE_FIELDS
            or not isinstance(response["stdout"], str) or not isinstance(response["stderr"], str)
            or response["interrupted"] is not False or response["isImage"] is not False):
        return decline("unsupported_result_shape")
    if len(response["stdout"]) > MAX_SPILL_FILE:
        return decline("invalid_size")
    try:
        raw = response["stdout"].encode("utf-8")
        stderr = response["stderr"].encode("utf-8")
    except UnicodeError:
        return decline("invalid_encoding")

    execution = Execution("claude", receipt.execution.version, root, payload["session_id"],
                          payload["tool_use_id"], tool_input["command"])
    if not policy.allows(execution, BOUNDARY):
        return decline("provider_boundary_unverified")
    if not receipt.matches(execution, raw, stderr):
        return decline("execution_mismatch")

    report, candidate, recovery = _assess_unittest(
        root, raw, task=task, command=tool_input["command"].removesuffix(" 2>&1"),
        status=receipt.status, critical=critical, mission=mission, events=events,
        usage_sample=usage_sample,
    )
    report.update(mode="offline_adapter", replacement_stdout_bytes=None, delivered_bytes=None,
                  delivery_recheck_ns=None)
    if candidate is None:
        return None, report

    if policy.mode == "observe":
        report.update(reason="observe_only", raw_fallback=True)
        return None, report

    approved = approve_candidate(receipt, BOUNDARY, candidate, recovery)
    reason, elapsed = check_delivery(approved, receipt, execution, raw, stderr, policy)
    report["delivery_recheck_ns"] = elapsed
    if reason:
        report.update(reason=reason, raw_fallback=True)
        return None, report
    report["replacement_stdout_bytes"] = report["candidate_bytes"]
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                   "updatedToolOutput": {**response, "stdout": approved.stdout}}}, report
