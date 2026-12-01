# Fixer output

The answer the fixer returns after a fix, and the shape the coordinator checks.
[fixer.example.json](fixer.example.json) is an example.

## Fields

Answer with one JSON object: no comments, no Markdown fences, no text around it. Every field is
required.

- `changed_files` (array of strings): the files you changed, created or deleted, as paths from the
  repository root.
- `fixed` (array of strings): what you fixed: finding IDs such as `F1`, or `static` for a failed
  static check run.
- `not_fixed` (array of objects): what you were asked to fix and didn't.
  - `id` (string): the finding ID, or `static`.
  - `reason` (string): why, such as a needed decision or a fix that would reach beyond the finding.
- `verified_with` (array of strings): the commands you ran to check your fix, such as a test run.
  `[]` if you ran none.

Every ID you were given appears exactly once, in `fixed` or in `not_fixed`.
