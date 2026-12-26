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

Links: [README](./skills/mmr/README.md) · [SKILL.md](./skills/mmr/SKILL.md) · Download v0.3.0 .zip https://github.com/RK5123153/agent-skills-kit/releases/download/mmr-v0.3.0/mmr-0.3.0.zip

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

### project-docs

Category: Documentation / Project Docs

Best for: establishing and maintaining a project's `docs/` tree — and for the recurring failure mode where documentation accumulates into stale, misleading pages nobody reads.

project-docs is a **model-invoked capability**: Claude loads it on its own when a request matches the description. It is not a template collection — it is a directory contract, five writing principles, and two deterministic scripts.

Highlights:

- **The root README is a storefront, `docs/` is the manual** — the root file answers "what is this and how do I run it"; `docs/` answers everything else. No content is duplicated across the two.
- **One index, two-way sync** — `docs/README.md` lists every subdirectory and every file, and a script regenerates that table from disk. Drift becomes a CI failure, not a broken link.
- **Generate what can be generated** — API reference, directory tree, dependency list and config tables come out of scripts. Hand-written prose is reserved for what no generator can produce: why a design was chosen, where the traps are.
- **Artifacts carry their source hash** — every generated file records which sources it came from and their hashes, so the validator can tell "the source changed" from "someone hand-edited the output".
- **Retired means deleted** — a document that stopped describing reality is removed; git already keeps the history. Decision records (ADRs) are the deliberate exception, because "why did we choose this?" never expires.
- **Stack-agnostic** — a per-stack OpenAPI tool table (Spring Boot, Node, FastAPI, Go, Rust, Flutter, …) and recipes for the other common artifacts.

Links: [README](./skills/project-docs/README.md) · [SKILL.md](./skills/project-docs/SKILL.md) · Download v1.0.0 .zip https://github.com/RK5123153/agent-skills-kit/releases/download/project-docs-v1.0.0/project-docs-1.0.0.zip

### project-iteration

Category: Developer Tools / Safe Iteration

Best for: changing a codebase that already exists — a feature, an architecture change, a cross-module fix, a refactor — where a wrong assumption costs a rewrite, and where "it compiles on my machine" is not a delivery.

project-iteration is a **model-invoked capability**: Claude loads it on its own when a request matches the description. It is not a prompt-template collection. It is a process with two hard checkpoints, a copyable brief skeleton, a risk-ordered question bank, and a structural validator.

Highlights:

- **No code before confirmation** — investigation is read-only; the brief and its open questions go to the developer first, and a dialog timeout or auto-selected default does not count as an answer.
- **Every commit is shippable** — compiles, tests green, behaviour no worse than the previous commit, reverts cleanly. Half-finished intermediate states are not allowed.
- **Capability and exposure are separate commits** — make it work while users cannot see it, then expose it. The alternative ships a state where something can be picked but does not work.
- **Open questions carry options, a recommendation and a cost** — a question that cannot be answered is not a question; each one is phrased so the developer only has to choose.
- **Verification means real output** — commands, exit status, test counts; anything that could not be run is labelled unverified instead of inferred.
- **Scope is a contract** — the changed-file list must match the "must do" list; drive-by refactors, new dependencies and unrequested commits are out of bounds.
- **Stack-agnostic** — per-language, per-framework and frontend/backend clauses stack onto the brief, plus a validator that checks the brief's structure before it is sent.

Links: [README](./skills/project-iteration/README.md) · [SKILL.md](./skills/project-iteration/SKILL.md) · Download v1.0.0 .zip https://github.com/RK5123153/agent-skills-kit/releases/download/project-iteration-v1.0.0/project-iteration-1.0.0.zip

### agent-env

Category: Developer Tools / Agent Environment

Best for: putting several coding agents on a custom Windows drive **and** giving them one shared memory — without letting them write to the system drive, and without losing the rules that make each one behave.

agent-env is a **model-invoked capability**: Claude loads it on its own when a request matches the description. It is not a setup script — it is a layout model, a claude-mem integration runbook, and two checkers.

Highlights:

- **Four layers, one target** — install location, environment variables, junctions and the tool's own config-directory setting must all point at the same directory; two of them pointing elsewhere is how one dataset splits into three.
- **Junctions before installs** — redirect first and the installer writes straight to the target drive; the other order leaves duplicate data to merge by hand.
- **The gateway-token trap** — when the observer stops recording while your CLI works fine, the cause is a **rotated gateway token** left in the memory store's `.env`, not a missing account. The `/login` hint is a generic message that does not apply to gateway users. A checker compares token fingerprints without printing them.
- **Two memory layers, one bridge** — shared knowledge goes to claude-mem, identity and hard constraints stay local, and one line at the top of each agent's memory file points to the shared store.
- **Silent failures are hunted down** — a hook pointing at a path you moved away from fails quietly: the agent is never captured while every health check stays green.
- **Portable by design** — no machine-specific paths; the scripts take their paths as parameters.

Links: [README](./skills/agent-env/README.md) · [SKILL.md](./skills/agent-env/SKILL.md) · Download v1.0.0 .zip https://github.com/RK5123153/agent-skills-kit/releases/download/agent-env-v1.0.0/agent-env-1.0.0.zip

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

### annotation-review

Category: Quality / Annotation Review

Best for: reviewing two model outputs side by side — which one is better, where, and why — and for catching the low-level mistakes that make such a review worthless: labels on the wrong side, remarks that say nothing, the same sentence copied across dimensions.

annotation-review is a **model-invoked capability**: Claude loads it on its own when a request matches the description. It is not a form to fill in — it is a workflow, a two-level label taxonomy, a copyable report skeleton and a checker.

Highlights:

- **Overall judgment first** — made on its own from the real usage scenario, not derived by weighting the dimensions; a mismatch between the two is a finding.
- **A tie is the last resort** — at most one non-conclusive option per card; before writing one, look for the difference against that dimension's criteria and pick a side as soon as one is better on any of them.
- **Two-level labels** — L1 category, L2 concrete behaviour; a remark must reach L2: where it is, and how it affects use.
- **Three branches, stated explicitly** — non-tie, tie and skip each have their own evidence requirements; blank is never an answer.
- **Labels follow the verdict** — the winner carries no negative labels, the loser no positive ones; the most common low-level mistake, and the script catches it.
- **A checker for the mechanical errors** — reversed labels, overall opposite to every dimension, identical remarks on both sides, remarks copied across dimensions or questions, filler remarks, more than one non-conclusive option per card, reports where nothing was decided.
- **Honest about its limits** — the script checks form, not truth; factual accuracy and dimension assignment still need a human.

Links: [README](./skills/annotation-review/README.md) · [SKILL.md](./skills/annotation-review/SKILL.md) · Download <!-- download:annotation-review -->

## Which skill when

| Skill | Use it when | Not for | Sits next to |
| --- | --- | --- | --- |
| `mmr` | a run got cut off by provider quota exhaustion | real bugs, long waits you did not schedule | — |
| `md-note-writer` | turning material into a Chinese study note / tutorial / cheat sheet | project documentation | `project-docs` |
| `project-docs` | establishing or repairing a project's `docs/` tree | notes for one person, changelogs | `md-note-writer` |
| `project-iteration` | changing a codebase that already exists | greenfield projects, pure Q&A | `project-docs` |
| `agent-env` | installing agents onto a custom drive, unifying their memory, creating bots on the target drive, isolating per-bot asset libraries | building a feature, writing docs | `project-iteration` |
| `annotation-review` | reviewing or QC-ing two model outputs side by side | code review, documentation | `project-iteration` |

Every skill states in its own `SKILL.md` when **not** to use it, and points at the neighbour that does.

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
npm run check                             # repo structure + metadata + each skill's own checks
npm test                                  # mmr test suite
python scripts/release.py --check         # list what would be packaged
python scripts/release.py                 # build dist/<skill>-<version>.zip + .sha256
python scripts/sync_skill.py --status     # diff repo against the local install
```

## License

MIT © RK5123153
