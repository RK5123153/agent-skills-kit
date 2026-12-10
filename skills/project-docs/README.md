# project-docs Skill

## What Is This?

`project-docs` establishes and maintains a `docs/` documentation system for a software project: the root README acts as the storefront, `docs/` holds second-level subdirectories (architecture / stack / api / manual, plus optional adr / dev / roadmap), and `docs/README.md` is the single index that stays in two-way sync with the files on disk.

It is **not** a template collection. It is a convention plus two deterministic scripts: the directory contract, five writing principles, an index synchronizer, and a validator.

The skill carries no project-specific facts. It states *methods* — how to decide what deserves a document, how to keep generated artifacts honest, how to retire documentation that has stopped describing reality — rather than conclusions about one particular repository.

## Core Ideas

- **Anything generatable is generated.** API reference, directory tree, dependency list, config table — all of it comes out of deterministic scripts. Hand-written prose covers only what no generator can produce: *why* a design was chosen, where the traps are, what the boundaries are.
- **The index is the only entry point.** `docs/README.md` and the disk are in two-way correspondence, enforced by a script rather than by memory. An index that drifts is worse than no index — readers click through to a 404 and distrust the whole tree.
- **Documents describe the present.** What the system is now, how to use it, why it was built that way. Not change plans, not execution logs — git is the right home for those.
- **Generated and authored are separated.** Sources live in hand-edited directories, artifacts in `generated/`, and every artifact carries a `source-hash` so the validator can tell "the source changed" from "someone hand-edited the output".
- **Retired means deleted.** A document that no longer describes reality is removed; git history already records it. The one exception is an ADR: a decision record answers "why did we choose this?", and that question never expires.

## Workflow

```text
Phase 1  Audit
  1.1  Does each document still describe reality?
  1.2  Keep / update / delete / turn into an ADR
  ▼
[Checkpoint Disposition]   ← deletion is irreversible; get explicit confirmation
  ▼
Phase 2  Structure
  2.1  Pick the subdirectory set (four core, rest on demand)
  2.2  First version of each; generate before hand-writing
  ▼
Phase 3  Index
  3.1  Write the "Directory notes" section by hand
  3.2  Run sync_index.py to build the file table
  ▼
Phase 4  Generation
  4.1  API documentation (choose the tool by stack — see references/api-docs.md)
  4.2  Other artifacts: tree, dependencies, config tables
  ▼
Phase 5  Validate
  5.1  check_docs.py must be clean
  ▼
[Checkpoint Handover]   ← report shape, what is generated, what was deleted
```

## What It Ships

| File | Role |
| --- | --- |
| `SKILL.md` | The workflow the agent follows |
| `references/structure.md` | Directory contract: what belongs in each subdirectory, and what does not |
| `references/principles.md` | The five principles, each with a counter-example |
| `references/api-docs.md` | How to configure API documentation: per-stack OpenAPI tool table, the zero-framework approach, renderers, where the spec lives |
| `references/artifacts.md` | Rules for all generated artifacts: what to generate, marker format, validation |
| `references/indexing.md` | Index format, the `summary` convention, link rules |
| `assets/index-template.md` | `docs/README.md` skeleton |
| `assets/doc-templates/*.md` | Per-subdirectory skeletons (architecture, stack, api, manual, adr) |
| `scripts/sync_index.py` | Rebuilds the index table from what is actually on disk |
| `scripts/check_docs.py` | Validates index/disk parity, link reachability, artifact freshness |

Both scripts are pure standard library — no dependencies to install.

## Quick Start

```bash
# 1. audit the existing docs/ directory, get a disposition list
# 2. lay out the structure from assets/
# 3. build the index
python skills/project-docs/scripts/sync_index.py <project-root>

# 4. validate (wire this into CI)
python skills/project-docs/scripts/check_docs.py <project-root>
```

## Reference Map

| File | Read when | Contents |
| --- | --- | --- |
| `references/structure.md` | Phase 2 | Directory contract, naming rules, scope boundaries, what never belongs in `docs/` |
| `references/principles.md` | Phase 1 | The five principles with positive and negative examples |
| `references/api-docs.md` | Phase 4 | OpenAPI tools per stack, the zero-framework approach, renderers, spec placement |
| `references/artifacts.md` | Phase 4 | What to generate, the marker format, freshness checks |
| `references/indexing.md` | Phase 3 | Index layout, `summary` convention, link rules, validator checks |
| `scripts/sync_index.py` | Phase 3 | Regenerates the index table from disk |
| `scripts/check_docs.py` | Phase 5 | Ten checks: index parity, directory notes, summaries, links, artifact hashes |
