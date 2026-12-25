# annotation-review

Review two model outputs side by side — with two-level labels, concrete remarks and a deterministic self-check.

Category: Quality / Annotation Review

## What it covers

Side-by-side evaluation of two outputs (A/B): which one is better, where it is better, and where it is worse.
The method is a workflow plus a label taxonomy plus a copyable report skeleton plus a checker — it is not tied
to one platform, so swapping in your own label names works.

Seven dimensions: overall satisfaction (mandatory), instruction following, material fidelity and factual
errors, calculation and logic, professional value, information presentation, visual quality.

## Highlights

- **Overall judgment first** — the overall call is made on its own, from the real usage scenario, not derived by weighting the dimensions. A mismatch between the two is a finding, not a detail.
- **Two-level labels** — L1 is the category, L2 is the concrete behaviour; a remark must reach L2, meaning "where it is" plus "how it affects use".
- **Three branches, stated explicitly** — non-tie needs at least one labelled side with a remark; a tie needs both sides labelled and described; a skip needs a reason. Blank is never an answer.
- **Labels follow the verdict** — the winner does not carry negative labels, the loser does not carry positive ones. This is the most common low-level mistake and the script catches it.
- **A checker that catches the mechanical errors** — reversed labels, overall opposite to every dimension, identical remarks on both sides, remarks copied across dimensions or across questions, remarks that are just "more professional", and reports where nothing was decided.
- **Honest about its limits** — the script checks form, not truth. Whether a remark is factually right, whether a dimension was mis-assigned, whether a remark was copied from the prompt: those still need a human.

## What it is not

Not a code review (see `project-iteration`), not a documentation system (see `project-docs`),
not a note-writing methodology (see `md-note-writer`), and not a rewrite pass on a single output.

## Usage

```bash
python scripts/check_remarks.py path/to/review.md     # check a filled report
python scripts/check_remarks.py --selftest            # run the built-in positive and negative cases
```

Start from `assets/review-template.md`; the checker parses its table structure.

## Links

[SKILL.md](./SKILL.md) · [中文说明](./README.zh-CN.md)
