# md-note-writer Skill

## What Is This?

`md-note-writer` is a model-invoked capability that turns a topic, a pile of source material, or a reference document into a Chinese Markdown note that a reader can follow step by step and come back to later.

It is **not** a template collection. It is a writing methodology plus a collaboration flow: pick a note type, verify the facts, draft against a fixed skeleton, run a deterministic self-check, then hand over.

The skill carries no machine-specific facts. It states *methods* — how to probe an environment, how to degrade gracefully when a tool is missing — rather than conclusions about one particular computer. That keeps it usable on any machine and in any project.

## Core Ideas

- **One path, not improvisation.** Type selection happens first, then the shared spec, then the type skeleton, then the self-check. No step is skipped.
- **The description is the contract.** The agent decides whether to activate a skill from the `description` field alone, so that field must name the trigger phrases, the output, and the boundary.
- **Progressive disclosure.** Only the description is always resident. The body loads when the skill activates. `references/`, `assets/` and `scripts/` load only when the body points at them.
- **Deterministic over aspirational.** Anything that can be checked by rule — table column counts, heading-to-TOC parity, anchor uniqueness, banned wording — lives in a script, not in prose.
- **Portable by design.** No project names, no local addresses, no hard-coded paths.

## Workflow

```text
Phase 1  Type + scope
  ▼
[Checkpoint Scope]   ← only when the type or the boundary is genuinely ambiguous
  ▼
Phase 2  Verify facts
  ▼
Phase 3  Draft against the type skeleton + references/spec.md
  ▼
Phase 4  Self-check (scripts/check_note.py must be clean)
  ▼
[Checkpoint Delivery]  ← must stop: what shipped, what was verified, what was not
  ▼
Phase 5  One-line handover
```

Self-check runs with the most isolated method available: an independent reviewer agent first, a subagent second, a rigorous self-review as the fallback. The iron rule is *fix before reporting* — handing back a failed checklist as if it were a result is a violation.

## What It Ships

| Path | Role |
| --- | --- |
| `SKILL.md` | Router, phase workflow, checkpoints, self-check protocol, principle list |
| `references/spec.md` | The full writing standard: language, structure, scope, diagrams, tables, fact-checking, delivery checks |
| `references/types/type-principle.md` | Prompt + skeleton for deep-dive principle notes |
| `references/types/type-tutorial.md` | Prompt + skeleton for hands-on tutorials |
| `references/types/type-deploy.md` | Prompt + skeleton for deployment notes |
| `references/types/type-reference.md` | Prompt + skeleton for cheat-sheet notes |
| `references/types/type-concept.md` | Prompt + skeleton for concept-mapping notes |
| `assets/templates/*.md` | Five blank skeletons, ready to fill |
| `scripts/check_note.py` | Deterministic pre-delivery checker, standard library only |
| `manifest.json` | Machine-readable manifest: name, version, category, compatibility |

## Quick Start

Personal install (any machine, any agent that scans the skills directory):

```bash
cp -r md-note-writer ~/.claude/skills/          # Claude Code
cp -r md-note-writer .agents/skills/             # Cursor
cp -r md-note-writer .codex/skills/              # Codex CLI
cp -r md-note-writer .opencode/skills/           # OpenCode
```

Then restart the agent so the skill list is rebuilt, and ask for something the description covers, for example “write a study note on Redis persistence”.

Check a finished note:

```bash
python <skill-dir>/scripts/check_note.py <note.md>
```

## Reference Map

| File | Read when | Contents |
| --- | --- | --- |
| `references/spec.md` | Phase 1.2 and Phase 3 | The complete writing standard |
| `references/types/type-*.md` | After the type is chosen | Prompt, skeleton, diagram rules, checklist for that type |
| `assets/templates/*.md` | Phase 3, when starting a draft | Blank skeletons per type |
| `scripts/check_note.py` | Phase 4 | The checker; run it before delivery |

The Chinese counterpart of this document is `README.zh-CN.md`.

`manifest.json` carries a `homepage` field only once the skill is published to a repository; leave it out for a local install.
