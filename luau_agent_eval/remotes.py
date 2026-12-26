"""Syntactic evidence for validation and throttling in one server callback."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .syntax import Syntax

_ECONOMY = re.compile(
    r"coin|gold|cash|money|balance|credit|currency|damage|reward|gems?", re.IGNORECASE
)
_LIMIT = re.compile(
    r"ratelimit|throttle|cooldown|debounce|busy|tryconsume|allowrequest|canfire|caninvoke|canrequest",
    re.IGNORECASE,
)
_TIME = re.compile(
    r"last|next|time|stamp|tick|clock|now|interval|elapsed|cooldown|budget|tokens", re.IGNORECASE
)
_COMPARE = {"<", "<=", ">", ">="}


@dataclass(frozen=True)
class Guard:
    start: int
    stop: int
    branch_end: int
    returns: bool


def _guards(s: Syntax, body: list[int]) -> list[Guard]:
    checks = []
    for i in body:
        if s.at(i) == "assert" and s.global_call(i):
            checks.append(Guard(i + 2, s.end[i + 1], len(s.words), False))
        elif s.at(i) in {"if", "elseif"}:
            block = i if s.at(i) == "if" else s.scope[i]
            end = s.end.get(block, i)
            then = next((j for j in range(i + 1, end) if s.at(j) == "then"), None)
            if then is None:
                continue
            branch = next(
                (
                    j
                    for j in range(then + 1, end)
                    if s.scope[j] == block and s.at(j) in {"else", "elseif"}
                ),
                end,
            )
            checks.append(Guard(i + 1, then, branch, s.at(then + 1) == "return"))
    return checks


def _rate_limited(s: Syntax, player: str, guards: list[Guard], body: list[int]) -> bool:
    writes = {
        s.at(i)
        for i in body
        if s.at(i + 1) == "["
        and s.at(i + 2) == player
        and s.at(s.end.get(i + 1, -2) + 1) in {"=", "+=", "-="}
    }
    # A cooldown after a mutation or a call that performs work is too late.
    first_work = next(
        (
            i
            for i in body
            if s.at(i) in {"+=", "-="}
            or (
                s.call(i)
                and s.at(i).isidentifier()
                and s.at(i)
                not in {
                    "if",
                    "elseif",
                    "return",
                    "not",
                    "or",
                    "and",
                    "typeof",
                    "type",
                    "assert",
                    "tick",
                    "time",
                    "clock",
                    "GetServerTimeNow",
                    "GetAttribute",
                }
                and not any(g.start <= i < g.stop for g in guards)
            )
        ),
        len(s.words),
    )
    for guard in guards:
        if guard.start > first_work:
            break
        check = s.words[guard.start : guard.stop]
        timed = any(w in _COMPARE for w in check) and any(
            _TIME.search(w) for w in check if w.isidentifier()
        )
        for i in range(guard.start, guard.stop):
            name = s.at(i)
            if not name.isidentifier():
                continue
            if (
                s.call(i)
                and player in check
                and (
                    _LIMIT.search(name)
                    or name.lower() in {"allow", "consume", "tryacquire", "checkrate"}
                    or (s.at(i - 1) in {".", ":"} and _LIMIT.search(s.at(i - 2)))
                )
            ):
                return True
            if name in writes and s.at(i + 1) == "[" and (_LIMIT.search(name) or timed):
                return True
            # A timestamp may be cached in a local before the check.
            if timed and writes and (ref := s.binding(i)) is not None and s.at(ref) in writes:
                return True
    return False


def _direct_award(s: Syntax, i: int) -> bool:
    if s.at(i - 2) == "TakeDamage":
        return True
    if s.at(i - 4) == "SetAttribute" and _ECONOMY.search(s.at(i - 2)):
        return True
    return s.at(i - 1) in {"+=", "=", "+"} and any(
        _ECONOMY.search(word) for word in s.words[max(0, i - 6) : i - 1] if word.isidentifier()
    )


def _unchecked(s: Syntax, param: int, uses: list[int], guards: list[Guard]) -> bool:
    # Positive checks only cover their own branch. A fail-fast negative
    # comparison or assert can cover subsequent uses in the callback.
    name = s.at(param)
    kind, valid_until = None, -1
    lower = upper = -1
    for i in uses:
        if s.at(i - 1) in {".", ":"} or s.declaration(i) != (param, -1):
            continue
        guard = next((g for g in guards if g.start <= i < g.stop), None)
        if guard:
            op, literal = s.at(i + 1), s.at(i + 2)
            if s.at(i - 2) in {"typeof", "type"} and s.at(i - 1) == "(" and s.at(i + 1) == ")":
                op, literal = s.at(i + 2), s.at(i + 3)
                if op not in {"==", "~="}:
                    op, literal = s.at(i - 3), s.at(i - 4)
            if literal.startswith('"') and op in {"==", "~="}:
                if op == "==" or guard.returns:
                    kind = literal if s.at(i - 1) == "(" else '"string"'
                    valid_until = guard.branch_end if op == "==" else len(s.words)
                continue
            if s.at(i + 1) in _COMPARE or s.at(i - 1) in _COMPARE:
                if i >= valid_until:
                    return True
                left = s.at(i + 1) in _COMPARE
                sign = s.at(i + 1) if left else s.at(i - 1)
                until = len(s.words) if guard.returns else guard.branch_end
                if (sign.startswith("<") == left) == guard.returns:
                    lower = until
                else:
                    upper = until
                continue
            if (
                s.at(i + 1) in {"==", "~="}
                and s.at(i + 2) == name
                or (s.at(i - 1) in {"==", "~="} and s.at(i - 2) == name)
            ):
                continue  # NaN guard
        if _direct_award(s, i) or i >= valid_until:
            return True
        if kind == '"number"' and i >= min(lower, upper):
            return True
    return False


def remote_issues(s: Syntax, fn: int) -> tuple[list[str], bool]:
    """Return unchecked used parameters and whether the throttle appears absent."""
    args = [start for start, _ in s.args(s.functions[fn])]
    body = s.body(fn)
    guards = _guards(s, body)
    # Include captured parameters, but never credit a guard in a nested closure.
    start, stop = s.end[s.functions[fn]] + 1, s.end.get(fn, len(s.words))
    unchecked = []
    for param in args[1:]:
        uses = [i for i in s.positions[s.at(param)] if start <= i < stop]
        if _unchecked(s, param, uses, guards):
            unchecked.append(s.at(param))
    return unchecked, not _rate_limited(s, s.at(args[0]) if args else "", guards, body)
