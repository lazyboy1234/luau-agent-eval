"""A non-executing Luau token index. Not a compiler or a full Luau grammar."""

from __future__ import annotations

import re
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass

_LONG = re.compile(r"\[(=*)\[")
_TOKEN = re.compile(
    r"[A-Za-z_]\w*|0[xX][\da-fA-F_]+|0[bB][01_]+|\d[\d_]*(?:\.(?!\.)[\d_]*)?(?:[eE][+-]?\d+)?"
    r"|\.\.\.|\.\.=|\.\.|::|->|[+*/%^<>=~-]=|\S",
    re.ASCII,
)
_SPACE = re.compile(r"\s+")
_OPEN = {"(": ")", "[": "]", "{": "}"}
_EXPR_PREFIX = {"=", "return", "(", "[", "{", ",", "and", "or", "+", "-", "*", "/"}


@dataclass(frozen=True, slots=True)
class Token:
    word: str
    line: int
    column: int


def lex(source: str) -> tuple[list[Token], bool, bool]:
    """Preserve coordinates and string arguments, ignoring comment and string contents as code."""
    tokens: list[Token] = []
    offset = 0
    line = 1
    start = 0
    valid = True
    strict = False
    # Each live interpolated string has a brace depth, zero in its text segments.
    templates: list[int] = []
    while offset < len(source):
        char = source[offset]
        word = None
        end = offset + 1
        if templates and templates[-1] == 0:
            if char == "`":
                templates.pop()
            elif char == "{":
                templates[-1] = 1
                word = "{"
            elif char == "\\":
                end += 1
        elif char == "`":
            templates.append(0)
            word = '"<template>"'
        elif space := _SPACE.match(source, offset):
            end = space.end()
        elif source.startswith("--", offset) or char == "[":
            comment = char == "-"
            opening = _LONG.match(source, offset + (2 if comment else 0))
            if opening:
                closing = "]" + opening[1] + "]"
                position = source.find(closing, opening.end())
                if position < 0:
                    valid = False
                    end = len(source)
                else:
                    end = position + len(closing)
                if not comment:
                    word = '"' + source[opening.end() : position] + '"'
            elif comment:
                end = source.find("\n", offset)
                if end < 0:
                    end = len(source)
                if not tokens:
                    directive = source[offset:end].strip()
                    if directive in {"--!strict", "--!nonstrict", "--!nocheck"}:
                        strict = directive == "--!strict"
            else:
                word = char
        elif char in {"'", '"'}:
            while end < len(source) and source[end] not in {char, "\n"}:
                end += 2 if source[end] == "\\" else 1
            if end >= len(source) or source[end] != char:
                valid = False
            else:
                end += 1
            word = '"' + source[offset + 1 : end - 1] + '"'
        else:
            token = _TOKEN.match(source, offset)
            if not token:
                valid = False
            else:
                word = token[0]
                end = token.end()
                if templates and word in {"{", "}"}:
                    templates[-1] += 1 if word == "{" else -1
        if word is not None:
            tokens.append(Token(word, line, offset - start + 1))
        if newlines := source.count("\n", offset, end):
            line += newlines
            start = source.rfind("\n", offset, end) + 1
        offset = end
    return tokens, strict, valid and not templates


class Syntax:
    """Pair delimiters and blocks, index lexical bindings and resolve simple callbacks."""

    def __init__(self, source: str):
        self.tokens, self.strict, self.balanced = lex(
            source.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        )
        self.words = [t.word for t in self.tokens]
        self.end: dict[int, int] = {}
        self.begin: dict[int, int] = {}
        self.scope: list[int] = []
        self.owner: list[int] = []
        self.functions: dict[int, int] = {}  # 'function' -> opening parameter parenthesis
        self.bindings: dict[tuple[int, str], list[tuple[int, int]]] = defaultdict(list)
        self.positions: dict[str, list[int]] = defaultdict(list)
        self._blocks()
        self._names()

    def at(self, i: int) -> str:
        return self.words[i] if 0 <= i < len(self.words) else ""

    def _blocks(self) -> None:
        stack: list[int] = []
        blocks = [-1]
        functions = [-1]
        # Conditional expressions have an else but no end. Track their branch
        # separators separately so nested statement ifs still open scopes.
        conditionals: list[int] = []
        branch = -2
        for i, word in enumerate(self.words):
            self.positions[word].append(i)
            self.scope.append(blocks[-1])
            self.owner.append(functions[-1])
            if word in _OPEN:
                stack.append(i)
            elif word in _OPEN.values():
                if stack and _OPEN[self.at(stack[-1])] == word:
                    self._pair(stack.pop(), i)
                else:
                    self.balanced = False
            elif word == "function":
                blocks.append(i)
                functions.append(i)
            elif word == "if" and (self.at(i - 1) in _EXPR_PREFIX or branch == i - 1):
                conditionals.append(blocks[-1])
            elif word in {"then", "else"} and conditionals and conditionals[-1] == blocks[-1]:
                branch = i
                if word == "else":
                    conditionals.pop()
            elif word in {"repeat", "do", "if"}:
                blocks.append(i)
            elif word in {"end", "until"}:
                if blocks[-1] < 0:
                    self.balanced = False
                    continue
                opening = blocks.pop()
                if (self.at(opening) == "repeat") != (word == "until"):
                    self.balanced = False
                if self.at(opening) == "function":
                    functions.pop()
                self._pair(opening, i)
        self.balanced &= not stack and len(blocks) == 1 and not conditionals

    def _pair(self, opening: int, closing: int) -> None:
        self.end[opening] = closing
        self.begin[closing] = opening

    def _names(self) -> None:
        for i, word in enumerate(self.words):
            if word == "local" and self.at(i + 1) != "function":
                pos = i + 1
                while self.at(pos).isidentifier():
                    value = pos + 2 if self.at(pos + 1) == "=" else -1
                    if self.at(pos + 1) == ":" and self.at(pos + 3) == "=":
                        value = pos + 4
                    self.bindings[self.scope[i], self.at(pos)].append((pos, value))
                    if self.at(pos + 1) != ",":
                        break
                    pos += 2
            if word != "function":
                continue
            param = i + 1
            if self.at(param).isidentifier():
                if self.at(param + 1) == "(":
                    self.bindings[self.scope[i], self.at(param)].append((i, i))
                while self.at(param).isidentifier() or self.at(param) in {".", ":"}:
                    param += 1
            if self.at(param) == "<":
                while param < len(self.words) and self.at(param) != ">":
                    param += 1
                param += 1
            if self.at(param) == "(" and param in self.end:
                self.functions[i] = param
                for a, _ in self.args(param):
                    self.bindings[i, self.at(a)].append((a, -1))
            else:
                self.balanced = False

    def declaration(self, i: int) -> tuple[int, int] | None:
        """Find the nearest visible (declaration, initializer) pair."""
        scope = self.scope[i]
        while True:
            entries = self.bindings.get((scope, self.at(i)))
            if entries:
                pos = bisect_right(entries, (i, len(self.words)))
                if pos:
                    return entries[pos - 1]
            if scope == -1:
                return None
            scope = self.scope[scope]

    def binding(self, i: int) -> int | None:
        """Initializer token, -1 for a shadowing declaration, None for an unbound global."""
        entry = self.declaration(i)
        return entry[1] if entry is not None else None

    def args(self, opening: int) -> list[tuple[int, int]]:
        """Half-open ranges. Skip nested calls, table fields and entire function bodies."""
        stop = self.end.get(opening, opening)
        start = cursor = opening + 1
        ranges = []
        while cursor < stop:
            if self.at(cursor) == ",":
                if start < cursor:
                    ranges.append((start, cursor))
                start = cursor + 1
            cursor = self.end.get(cursor, cursor) + 1
        if start < stop:
            ranges.append((start, stop))
        return ranges

    def callback(self, i: int) -> int | None:
        if i in self.functions:
            return i
        if 0 <= i < len(self.tokens) and (fn := self.binding(i)) in self.functions:
            return fn
        return None

    def body(self, fn: int) -> list[int]:
        """Exclude inner closures: a yield or guard inside one belongs to another call."""
        start = self.end[self.functions[fn]] + 1
        return [i for i in range(start, self.end.get(fn, len(self.tokens))) if self.owner[i] == fn]

    def call(self, i: int) -> bool:
        return self.at(i + 1) == "(" and i + 1 in self.end and self.at(i - 1) != "function"

    def global_call(self, i: int) -> bool:
        return self.call(i) and self.at(i - 1) not in {":", "."} and self.binding(i) is None
