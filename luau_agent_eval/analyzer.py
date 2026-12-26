"""File-local checks over the token index. No Roblox runtime or project execution."""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from .remotes import remote_issues
from .rules import RULES, Finding
from .syntax import Syntax

_DATA = {"GetAsync", "SetAsync", "UpdateAsync", "IncrementAsync", "RemoveAsync", "GetSortedAsync"}
_NETWORK = {"GetAsync", "PostAsync", "RequestAsync"}
_YIELD = {"Wait", "WaitForChild", "InvokeServer", "InvokeClient", "ComputeAsync"} | _DATA | _NETWORK
_ECONOMY = re.compile(
    r"coins?|cash|balance|currency|money|inventory|items?|gold|gems?|wallet|credits?|xp\b",
    re.IGNORECASE,
)
_CLASSES = {
    '"Part"',
    '"BasePart"',
    '"Model"',
    '"Player"',
    '"Humanoid"',
    '"Tool"',
    '"Folder"',
    '"ModuleScript"',
    '"RemoteEvent"',
    '"MeshPart"',
    '"TextLabel"',
    '"ScreenGui"',
}
_FRAMES = {"Heartbeat", "RenderStepped", "Stepped", "PreRender", "PreSimulation", "PostSimulation"}


def _context(path: str) -> str:
    name = PurePosixPath(path.replace("\\", "/").lower())
    for kind in ("server", "client"):
        if name.stem.endswith("." + kind):
            return kind
    if {"serverscriptservice", "server"} & set(name.parts):
        return "server"
    if {"starterplayerscripts", "startercharacterscripts", "client"} & set(name.parts):
        return "client"
    return "unknown"


def _yielding(s: Syntax, i: int) -> bool:
    return s.call(i) and (
        (s.at(i) == "wait" and (s.at(i - 2) == "task" or s.global_call(i)))
        or (s.at(i - 1) == ":" and s.at(i) in _YIELD)
        or (s.at(i - 2) == "coroutine" and s.at(i) == "yield")
    )


def _service(s: Syntax, i: int) -> tuple[str, str]:
    """Infer a receiver and a store name, including local GetService aliases."""
    receiver = s.at(i - 2)
    ref = i - 2
    if receiver == ")":
        ref = s.begin.get(ref, -1) - 1
    elif ref >= 0:
        value = s.binding(ref)
        if value is not None and value >= 0:
            ref = value
            while s.at(ref + 1) in {".", ":"}:
                ref += 2
                if s.call(ref) and s.at(s.end[ref + 1] + 1) == ":":
                    ref = s.end[ref + 1]
    member = s.at(ref)
    if member in {"GetDataStore", "GetOrderedDataStore"}:
        return "store", s.at(ref + 2).strip('"')
    if member in {"GetHashMap", "GetSortedMap", "GetQueue"}:
        return "memory", ""
    if (member == "GetService" and s.at(ref + 2) == '"HttpService"') or (
        receiver.lower() in {"http", "httpservice", "https"} or member == "HttpService"
    ):
        return "http", ""
    return "unknown", ""


def _managed(s: Syntax, i: int, disconnects: set[tuple[str, int | None]]) -> bool:
    """Recognize assignment, return and ownership transfer for ordinary signal chains."""
    if s.at(i - 2) in {"PlayerRemoving", "Destroying"}:
        return True
    if s.at(s.end[i + 1] + 2) in {"Disconnect", "disconnect"}:
        return True
    first = i - 2
    while first >= 0:
        if s.at(first) in {")", "]"}:
            first = s.begin.get(first, first) - 1
        elif s.at(first - 1) in {".", ":"}:
            first -= 2
        else:
            break
    before = s.at(first - 1)
    if before in {"return", "(", ",", "{"}:
        return True
    if before == "=":
        key = s.at(first - 2)
        return (
            key == "]"
            or (key, s.binding(first - 2)) in disconnects
            or s.at(first - 3) == "."
            or any(
                s.at(j - 1) == "return"
                or (s.at(j - 1) in {"(", ","} and s.at(j - 2) in {"Add", "GiveTask", "Insert"})
                for j in s.positions[key]
                if j > i
            )
        )
    return False


def _dynamic_require(s: Syntax, i: int) -> bool:
    arg = i + 2
    if arg >= len(s.words):
        return False
    name = s.at(arg)
    if name.isidentifier() and s.at(arg + 1) == ")":
        value = s.binding(arg)
        if value is not None and value >= 0:
            arg = value
        elif name.lower() in {"assetid", "moduleid"}:
            return True
    return s.at(arg)[:1].isdigit() or s.at(arg) == "tonumber"


class Audit:
    def __init__(self, syntax: Syntax, path: str):
        self.s = syntax
        self.path = path
        self.findings: list[Finding] = []
        self.protected: set[int] = set()
        self.disconnects: set[tuple[str, int | None]] = set()
        self.unbound: set[tuple[str, ...]] = set()
        self.manager = False
        self.shutdown = False
        self.write: int | None = None

    def emit(self, code: str, i: int, detail: str = "") -> None:
        token = self.s.tokens[i] if i >= 0 else None
        self.findings.append(
            Finding(
                code,
                self.path,
                token.line if token else 1,
                token.column if token else 1,
                detail or RULES[code].title,
            )
        )

    def _index(self) -> None:
        s = self.s
        for i, word in enumerate(s.words):
            if word in {"pcall", "xpcall"} and s.global_call(i):
                self._protect(i + 2)
            if s.at(i - 1) != ":" or not s.call(i):
                continue
            if word in {"Disconnect", "disconnect"} and i >= 2:
                self.disconnects.add((s.at(i - 2), s.binding(i - 2)))
            elif word == "UnbindFromRenderStep":
                if args := s.args(i + 1):
                    self.unbound.add(tuple(s.words[slice(*args[0])]))
            elif word == "BindToClose" and s.at(i - 2) == "game":
                fn = s.callback(i + 2)
                self.shutdown |= (fn is not None and bool(s.body(fn))) or (
                    fn is None and s.at(i + 2).isidentifier()
                )
            elif word in {"GetDataStore", "GetOrderedDataStore"}:
                self.manager = True

    def _protect(self, arg: int) -> None:
        s = self.s
        fn = s.callback(arg)
        if fn is None:
            return
        # A named helper may also be called directly outside pcall.
        if fn == arg or not any(s.call(j) and s.binding(j) == fn for j in s.positions[s.at(arg)]):
            self.protected.add(fn)

    def _busy_loop(self, i: int) -> bool:
        s = self.s
        if s.words[i + 1 : i + 3] != ["true", "do"] or i + 2 not in s.end:
            return False
        return not any(
            s.owner[j] == s.owner[i] and (s.at(j) in {"return", "break"} or _yielding(s, j))
            for j in range(i + 3, s.end[i + 2])
        )

    def _remote(self, i: int, fn: int) -> None:
        unchecked, missing = remote_issues(self.s, fn)
        if unchecked:
            self.emit("SEC001", i, "Unchecked remote input: " + ", ".join(unchecked))
        if missing:
            event = "OnServerInvoke" if self.s.at(i) == "OnServerInvoke" else "OnServerEvent"
            self.emit("SEC002", i, f"No server rate limit on {event}")

    def _frames(self, fn: int) -> None:
        s = self.s
        body = s.body(fn)
        throttled = False
        for i in body:
            if s.at(i) == "if":
                window = s.words[i : min(i + 22, s.end.get(i, i + 22))]
                throttled |= any(w in {"<", ">", "<=", ">=", "%"} for w in window) and any(
                    re.search(
                        "elapsed|interval|accum|clock|last|tick|timer|cooldown|frame|delta|^dt$",
                        w,
                        re.IGNORECASE,
                    )
                    for w in window
                    if w.isidentifier()
                )
            if s.at(i) == "new" and s.at(i - 2) == "Instance" and s.call(i):
                if not throttled:
                    self.emit("PERF003", i, "Instance allocation in frame callback")
            elif s.at(i) == "FindFirstChild" and s.call(i):
                args = s.args(i + 1)
                if len(args) >= 2 and s.at(args[1][0]) == "true" and not throttled:
                    self.emit("PERF003", i, "Recursive search in frame callback")

    def _io(self, i: int, args: list[tuple[int, int]], *, protected: bool = False) -> None:
        s = self.s
        method = s.at(i)
        kind, store = _service(s, i)
        protected |= s.owner[i] in self.protected
        if kind == "memory":
            return
        if kind == "http" or method in {"PostAsync", "RequestAsync"}:
            if not protected:
                self.emit("SEC004", i, f"HTTP {method} without pcall")
            return
        if not protected:
            self.emit("DS001", i, f"DataStore {method} without pcall")
        if method in {"SetAsync", "UpdateAsync", "IncrementAsync"} and self.write is None:
            self.write = i
        if len(args) < 2:
            return
        start, stop = args[1]
        if method == "SetAsync":
            if s.at(start) == "nil":
                self.emit("DS005", start)
            elif any(
                _ECONOMY.search(word) for word in [store, s.at(i - 2), *s.words[args[0][0] : stop]]
            ):
                self.emit("DS002", i)
        elif method == "UpdateAsync" and (fn := s.callback(start)) is not None:
            for j in s.body(fn):
                if _yielding(s, j):
                    self.emit("DS004", j)

    def _children(self, i: int) -> None:
        s = self.s
        after = s.end[i + 1] + 1
        if s.at(after) == "[" and s.at(s.end.get(after, -2) + 1) == "=":
            self.emit("PERF005", i)

    def _snapshot_mutation(self, i: int) -> None:
        s = self.s
        args = s.args(i + 1)
        if not args:
            return
        start, stop = args[0]
        if s.at(stop - 3) == "GetChildren" and s.at(stop - 1) == ")":
            if s.at(i) != "remove" or s.at(i - 3) not in {"=", "return", "(", ","}:
                self.emit("PERF005", stop - 3)
            return
        if s.at(i) != "remove" or stop != start + 1:
            return
        ref = s.binding(start)
        if ref is None or ref < 0 or s.at(ref + 2) != "GetChildren":
            return
        # Removing from a saved list is fine, except during forward traversal.
        block = s.scope[i]
        while block >= 0 and s.at(block) != "function":
            if s.at(block) == "do" and (
                s.words[max(0, block - 5) : block] == ["in", "ipairs", "(", s.at(start), ")"]
                or s.words[max(0, block - 2) : block] == ["in", s.at(start)]
            ):
                self.emit("PERF005", i)
                break
            block = s.scope[block]

    def run(self) -> list[Finding]:
        s = self.s
        self._index()
        if not s.strict:
            self.emit("TYPE001", -1)
        server = _context(self.path) == "server"
        for i, word in enumerate(s.words):
            if word == "LocalPlayer" and server and s.at(i - 1) == ".":
                self.emit("LIFE002", i)
            elif word == "any" and s.at(i - 1) == "::":
                self.emit("TYPE002", i)
            elif (
                word == "OnServerInvoke"
                and s.at(i + 1) == "="
                and (fn := s.callback(i + 2)) is not None
            ):
                self._remote(i, fn)
            elif word == "while" and self._busy_loop(i):
                self.emit("PERF004", i)
            elif (
                word == "loadstring"
                and s.at(i + 1).startswith('"')
                and s.at(i - 1) not in {".", ":"}
                and s.binding(i) is None
            ):
                self.emit("SEC003", i)
            if not s.call(i):
                continue
            if (
                word in {"pcall", "xpcall"}
                and s.global_call(i)
                and s.at(i + 3) == "."
                and s.at(i + 5) == ","
            ):
                # Direct method form: pcall(store.SetAsync, store, key, value).
                if s.at(i + 4) in _DATA | _NETWORK:
                    skip = 2 if word == "pcall" else 3
                    self._io(i + 4, s.args(i + 1)[skip:], protected=True)
            elif s.at(i - 1) == "." and word in _DATA | _NETWORK and s.at(i + 2) == s.at(i - 2):
                self._io(i, s.args(i + 1)[1:])
            elif s.at(i - 1) == ":":
                if word in {"connect", "disconnect"} or (
                    word == "wait"
                    and (
                        s.at(i - 2) in _FRAMES
                        or s.at(i - 2).lower().endswith(("signal", "event", "changed", "added"))
                    )
                ):
                    self.emit("LIFE004", i)
                if word in {"Connect", "connect", "ConnectParallel"}:
                    if not _managed(s, i, self.disconnects):
                        self.emit("LIFE001", i)
                    if (fn := s.callback(i + 2)) is not None:
                        signal = s.at(i - 2)
                        ref = s.binding(i - 2) if i >= 2 else None
                        if ref is not None and ref >= 0 and s.at(ref + 1) == ".":
                            signal = s.at(ref + 2)
                        if signal == "OnServerEvent":
                            self._remote(i - 2, fn)
                        elif signal in _FRAMES:
                            self._frames(fn)
                elif word == "BindToRenderStep":
                    if (args := s.args(i + 1)) and tuple(
                        s.words[slice(*args[0])]
                    ) not in self.unbound:
                        self.emit("LIFE003", i)
                elif word == "InvokeClient":
                    self.emit("SEC005", i)
                elif word in _DATA or word in _NETWORK:
                    self._io(i, s.args(i + 1))
                elif word == "GetChildren":
                    self._children(i)
            elif (
                word in {"remove", "clear", "insert"}
                and s.at(i - 2) == "table"
                and s.at(i - 1) == "."
            ):
                self._snapshot_mutation(i)
            elif (
                word == "new"
                and s.words[max(0, i - 2) : i] == ["Instance", "."]
                and s.binding(i - 2) is None
            ):
                args = s.args(i + 1)
                if len(args) == 2 and s.at(args[1][0]) != "nil":
                    self.emit("PERF002", i)
            elif word in {"wait", "spawn", "delay"} and s.global_call(i):
                self.emit("PERF001", i, f"Use task.{word} instead of {word}")
            elif word in {"loadstring", "require"} and s.global_call(i):
                if word == "loadstring" or _dynamic_require(s, i):
                    self.emit("SEC003", i)
            elif word == "typeof" and s.global_call(i):
                after = s.end[i + 1] + 1
                if s.at(after) in {"==", "~="} and s.at(after + 1) in _CLASSES:
                    self.emit("TYPE003", i)
        if (
            self.write is not None
            and not self.shutdown
            and (
                self.manager
                or re.search(
                    "datastore|datamanager|profilemanager",
                    PurePosixPath(self.path).name,
                    re.IGNORECASE,
                )
            )
        ):
            self.emit("DS003", self.write)
        return sorted(set(self.findings), key=lambda f: (f.line, f.column, f.rule_id))


def analyze(source: str, path: str = "input.luau") -> list[Finding]:
    """Return findings ordered by one-based line, Unicode column, and stable rule ID."""
    return Audit(Syntax(source), path).run()
