"""Stable rule IDs, diagnostic levels and fixes shared by all reporters."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Rule:
    id: str
    category: str
    severity: str
    title: str
    fix: str


@dataclass(frozen=True, slots=True)
class Finding:
    rule_id: str
    path: str
    line: int
    column: int
    message: str

    @property
    def rule(self) -> Rule:
        return RULES[self.rule_id]

    @property
    def severity(self) -> str:
        return self.rule.severity


_CATALOG = (
    Rule(
        "SEC001",
        "security",
        "error",
        "Unchecked remote payload",
        "Check each input at runtime, reject invalid ranges and compute rewards or damage on the server.",
    ),
    Rule(
        "SEC002",
        "security",
        "warning",
        "Remote without a rate limit",
        "Reject excess requests with a per-player server cooldown or token bucket before doing work.",
    ),
    Rule(
        "SEC003",
        "security",
        "error",
        "Dynamic code loading",
        "Replace runtime code or asset IDs with a reviewed local ModuleScript.",
    ),
    Rule(
        "SEC004",
        "security",
        "warning",
        "Unguarded HTTP request",
        "Use pcall, handle transport failures and check the response before decoding.",
    ),
    Rule(
        "SEC005",
        "security",
        "warning",
        "Server waits on a client",
        "Prefer an asynchronous RemoteEvent with a server-owned deadline.",
    ),
    Rule(
        "DS001",
        "datastore",
        "error",
        "Unguarded DataStore operation",
        "Wrap the call in pcall and handle failure separately from an absent key.",
    ),
    Rule(
        "DS002",
        "datastore",
        "error",
        "Non-atomic economy write",
        "Merge the change with the latest stored value in UpdateAsync.",
    ),
    Rule(
        "DS003",
        "datastore",
        "warning",
        "Missing shutdown flush",
        "Use game:BindToClose to flush outstanding changes before shutdown.",
    ),
    Rule(
        "DS004",
        "datastore",
        "error",
        "Yield inside UpdateAsync transform",
        "Finish yielding work before UpdateAsync and keep the transform pure.",
    ),
    Rule(
        "DS005",
        "datastore",
        "error",
        "SetAsync cannot store nil",
        "Remove a key explicitly with RemoveAsync inside pcall.",
    ),
    Rule(
        "PERF001",
        "performance",
        "warning",
        "Legacy scheduler",
        "Use task.wait, task.spawn or task.delay instead of legacy globals.",
    ),
    Rule(
        "PERF002",
        "performance",
        "warning",
        "Instance parented during construction",
        "Set properties first and assign Parent last.",
    ),
    Rule(
        "PERF003",
        "performance",
        "warning",
        "Expensive per-frame work",
        "Cache lookups, pool instances or throttle the frame callback.",
    ),
    Rule(
        "PERF004",
        "performance",
        "error",
        "Non-yielding infinite loop",
        "Yield with task.wait, wait for a signal or add a termination condition.",
    ),
    Rule(
        "PERF005",
        "performance",
        "warning",
        "GetChildren snapshot mutation",
        "Change the hierarchy explicitly, or filter a saved snapshot without forward removals.",
    ),
    Rule(
        "LIFE001",
        "lifecycle",
        "warning",
        "Unmanaged event connection",
        "Keep and disconnect the connection at teardown, transfer ownership or use Once.",
    ),
    Rule(
        "LIFE002",
        "lifecycle",
        "error",
        "LocalPlayer in server code",
        "Use the Player supplied to the server callback, not Players.LocalPlayer.",
    ),
    Rule(
        "LIFE003",
        "lifecycle",
        "warning",
        "Unpaired render binding",
        "UnbindFromRenderStep with the same key when the effect ends.",
    ),
    Rule(
        "LIFE004",
        "lifecycle",
        "warning",
        "Legacy signal method",
        "Use Connect, Disconnect or Wait with the current capitalization.",
    ),
    Rule(
        "TYPE001",
        "typing",
        "note",
        "Missing --!strict header",
        "Add --!strict before code and resolve the type diagnostics.",
    ),
    Rule(
        "TYPE002",
        "typing",
        "warning",
        "Unchecked cast to any",
        "Keep the value unknown and narrow it before use.",
    ),
    Rule(
        "TYPE003",
        "typing",
        "warning",
        "Class name compared to typeof",
        "Check typeof(value) == 'Instance' and then call value:IsA(className).",
    ),
)
RULES = {rule.id: rule for rule in _CATALOG}
