---
name: product-to-skill
description: Turn an executable data product (a folder with manifest.json, product/ and workflow/ that follows the executable data product contract of Paper2EarthData) into a case skill that tells an agent how a dataset of this kind was built - steps, decisions and their reasons, data preparation, settings, checks, lessons - with the construction scripts as references to follow, copy or adapt. Use when the know-how of a built dataset should serve the construction of new datasets; works for any product that follows the contract.
---

# Product to skill

A dataset that was built as an executable data product carries its know-how in its own files: the README, the
decisions with their reasons, the settings, the steps and their scripts, the checks and a sample input. This skill
compiles those files into a case skill with a fixed template, so that an agent building a new dataset of the same kind
can see how we did it and take over what fits. A case skill is guidance plus reference scripts; it does not operate
the product. Running, querying or rebuilding a product is the MCP server's job; the two do not overlap.

## Steps

1. **Generate.** Run the generator on the product folder:

   ```bash
   paper2earthdata guide <product_dir> --out <skills_dir> [--name <case-name>]
   ```

   It writes `<skills_dir>/<case-name>/` with `SKILL.md`, `references/` (data, settings, decisions, checks),
   `scripts/reference/` (every step script and its helpers, unchanged, and the workflow notes) and, when the product's
   sample input is small, `examples/sample_input/`. The data of the product are never copied.

2. **Fill the narrative.** The generator leaves `<!-- FILL ... -->` markers where prose is needed: how the method
   works, how the result was checked and, when the product states none, its limits. Write them from the product's own
   files (README, workflow notes, decisions, data quality report). Do not add methods, numbers or claims that these
   files do not state, and do not describe how to operate the product.

3. **Check.** Run the checker; it must report no problem before the skill is used:

   ```bash
   python -m paper2earthdata.guides.check <skills_dir>/<case-name>
   ```

   It checks the frontmatter, the fixed sections, that no FILL marker remains, that the reference files and scripts
   exist, that every file the skill names exists, and that the skill does not describe operating the product.

## The fixed template

Every case skill has these sections, in this order: What this task is; When to use this skill; How we did it; Key
decisions; Data preparation; Settings we used; How we checked the result; Lessons and limits; Reference scripts;
Provenance. Tables come from the product's files and are regenerated, not edited; edit only the FILL prose.

## Rules

- The skill describes; it does not prescribe. A new dataset follows the reasons, not the letter: keep a step or a
  setting where its reason still holds, change it where the new data require it, and record the change.
- Keep the case skill's `SKILL.md` short; detail lives in `references/` and `scripts/reference/`.
- Regenerate the skill whenever the product changes; the generator is deterministic.
