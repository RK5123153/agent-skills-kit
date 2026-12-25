# agent-env

Install multiple coding agents onto a custom Windows drive **and** give them one shared
memory — without letting them write to the system drive, and without losing the rules
that make each one behave.

Category: Developer Tools / Agent Environment

## What it covers

Two problems that are usually solved separately, but break each other when they are:

1. **Where things live.** Programs and data off the system drive, with junctions and
   environment variables pointing at the same place from every angle (install path,
   env vars, junction, the tool's own "config directory" setting).
2. **How they remember.** One shared knowledge base (claude-mem) for facts, decisions and
   hard-won lessons across agents — while each agent keeps its own identity and hard rules
   in its own memory file, because hard rules must be read *deterministically*, not
   recalled semantically.

## Highlights

- **Four layers, one target** — install location, environment variables, junctions and the
  tool's own config-directory setting must all point at the same directory; two of them
  pointing elsewhere is how data splits into three copies.
- **Junctions before installs** — set up the redirection first and the installer writes
  straight to the target drive. The other order leaves duplicate data to merge by hand.
- **The gateway-token trap** — when the memory observer stops recording while your CLI
  works fine, the cause is almost never a missing account: it is a **rotated gateway
  token** left behind in the memory store's `.env`. The `/login` hint the hook prints is
  a generic message and does not apply to gateway users. Ships a checker that compares
  token fingerprints without printing them.
- **Two memory layers, one bridge** — shared knowledge goes to claude-mem; identity and
  hard constraints stay local; one line at the top of each agent's memory file points to
  the shared store.
- **Silent failures are hunted down** — a hook that points at a path you moved away from
  fails quietly: the agent is never captured while every health check stays green.
  The bundled checker looks for exactly that.
- **Portable by design** — no machine-specific paths, no hard-coded drive letters; the
  scripts take their paths as parameters.

- **One workspace per bot** — folder workspaces run in place with no per-bot isolation, so sharing one means overwriting each other's files and mixing memory namespaces. Each bot gets its own directory; binding and deletion are UI-only.
- **Asset libraries that actually isolate** — the plugin's panel is global and cannot be split per bot, but its CLI and MCP entry points take the library root per process. A bot reads only its own library and writes only into it; the global pointer stays a human's "which library am I browsing" switch.

## What it is not

Not a guide to writing project documentation (see `project-docs`), not a note-making
methodology (see `md-note-writer`), and not a process for changing an existing codebase
(see `project-iteration`).

## Usage

```powershell
# 体检：布局与记忆库
pwsh -File scripts/env-health-check.ps1

# 体检：观察器凭据（只出指纹，不出明文）
pwsh -File scripts/claude-mem-gateway-check.ps1
```

Start with the skill itself: `SKILL.md` is the router; `references/` holds the method,
`assets/` the templates, `scripts/` the checkers.

## Links

[SKILL.md](./SKILL.md) · [中文说明](./README.zh-CN.md)
