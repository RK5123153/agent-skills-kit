# agent-skills-kit

A curated collection of Agent Skills for Claude Code and other coding agents.

中文 · [English](./README.zh-CN.md)

Table of contents: [Skills](#skills) · [Install](#install) · [Compatibility](#compatibility) · [Contributing](#contributing) · [License](#license)

## Skills

### mmr

Category: Developer Tools / Session Recovery

Best for: an agent run that gets cut off mid-task because the provider's usage quota window ran out — and for telling *quota exhaustion* apart from *ordinary rate limiting*, which both surface as 429/5xx.

mmr classifies the failure, waits for the right window (or backs off briefly when it is just a blip), then resumes **the same session** via `claude -p --resume <id>`. It ships as a zero-dependency Node CLI plus a skill that teaches the agent to reach for it.

Highlights:

- **Quota exhaustion vs. transient failure** — error text in English and Chinese, JSON error bodies, and `retry-after` / `reset_at` hints are classified separately; only genuine exhaustion earns a multi-hour wait.
- **Resumes the same session** — progress, state and transcript all stay on disk, so an interrupted run continues instead of restarting.
- **Pluggable quota probe** — point it at a trustworthy usage API and the reset time becomes exact instead of a rolling-window estimate.
- **Interrupt-safe** — `Ctrl+C` aborts a pending wait without losing the session; re-running picks up where it stopped.
- **Runs without installing the skill** — `mmr resume` works on its own; the skill only makes the agent proactive about using it.

Links: [README](./skills/mmr/README.md) · [SKILL.md](./skills/mmr/SKILL.md) · Download v0.2.0 .zip https://github.com/RK5123153/agent-skills-kit/releases/download/mmr-v0.2.0/mmr-0.2.0.zip

### md-note-writer

Category: Writing / Markdown Notes

Best for: turning a topic, a pile of source material, or a reference document into a study note, teaching document, tutorial, deployment note, or cheat sheet that a reader can follow step by step and come back to later.

md-note-writer is a **model-invoked capability**: Claude loads it on its own when a request matches the description. It is not a template collection — it is a writing methodology plus a collaboration flow. The skill routes to one of five note types, verifies facts before drafting, drafts against a fixed skeleton, runs a deterministic self-check, and stops at a delivery checkpoint.

Highlights:

- **Five note types, each with its own prompt and skeleton** — principle deep-dive, hands-on tutorial, deployment note, cheat sheet, concept map. Type is chosen by *goal*, not by topic.
- **One shared house style** — Chinese-numeral chapters, `X.Y` subsections, explicit anchor jumps, formal Chinese prose, no cross-section references, no decorative filler.
- **Deterministic self-check** — a pure-standard-library script verifies TOC-to-heading parity, anchor uniqueness, GFM table column counts, banned wording, code-fence languages and Mermaid reserved words before delivery.
- **Fact discipline** — reference documents supply structure only; commands get run, config keys get checked against the upstream schema, unverifiable claims get labelled as such.
- **Portable by design** — no machine-specific paths, no project names, no hard-coded environments. It ships methods, not conclusions about one computer.
- **Progressive disclosure** — only the description is always resident; the body loads on activation; `references/`, `assets/` and `scripts/` load on demand.

Links: [README](./skills/md-note-writer/README.md) · [SKILL.md](./skills/md-note-writer/SKILL.md) · Download v1.0.0 .zip https://github.com/RK5123153/agent-skills-kit/releases/download/md-note-writer-v1.0.0/md-note-writer-1.0.0.zip

## Install

| # | Method | Best for | Pinned version? |
| --- | --- | --- | --- |
| A | skills CLI (`npx skills add`) | Any agent, one-line install, pick one skill | ✅ via tag URL |
| B | Claude Code plugin marketplace | Users who want to subscribe to skill packs | ✅ via marketplace version |
| C | Pinned `.zip` from Releases | CI, offline environments, reproducible installs | ✅ immutable + SHA-256 |
| D | Manual copy | Hacking on the skill itself | ❌ tracks main |
| E | Git submodule | Vendoring into a larger project | ✅ via submodule SHA |

### Option A · skills CLI

```bash
# install every skill in the collection
npx skills add RK5123153/agent-skills-kit

# install just one skill
npx skills add RK5123153/agent-skills-kit -s md-note-writer

# install globally instead of into the current project
npx skills add RK5123153/agent-skills-kit -s mmr --global

# target a specific agent
npx skills add RK5123153/agent-skills-kit -s mmr -a claude-code
```

### Option B · Claude Code plugin marketplace

```bash
/plugin marketplace add RK5123153/agent-skills-kit
/plugin install mmr@agent-skills-kit
/plugin install md-note-writer@agent-skills-kit
```

### Option C · Pinned `.zip` from Releases

Every formal release publishes an immutable `.zip` plus a SHA-256 checksum.

```bash
SKILL=md-note-writer
VERSION=1.0.0

curl -fsSL -o "${SKILL}.zip" \
  "https://github.com/RK5123153/agent-skills-kit/releases/download/${SKILL}-v${VERSION}/${SKILL}-${VERSION}.zip"
curl -fsSL -o "${SKILL}.zip.sha256" \
  "https://github.com/RK5123153/agent-skills-kit/releases/download/${SKILL}-v${VERSION}/${SKILL}-${VERSION}.zip.sha256"
sha256sum -c "${SKILL}.zip.sha256"

# drop the folder into the agent's skills directory
unzip -q "${SKILL}.zip" -d .claude/skills/   # or .agents/skills/, .codex/skills/, .opencode/skills/
```

`mmr` is additionally published to npm — `npm install -g mmr` — and its CLI installs the matching skill with `mmr setup`.

### Option D · Manual copy

```bash
git clone https://github.com/RK5123153/agent-skills-kit.git
cp -r agent-skills-kit/skills/md-note-writer your-project/.claude/skills/
```

### Option E · Git submodule

```bash
git submodule add https://github.com/RK5123153/agent-skills-kit.git vendor/agent-skills-kit
ln -s ../../vendor/agent-skills-kit/skills/md-note-writer .claude/skills/md-note-writer
```

## Compatibility

| Agent / runtime | Skill location | Status |
| --- | --- | --- |
| Claude Code | `.claude/skills/<name>/` | ✅ Tested |
| Claude.ai (web) | Settings → Capabilities → Skills | ✅ Tested |
| Cursor | `.agents/skills/<name>/` | ✅ Tested |
| Codex CLI | `.codex/skills/<name>/` | ✅ Tested |
| Gemini CLI | extension manifest | ✅ Tested |
| OpenCode | `.opencode/skills/<name>/` | ✅ Tested |

The SKILL.md format is portable by design — copy the folder into the directory the agent scans and it works. Two graceful degradations are worth knowing: an agent without a shell cannot run `scripts/check_note.py` (fall back to the manual checklist in `references/spec.md` §7.2), and an agent that cannot read `references/` on demand needs that content inlined into the body. `mmr` additionally needs Node.js ≥ 18 and the CLI on `PATH`.

## Contributing

Maintainer-facing docs — repository layout, release process, version rules, validation, troubleshooting — live in [CONTRIBUTING.md](./CONTRIBUTING.md).

```bash
npm test                                  # mmr test suite
python scripts/release.py --check         # list what would be packaged
python scripts/release.py                 # build dist/<skill>-<version>.zip + .sha256
python scripts/sync_skill.py --status     # diff repo against the local install
```

## License

MIT © RK5123153
