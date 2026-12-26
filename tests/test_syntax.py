import pytest

from luau_agent_eval import analyze
from luau_agent_eval.syntax import Syntax


@pytest.mark.parametrize(
    "code",
    [
        "if a then if b then c() end end",
        "if a then b() else if c then d() end end",
        "local n = if a then 1 else if b then 2 else 3",
        "local n = if a then if b then 1 else 2 else 3",
        "local function f<T>(x: T): T return x end",
        "for i = 1, 10 do repeat x += i until x > 3 end",
        'local s = `literal {string.format("%s", `nested {t.x}`)}`',
        "local s = `some {({a=1}).a} value`",
        "local s = [==[a\nb[ =[\n end]==]",
    ],
)
def test_balanced(code):
    assert Syntax(code).balanced


@pytest.mark.parametrize(
    "code",
    ["if then", "end", "function(x)", "a[)", "call(", "'x", "--[[", "`{x}", "repeat a() end"],
)
def test_incomplete(code):
    assert not Syntax(code).balanced
    analyze(code)


def test_comments_and_strings_are_not_programs():
    text = r"""--!strict
-- wait() require(999)
--[=[ game:BindToClose(foo) end
    a:Connect() ]=]
local a = 'say \'wait()\''
local b = "loadstring(\")"
local c = [[a:PostAsync()]]
local d = `Instance.new("Part", workspace)`
local e = [==[typeof(x) == "Player" ]==]
"""
    assert not analyze(text)
    assert Syntax(text).balanced


def test_interpolation_contains_code():
    hits = analyze("--!strict\nprint(`wait() {wait()} {require(0)}`)")
    assert [f.rule_id for f in hits] == ["PERF001", "SEC003"]


@pytest.mark.parametrize(
    "prefix",
    ["-- notice\n--!strict", "\ufeff--!strict", "--[[doc]]\n--!strict", "\n   --!strict  "],
)
def test_directives(prefix):
    assert not analyze(prefix + "\r\nprint(2)")


@pytest.mark.parametrize(
    "code", ['print("--!strict")', "--!strictly", "--!strict\n--!nocheck", "print(1)\n--!strict"]
)
def test_not_strict(code):
    assert [f.rule_id for f in analyze(code)] == ["TYPE001"]


def test_unicode_and_crlf():
    source = '--!strict\r\nprint("🌟"); wait()\r\n\tspawn(f)'
    assert [(f.line, f.column) for f in analyze(source)] == [(2, 13), (3, 2)]


def test_malformed_guard_cannot_crash_scanner():
    for sample in [
        "r.OnServerInvoke = function()",
        "store:UpdateAsync(k, function(m) task.wait(",
        "require(",
        "x:Connect(",
        "return pcall(function() end)",
        "while true do",
        "local a =",
        "task.wait()",
    ]:
        for n in range(len(sample) + 1):
            analyze(sample[:n])
