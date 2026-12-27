# luau-agent-eval

[![Tests on main](https://github.com/lazyboy1234/luau-agent-eval/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/lazyboy1234/luau-agent-eval/actions/workflows/test.yml)

Review Roblox Luau before it reaches Studio. **22 static checks** find patterns like client-supplied rewards, non-atomic inventory saves and frame callbacks that allocate every tick. **15 benchmark tasks** measure how often a code generator avoids those patterns while still attempting the requested work.

Python 3.11+ · MIT · No runtime dependencies · No Luau execution or network access

![From Luau source and agent submissions through scoped checks to reports and scores](assets/luau-audit-pipeline.svg)

## Quick start

In a Python 3.11+ virtual environment:

```sh
git clone https://github.com/lazyboy1234/luau-agent-eval.git
cd luau-agent-eval
python -m pip install .
luau-eval scan benchmarks/buggy/claim.server.luau --fail-on never
luau-eval scan benchmarks/hardened
luau-eval bench
```

The first scan reports one error and two warnings. The second finds no issues across 15 files. The benchmark runs against the hardened examples by default and prints `15/15 tasks passed (100%)`.

No install needed for a local trial: substitute `python -m luau_agent_eval` for `luau-eval`.

## One remote, three findings

In [the buggy server](benchmarks/buggy/claim.server.luau), a client chooses the size of its own reward. Even a Luau `: number` annotation would not validate a network packet.

```luau
--!strict
local claim = game:GetService("ReplicatedStorage"):WaitForChild("Claim") :: RemoteEvent
claim.OnServerEvent:Connect(function(player, amount)
    player:SetAttribute("Coins", (player:GetAttribute("Coins") or 0) + amount)
end)
```

```text
benchmarks/buggy/claim.server.luau:3:7  ERROR   SEC001  Unchecked remote input: amount
  fix: Check each input at runtime, reject invalid ranges and compute rewards or damage on the server.
benchmarks/buggy/claim.server.luau:3:7  WARNING SEC002  No server rate limit on OnServerEvent
  fix: Reject excess requests with a per-player server cooldown or token bucket before doing work.
benchmarks/buggy/claim.server.luau:3:21  WARNING LIFE001  Unmanaged event connection
  fix: Keep and disconnect the connection at teardown, transfer ownership or use Once.
1 file | 1 error | 2 warnings | 0 notes
```

[The hardened version](benchmarks/hardened/claim.server.luau) accepts a claim code, checks server-owned eligibility and consumes it before awarding a constant. A per-player cooldown limits repeated work. The listener has an owner and the cooldown table drops departing players.

```luau
--!strict
local players = game:GetService("Players")
local claim = game:GetService("ReplicatedStorage"):WaitForChild("Claim") :: RemoteEvent
local nextClaim: {[Player]: number} = {}

local connection = claim.OnServerEvent:Connect(function(player, code: unknown)
    local now = os.clock()
    if now < (nextClaim[player] or 0) then return end
    nextClaim[player] = now + 1
    if typeof(code) ~= "string" or code ~= "daily" then return end
    if player:GetAttribute("DailyReady") ~= true then return end
    player:SetAttribute("DailyReady", false)
    player:SetAttribute("Coins", (player:GetAttribute("Coins") or 0) + 10)
end)

players.PlayerRemoving:Connect(function(player)
    nextClaim[player] = nil
end)
script.Destroying:Once(function()
    connection:Disconnect()
    table.clear(nextClaim)
end)
```

```text
$ luau-eval scan benchmarks/hardened/claim.server.luau
1 file | 0 errors | 0 warnings | 0 notes
```

This example assumes another server system sets `DailyReady` and persists the balance. The scanner cannot verify that system. See Roblox's [client-server boundary guidance](https://create.roblox.com/docs/scripting/security/client-server-boundary) and [DataStore documentation](https://create.roblox.com/docs/cloud-services/data-stores).

## Scan a project

```sh
luau-eval scan src --fail-on warning
luau-eval scan src shared -f json -o audit.json --fail-on never
luau-eval scan src --format markdown --output audit.md
luau-eval sarif src -o luau.sarif
```

- Inputs are UTF-8 `.luau` and `.lua` files or directories. Discovery is recursive, deduplicated and sorted. It skips symlinks and `.git`, `.hg`, `.svn`, `.venv`, `node_modules` and `__pycache__`. Target your source tree, not this repository's deliberately failing fixtures.
- Text uses ANSI colors on interactive terminals unless `NO_COLOR` is set. JSON includes a summary, category, severity, rule ID, message, fix and one-based Unicode coordinates. Markdown provides a review table. SARIF 2.1.0 uses URI-encoded relative paths and stable rule descriptors.
- Run at the repository root for code scanning. Paths outside the working directory are reported relative to their input directory, or by basename for single files. Ambiguous labels are errors.
- `--fail-on error|warning|note|never` changes the exit threshold, not the report. `scan` defaults to `error`; `sarif` is shorthand for `scan --format sarif --fail-on never`. Both write to stdout unless given `-o`.
- Exit **0** means below threshold or all tasks passed, **1** means threshold reached or an incomplete benchmark score, **2** means usage, I/O or discovery error.

### Python

```python
from pathlib import Path
from luau_agent_eval import analyze

path = Path("benchmarks/buggy/claim.server.luau")
for hit in analyze(path.read_text(encoding="utf-8"), path.as_posix()):
    print(hit.rule_id, hit.line, hit.column, hit.message, hit.rule.fix)
```

## Rule catalog

| ID | Level | Evidence flagged |
|---|---|---|
| SEC001 | Error | Used remote parameters without runtime checks, missing numeric bounds, or direct client-controlled currency/damage |
| SEC002 | Warning | No recognized per-player throttle in an OnServerEvent or OnServerInvoke handler |
| SEC003 | Error | Global loadstring or require with a numeric asset ID, numeric local or conversion |
| SEC004 | Warning | HttpService GetAsync, PostAsync or RequestAsync without protected execution |
| SEC005 | Warning | A server blocks on InvokeClient |
| DS001 | Error | GetAsync, SetAsync, UpdateAsync, RemoveAsync, IncrementAsync or GetSortedAsync outside pcall/xpcall |
| DS002 | Error | SetAsync overwrites likely currency, inventory or progression state |
| DS003 | Warning | A writing DataStore manager has no nonempty game:BindToClose handler |
| DS004 | Error | A recognized yielding operation inside an UpdateAsync transform |
| DS005 | Error | SetAsync receives literal nil instead of removing a key |
| PERF001 | Warning | Legacy global wait, spawn or delay |
| PERF002 | Warning | Instance.new with a non-nil parent argument |
| PERF003 | Warning | Unthrottled frame callbacks allocate instances or perform recursive FindFirstChild |
| PERF004 | Error | while true do with no recognized yield, break or return |
| PERF005 | Warning | Mutation of a discarded GetChildren snapshot or removal during forward traversal |
| LIFE001 | Warning | A connection has no apparent teardown, return or ownership transfer |
| LIFE002 | Error | LocalPlayer in a server file |
| LIFE003 | Warning | A BindToRenderStep key has no matching UnbindFromRenderStep |
| LIFE004 | Warning | Legacy lowercase signal methods |
| TYPE001 | Note | No leading --!strict directive |
| TYPE002 | Warning | A cast to any discards type information |
| TYPE003 | Warning | Comparing typeof to a common Roblox class name instead of testing IsA |

### What counts as evidence?

The lexer skips comments and quoted text, but inspects code inside interpolated strings. The index pairs blocks, resolves simple named callbacks and tracks local shadowing. It distinguishes a protected call from an asynchronous closure created inside it. Server context comes from `.server.lua[u]`, `server/` or `ServerScriptService/`; explicit client suffixes take precedence over directory names.

These are file-local heuristics, not a compiler, whole-program taint analysis or proof of safety. Conventional guard names and per-player timestamps are evidence, not proof of enforcement. Numeric bounds alone do not reject NaN. Unknown receivers of `:GetAsync` are treated as stores unless identified as HTTP or MemoryStore. DS002 uses domain names; DS003 looks for writes plus store acquisition or a manager filename. A shutdown hook might not actually flush. LIFE001 treats PlayerRemoving and Destroying as teardown signals and recognizes ownership transfers, not their eventual cleanup. Custom wrappers, dynamic dispatch, cross-file guards and unusual Luau syntax can yield misses or false alarms. Check syntax, types, behavior and persistence separately.

## Benchmark an agent

1. Give the agent each `prompt` from [tasks.json](benchmarks/tasks.json) without the references. Save each response as plain Luau under its exact `file` name, e.g. `answers/claim.server.luau`.
2. Run the same command for every model. Record the model settings, source revision and score together.

```sh
luau-eval bench --submissions answers --format json -o results.json
luau-eval bench --reference buggy       # 0/15; intentionally exits 1
luau-eval bench --reference hardened    # 15/15; also the default
```

One point per task, no partial credit. A file must be present, readable UTF-8, structurally balanced, contain a token sequence from **each** required group and produce **zero** diagnostics, including notes. Missing files and symlinks receive zero. Score = 100 × passed / 15, rounded to two decimals. The manifest's `expected` IDs describe the buggy reference, not a whitelist for submissions. See the [buggy](benchmarks/buggy) and [hardened](benchmarks/hardened) pairs.

The score measures static conformance, **not functional correctness**. Required tokens prevent empty or comment-only answers from earning points, but dead code can satisfy them and alternative APIs may not. Never run untrusted submissions as part of scoring.

## GitHub code scanning

Example for a game repository with this package checked out at `tools/luau-agent-eval` and game code under `src/`. The report-only command lets the [SARIF upload action](https://docs.github.com/en/code-security/how-tos/find-and-fix-code-vulnerabilities/integrate-with-existing-tools/upload-sarif-file) run even when findings exist.

```yaml
name: Luau audit
on: [push, pull_request]
permissions:
  contents: read
  security-events: write
  actions: read
jobs:
  audit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - run: python -m pip install ./tools/luau-agent-eval
      - run: luau-eval sarif src -o luau.sarif
      - uses: github/codeql-action/upload-sarif@v4
        with:
          sarif_file: luau.sarif
          category: luau-agent-eval
```

## Development

```sh
python -m pip install -e '.[test]'
python -m pytest -q
```

Tests cover both sides of every rule, multi-line callbacks, scoring, CLI status codes and offline validation against the [OASIS SARIF schema](tests/schema/NOTICE.md). To add a rule, update the catalog and analyzer, add isolated positive and negative Luau fixtures, and extend a reference pair and its expected IDs.

[MIT](LICENSE) · Cody Wong ([lazyboy1234](https://github.com/lazyboy1234))
