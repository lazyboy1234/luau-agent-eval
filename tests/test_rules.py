from pathlib import Path

import pytest

from luau_agent_eval import RULES, analyze

FIXTURES = Path(__file__).parent / "fixtures"


def test_rule_catalog():
    assert len(RULES) == len({r.id for r in RULES.values()}) >= 20
    assert set(RULES) == {p.name for p in FIXTURES.iterdir() if p.is_dir()}
    assert {rule.category for rule in RULES.values()} == {
        "security",
        "datastore",
        "performance",
        "lifecycle",
        "typing",
    }


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("case", ["positive", "negative"])
def test_fixture(rule, case):
    [fixture] = (FIXTURES / rule).glob(case + "*.luau")
    hits = analyze(fixture.read_text(encoding="utf-8"), fixture.name)
    assert [hit.rule_id for hit in hits] == ([rule] if case == "positive" else [])
    for hit in hits:
        assert hit.line > 0 and hit.column > 0
        assert hit.message and hit.rule.fix and hit.path == fixture.name


def ids(code, path="module.luau"):
    return [finding.rule_id for finding in analyze("--!strict\n" + code, path)]


@pytest.mark.parametrize("name", ["wait", "spawn", "delay"])
def test_legacy_globals(name):
    assert ids(f"{name}()") == ["PERF001"]
    assert not ids(f"task.{name}(); worker:{name}(); api.{name}()")
    assert not ids(f"local {name} = task.{name}; {name}()")
    assert not ids(f"local function f({name}) {name}() end")
    assert ids(f"do local {name} = task.{name}; {name}() end; {name}()") == ["PERF001"]


@pytest.mark.parametrize(
    "call",
    [
        "loadstring(source)",
        "require(0)",
        "require(0x123)",
        "require(1_234)",
        "require(tonumber(input))",
        "require(assetId)",
    ],
)
def test_dynamic_loading(call):
    assert ids(call) == ["SEC003"]


@pytest.mark.parametrize(
    "call",
    [
        'require("./package")',
        "require(script.Parent.Config)",
        "local require = loader; require(10)",
        "local assetId = script; require(assetId)",
    ],
)
def test_normal_require(call):
    assert not ids(call)


@pytest.mark.parametrize(
    "method", ["GetAsync", "SetAsync", "UpdateAsync", "RemoveAsync", "IncrementAsync"]
)
def test_pcall_scope(method):
    raw = f'store:{method}("k", value)'
    assert ids(f"pcall(function() {raw} end); {raw}") == ["DS001"]
    assert ids(f"pcall({raw})") == ["DS001"]
    assert ids(f"pcall(function() task.spawn(function() {raw} end) end)") == ["DS001"]
    assert not ids(f"xpcall(function() {raw} end, warn)")
    assert not ids(f"pcall(store.{method}, store, key)")
    assert not ids(f"local function load() return {raw} end; pcall(load)")


@pytest.mark.parametrize("method", ["GetAsync", "PostAsync", "RequestAsync"])
def test_http_alias(method):
    code = 'local api = game:GetService("HttpService")\n'
    assert ids(code + f"api:{method}(url)") == ["SEC004"]
    assert not ids(code + f"pcall(function() api:{method}(url) end)")


def test_store_context():
    assert ids('local a = ds:GetDataStore("Coins"); a:SetAsync(k, n)') == [
        "DS001",
        "DS002",
        "DS003",
    ]
    assert ids('local a = ds:GetDataStore("Theme"); a:SetAsync(k, "green")') == ["DS001", "DS003"]
    assert not ids('local map = memory:GetHashMap("Cash"); map:SetAsync(k, money, ttl)')
    assert ids('local ds = db:GetDataStore("A"); ds:GetAsync("read")') == ["DS001"]
    assert ids("game:BindToClose(function() end); store:SetAsync(k, v)", "DataManager.luau") == [
        "DS001",
        "DS003",
    ]


def test_remote_boundaries():
    source = """
local function first(player, sku: unknown)
    if not limiter:Allow(player) then return end
    if typeof(sku) ~= "string" then return end
    print(sku)
end
a.OnServerEvent:Connect(first)
b.OnServerInvoke = function(player, sku) return find(sku) end
"""
    assert ids(source) == ["LIFE001", "SEC001", "SEC002"]


@pytest.mark.parametrize(
    "body",
    [
        "buy(qty)",
        "if typeof(qty) ~= 'number' then return end; buy(qty)",
        "if typeof(qty) ~= 'number' or qty < 1 then return end; buy(qty)",
        "buy(qty); if typeof(qty) ~= 'number' or qty < 1 or qty > 8 then return end",
        "if typeof(qty) ~= 'number' or qty < 1 or qty > 8 then return end; humanoid:TakeDamage(qty)",
        "if typeof(qty) ~= 'number' or qty < 1 or qty > 8 then return end; player.Coins.Value += qty",
        "local function nested() if typeof(qty) == 'number' then buy(qty) end end; buy(qty)",
    ],
)
def test_untrusted_remote(body):
    assert ids(f"r.OnServerInvoke = function(player, qty) {body} end") == ["SEC001", "SEC002"]


@pytest.mark.parametrize(
    "body",
    [
        "if typeof(n) == 'number' and n >= 1 and n <= 8 then buy(n) end",
        "if typeof(n) ~= 'number' or n < 1 or n > 8 then return end; buy(n)",
        "if typeof(n) ~= 'string' then return end; buy(n)",
        "print(player.Name)",
    ],
)
def test_validated_remote(body):
    assert ids(f"r.OnServerInvoke = function(player, n) {body} end") == ["SEC002"]


def test_all_used_arguments():
    [hit] = analyze("""--!strict
r.OnServerInvoke = function(player, sku: string, amount: number)
    if not limiter:Allow(player) then return end
    if typeof(sku) ~= 'string' then return end
    return order(sku, amount)
end""")
    assert hit.rule_id == "SEC001"
    assert hit.message == "Unchecked remote input: amount"


def test_limits_must_be_local_to_callback():
    code = """
r.OnServerInvoke = function(player)
    task.spawn(function() if not limiter:Allow(player) then return end end)
    return respond(player)
end"""
    assert ids(code) == ["SEC002"]


@pytest.mark.parametrize(
    "yield_call", ["task.wait()", "signal:Wait()", "coroutine.yield()", "break", "return"]
)
def test_loop_exit(yield_call):
    assert not ids(f"while true do {yield_call} end")
    assert ids("while true do task.spawn(function() task.wait() end) end") == ["PERF004"]


def test_per_frame_and_nested_calls():
    assert ids("return run.Heartbeat:Connect(function() Instance.new('Part', folder) end)") == [
        "PERF002",
        "PERF003",
    ]
    assert not ids("return run.Heartbeat:Connect(function() folder:FindFirstChild('A', false) end)")
    assert not ids("""return run.Heartbeat:Connect(function(dt)
        elapsed += dt
        if elapsed < 0.3 then return end
        elapsed = 0
        folder:FindFirstChild(getName(a, b), true)
    end)""")
    assert ids("Instance.new(getClass(a, b))") == []
    assert ids("Instance.new(\n getClass(a, b),\n workspace\n)") == ["PERF002"]


def test_connections_and_binding_names():
    assert not ids("maid:Add(part.Touched:Connect(touch))")
    assert not ids("part.Touched:Once(touch)")
    assert ids("local c = event:Connect(f); other:Disconnect()") == ["LIFE001"]
    assert not ids(
        "local c = event:Connect(f); players.PlayerRemoving:Connect(function() c:Disconnect() end)"
    )
    assert ids('run:BindToRenderStep("a", 1, f); run:UnbindFromRenderStep("b")') == ["LIFE003"]


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("src/server/Game.lua", ["LIFE002"]),
        ("ServerScriptService/App.luau", ["LIFE002"]),
        ("shared/Item.server.lua", ["LIFE002"]),
        ("src/client/Game.lua", []),
        ("server/Hud.client.luau", []),
        ("module.luau", []),
    ],
)
def test_server_context(path, expected):
    assert ids("print(players.LocalPlayer)", path) == expected


def test_forward_removal_and_live_children():
    base = "local children = folder:GetChildren()\n"
    assert ids(base + "for i, child in ipairs(children) do table.remove(children, i) end") == [
        "PERF005"
    ]
    assert not ids(base + "for i = #children, 1, -1 do table.remove(children, i) end")
    assert not ids("for _, v in folder:GetChildren() do v:Destroy() end")
    assert ids("table.clear(workspace.Group:GetChildren())") == ["PERF005"]
    assert not ids("local old = table.remove(folder:GetChildren())")


def test_pcall_on_named_handler_does_not_cover_other_calls():
    assert ids("local function read() return store:GetAsync(k) end; pcall(read); read()") == [
        "DS001"
    ]


def test_store_lookup_chain():
    assert ids(
        'local s = game:GetService("DataStoreService"):GetDataStore("Coins"); s:SetAsync(k, v)'
    ) == ["DS001", "DS002", "DS003"]
    assert not ids(
        'local m = game:GetService("MemoryStoreService"):GetHashMap("Cash"); m:SetAsync(k, v, 3)'
    )


def test_multiple_scopes_for_connection():
    assert ids("do local h = a:Connect(f); h:Disconnect() end; do local h = b:Connect(g) end") == [
        "LIFE001"
    ]
    assert not ids("signal:Connect(f):Disconnect()")


@pytest.mark.parametrize(
    "statement",
    [
        'if typeof(sku) == "string" then print(sku) end; buy(sku)',
        'if typeof(sku) == "string" then print(sku) else buy(sku) end',
        'if typeof(sku) ~= "string" then buy(sku) end',
        "if confirm(sku) then buy() end",
        'if typeof(sku) ~= "string" then return end; player:SetAttribute("Coins", sku)',
    ],
)
def test_unrelated_or_inverted_guards(statement):
    assert ids(f"r.OnServerInvoke = function(player, sku) {statement} end") == ["SEC001", "SEC002"]


def test_rate_limit_needs_evidence_of_state():
    assert (
        ids(
            "r.OnServerInvoke = function(p) if not rateLimiter:Check(p.UserId) then return end; return 1 end"
        )
        == []
    )
    assert ids(
        "r.OnServerInvoke = function(p) if last[p] and last[p] > os.clock() then return end; return 1 end"
    ) == ["SEC002"]
    assert (
        ids(
            "r.OnServerInvoke = function(p) if busy[p] then return end; busy[p] = true; work(); busy[p] = nil end"
        )
        == []
    )


@pytest.mark.parametrize(
    ("call", "want"),
    [
        ("pcall(store.SetAsync, store, key, coins)", ["DS002"]),
        ("pcall(store.SetAsync, store, key, nil)", ["DS005"]),
        ("pcall(store.UpdateAsync, store, key, function(n) task.wait(); return n end)", ["DS004"]),
        ("xpcall(store.SetAsync, warn, store, key, inventory)", ["DS002"]),
        ("store.GetAsync(store, key)", ["DS001"]),
        ("http.RequestAsync(http, request)", ["SEC004"]),
        ("pcall(http.RequestAsync, http, request)", []),
    ],
)
def test_explicit_method_receivers(call, want):
    assert ids(call) == want


def test_remote_signal_alias():
    source = "local event = remote.OnServerEvent; return event:Connect(function(p, n) give(n) end)"
    assert ids(source) == ["SEC001", "SEC002"]
    assert ids(
        "local beat = run.Heartbeat; return beat:Connect(function() Instance.new('Part') end)"
    ) == ["PERF003"]


def test_server_callback_with_rate_limit_after_work():
    source = "r.OnServerInvoke = function(player) give(player); if not limiter:Allow(player) then return end end"
    assert ids(source) == ["SEC002"]


def test_remote_without_type_or_with_trusted_scalar():
    assert ids("r.OnServerInvoke = function(p, x) if x > 0 then buy() end end") == [
        "SEC001",
        "SEC002",
    ]
    assert ids("r.OnServerInvoke = function(p, x) if x == 'ready' then start() end end") == [
        "SEC002"
    ]


def test_nested_closure_cannot_hide_use_of_input():
    assert ids("r.OnServerInvoke = function(p, x) task.spawn(function() grant(x) end) end") == [
        "SEC001",
        "SEC002",
    ]
    assert ids("r.OnServerInvoke = function(p, x) task.spawn(function(x) grant(x) end, 4) end") == [
        "SEC002"
    ]


def test_string_call_and_converted_asset():
    assert ids('loadstring "print(42)"') == ["SEC003"]
    assert not ids('local loadstring = log; loadstring "print(42)"')
    assert ids("local id = tonumber(input); require(id)") == ["SEC003"]
