# annotation-review

Review two model outputs side by side — with two-level labels, concrete remarks and a deterministic self-check.

Category: Quality / Annotation Review · Version 1.4.6

## What it covers

Side-by-side evaluation of two outputs (A/B): which one is better, where it is better, and where it is worse.
The method is a workflow plus a label taxonomy plus a copyable report skeleton plus a checker — it is not tied
to one platform, so swapping in your own label names works.

Seven dimensions: overall satisfaction (mandatory), instruction following, material fidelity and factual
errors, calculation and logic, professional value, information presentation, visual quality.

## Highlights

- **Overall judgment first** — the overall call is made on its own, from the real usage scenario, not derived by weighting the dimensions. A mismatch between the two is a finding, not a detail.
- **A tie is the last resort** — at most one non-conclusive option ("both good" / "both bad" / skip) per card, and before writing one you look for the difference: list what each side actually did against that dimension's criteria, and pick a side as soon as one is better on any of them, even slightly.
- **Judgment standards, written down** — every defect is graded first (fatal / substantive / minor); only substantive ones earn a negative label. The single choice may also rest on a concrete advantage on the criteria, so the winner needs no label at all where the platform has none to give.
- **Two-level labels** — L1 is the category, L2 is the concrete behaviour; a remark must reach L2, meaning "where it is" plus "how it affects use".
- **Three branches, stated explicitly** — a non-tie needs a remark on both sides; a tie needs both sides described; a skip needs a reason. Blank is never an answer.
- **Labels follow the verdict** — the winner does not carry negative labels, the loser does not carry positive ones. This is the most common low-level mistake and the script catches it.
- **A checker that catches the mechanical errors** — reversed labels, overall opposite to every dimension, identical remarks on both sides, remarks copied across dimensions or across questions, remarks that are just "more professional", an overall tie while a hard dimension already picked a winner, more than one non-conclusive option per card, and reports where nothing was decided.
- **Honest about its limits** — the script checks form, not truth. Whether a remark is factually right, whether a dimension was mis-assigned, whether a remark was copied from the prompt: those still need a human.

## What it is not

Not a code review (see `project-iteration`), not a documentation system (see `project-docs`),
not a note-writing methodology (see `md-note-writer`), and not a rewrite pass on a single output.

## What's in the box

| File | What it is |
| --- | --- |
| `references/dimensions.md` | the seven dimensions with their two-level label tables |
| `references/judgment.md` | the judgment standards: defect grading, how to attach a label, how the overall call lines up with the three hard dimensions |
| `references/remarks.md` | how to write a remark: three parts, good/bad pairs, six taboos |
| `references/de-ai-tone.md` | the de-AI rules that can be checked on a 100–300 character remark |
| `references/pitfalls.md` | the low-level error list and the pre-delivery checklist |
| `references/platform-workflow.md` | picking up a task, checking against the source, filling the platform answer card |
| `assets/review-template.md` | the report skeleton the checker parses — for drafting and report-mode checks, not the delivery format |
| `assets/card-example.json` | sample answer-card data |
| `scripts/check_remarks.py` | the checker; `--card` validates answer-card data too |
| `scripts/make_card.py` | renders answer-card JSON into an HTML card with a copy button per remark |

## Usage

```bash
python scripts/check_remarks.py path/to/review.md     # check a filled report
python scripts/check_remarks.py --selftest            # run the built-in positive and negative cases
python scripts/check_remarks.py --card path/to/card.json   # check answer-card data
python scripts/make_card.py path/to/card.json out.html     # render the answer card
```

Start from `assets/review-template.md`; the checker parses its table structure.
Delivery is an HTML answer card embedded in the chat (`::orca-visual`), generated into the
session scratch directory — no extra file for you to open.

## Links

[SKILL.md](./SKILL.md) · [中文说明](./README.zh-CN.md)
