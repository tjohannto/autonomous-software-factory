<!-- Pull requests for this repository must target `dev`, never `main`. -->

## Summary

<!-- What changed and why (2–3 sentences). -->

## Linked issue

<!-- e.g. Closes #123 -->

## Verification evidence

<!-- Commands run and their results, e.g. output summary of: python3 -m unittest discover -s tests -v -->

- [ ] `python3 -m unittest discover -s tests -v` passes

## Documentation updates

<!-- List updated docs (README.md, SKILL.md, prompts, templates) or state "None needed" and why. -->

## Factory gate evidence (only if this PR changes `src/` or references a spec)

<!-- Checked by .github/workflows/factory-gates.yml; delete this section for docs/prompt-only PRs. Marker format: .agents/skills/software-factory/templates/pr-template.md -->

* **Spec File:** `specs/[story-name].md`
* **RED evidence:** [command, skeleton commit, failing result]
* **GREEN evidence:** [command, implementation commit, passing result]
* **Gate verdict:** [PASS / BLOCKED / NOT CHECKED (reason)]
