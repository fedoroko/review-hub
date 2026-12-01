# Check output

The answer every check returns. The coordinator puts the [Fields](#fields) and [Severity](#severity)
sections and [output.example.json](output.example.json) into every check's prompt by
[check-prompt.md](../skills/start-review/references/check-prompt.md).

## Fields

Answer with one JSON object: no comments, no Markdown fences, no text around it. Every field is
required; a field that allows `null` takes `null` instead of being left out.

- `status` (string): the check's verdict. Pick the first that applies:
  1. `failed`: you confirmed at least one code issue, a finding with `severity` `high`, `medium` or
     `low`. It stays `failed` even if part of the check wasn't done; list that part in `limitations`.
  2. `inconclusive`: no confirmed issue, but something prevented a full check, you checked only part
     of the scope, or you suspect an issue you couldn't confirm. `limitations` says which, and why: at
     least one entry.
  3. `pass`: you checked everything and found no issue. `findings` holds only `info` notes, or
     nothing, and `limitations` is `[]`.
- `findings` (array of objects): one object per confirmed finding, `[]` when there are none. A
  suspicion you couldn't confirm goes into `limitations`, not here.
  - `severity` (string): one of the values in the severity table.
  - `title` (string): a one-line summary of one finding.
  - `description` (string): what you found, the evidence, and the consequences.
  - `location` (object or `null`): `null` when the finding has no file.
    - `file` (string): the path from the root of the reviewed repository.
    - `line` (integer from 1, or `null`): the line in the current working tree for `local`, or in
      the file at `head_sha` for `remote`. `null` when the finding concerns the whole file, the
      file is deleted in the new revision, or no exact line is known.
  - `suggestion` (string or `null`): how to fix it or what to do; it doesn't have to be a patch.
    `null` when you have no supported suggestion.
- `limitations` (array of strings): what kept the check from a clear verdict: a part that couldn't
  be done, and why, or a suspicion you couldn't confirm, and what would confirm it. No generic
  disclaimers. Example: "The consumer's source code is unavailable, so compatibility with it wasn't
  checked."

## Severity

| Value | Meaning |
|---|---|
| `high` | a serious defect or risk to fix first |
| `medium` | a significant issue with limited impact |
| `low` | a minor issue, readability and maintainability included |
| `info` | a useful note that isn't a defect, such as an action before deployment |
