# project-iteration Skill

## What Is This?

`project-iteration` is the workflow an agent follows when it is asked to change a codebase that already exists: investigate read-only first, produce an alignment brief, wait for an explicit confirmation, then land the change as a series of commits where **every commit is shippable**, verifying each batch with real output and closing with a handover note.

It is **not** a prompt-template collection. It is a process with two hard checkpoints, a copyable brief skeleton, a question bank organised by risk, batch-splitting techniques, and a structural validator.

The skill carries no project-specific facts. It states *methods* — how to find out what is really there, how to turn a vague request into verifiable acceptance criteria, how to split work so no commit leaves the repo broken — rather than conclusions about one particular repository.

## Core Ideas

- **No code before confirmation.** Investigation is read-only. The brief and its open questions go to the developer first; a dialog timeout or an auto-selected default is not a confirmation.
- **Every commit is shippable.** Compiles, tests green, behaviour no worse than the previous commit, and reverts cleanly. Half-finished intermediate states are not allowed.
- **Capability and exposure are separate commits.** Make the capability work while users cannot see it, then expose it. The alternative ships a state where a user can pick something that does not work yet.
- **Open questions carry options, a recommendation and a cost.** "Anything I should watch out for?" cannot be answered. "Keep the old field or replace it — I recommend keeping it, two callers have not migrated" can.
- **Verification means real output.** Commands, exit status, test counts. Anything that could not be run is labelled unverified instead of being inferred.
- **Scope is a contract.** The changed-file list must match the "must do" list. Drive-by refactors, new dependencies and commits the developer did not ask for are out of bounds.
- **Someone else's uncommitted work is not input.** Check `git status` first; never stash, restore or reset it, and stage only your own lines.

## Workflow

```text
Phase 0  Size the task
  0.1 Three-line brief / full eight-section brief / full brief + human review
  ▼
Phase 1  Read-only investigation (no file is modified)
  1.1 Locate entry points and data flow
  1.2 Check the request against what the code actually does
  1.3 Read working-tree state and existing conventions
  ▼
Phase 2  Produce the alignment brief
  2.1 Fill all eight sections (assets/brief-template.md)
  2.2 Open questions: options + recommendation + cost of being wrong
  2.3 Run check_brief.py
  ▼
[Checkpoint Alignment]   ← stop; an explicit answer is required
  ▼
Phase 3  Batch plan
  3.1 Shippability criteria per commit
  3.2 Splitting techniques: additive first / contract first / capability vs exposure
  ▼
Phase 4  Implement batch by batch, verify each
  4.1 One batch at a time
  4.2 Build, tests and static checks with real output
  ▼
Phase 5  Handover note
  5.1 Changed files / verification results / gaps / risks
  ▼
[Checkpoint Handover]   ← stop; walk the acceptance criteria one by one
```

## What It Ships

| File | Role |
| --- | --- |
| `SKILL.md` | The workflow the agent follows, with both checkpoints |
| `assets/brief-template.md` | Copyable eight-section brief skeleton, including open questions and commit plan |
| `references/brief-writing.md` | How to write each section, what goes wrong when it is missing, long-lived vs per-task rules |
| `references/question-bank.md` | Questions grouped by risk: goal, scope, data, contract, auth, compatibility, performance, security, dependencies, handover |
| `references/stack-clauses.md` | Per-language, per-framework and frontend/backend clauses to stack onto the brief |
| `references/batch-plan.md` | Shippability criteria, splitting techniques, how to write acceptance criteria and rollback, counter-examples |
| `references/escalation.md` | Stop signals, tasks that should not be started at all, when to hand back to a human |
| `scripts/check_brief.py` | Structural validator for the brief |

The script is pure standard library — no dependencies to install.

## Quick Start

```bash
# 1. investigate read-only, then draft the brief from assets/brief-template.md
# 2. validate the brief before sending it
python skills/project-iteration/scripts/check_brief.py <brief.md>

# 3. after explicit confirmation, implement batch by batch
# 4. every batch: build + tests + static checks, paste the real output
```

## Reference Map

| File | Read when | Contents |
| --- | --- | --- |
| `assets/brief-template.md` | Phase 2 | Eight sections plus open questions and commit plan, ready to copy |
| `references/brief-writing.md` | Phase 2 | Per-section writing rules, consequences of omission, rule routing, size tiers |
| `references/question-bank.md` | Phase 2 | What to ask, grouped by risk, and how to phrase a question with options |
| `references/stack-clauses.md` | Phase 2, on demand | Language, framework and frontend/backend clauses |
| `references/batch-plan.md` | Phase 3 | Shippability criteria, splitting techniques, acceptance criteria, rollback, counter-examples |
| `references/escalation.md` | Any phase | Stop signals, tasks that need prerequisites, when a human must take over |
| `scripts/check_brief.py` | Phase 2 | Ten checks: required sections, scope split, acceptance items, open questions, commit blocks, placeholders, leftovers, execution wording, handover wording, recorded discrepancies |

Download: https://github.com/RK5123153/agent-skills-kit/releases/download/project-iteration-v1.0.0/project-iteration-1.0.0.zip
