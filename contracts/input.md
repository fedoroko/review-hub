# Check input

The shared input of a round. The coordinator builds one object by this reference and gives it
unchanged to every check. [input.example.json](input.example.json) is a PR review; a local example
is in [Local fields](#local-fields).

## Common fields

- `source` (string, required): `local` or `remote`. It sets how every check reads the code: from
  the local checkout, or from a PR through a GitHub or GitLab integration, without a checkout.
- `base_sha` (string, required): a full commit SHA, fixed for the round.
  - `local`: the reviewed diff runs from this commit to the current working tree, with committed,
    staged, unstaged and untracked non-ignored changes.
  - `remote`: the merge base of the PR's target branch and `head_sha`, the commit the platform
    computes the PR's diff from; not the target branch's current tip. The reviewed diff runs from it
    to `head_sha`.
- `task` (string, required): a ticket URL or the path of a requirements file, not the requirements
  text. A PR URL doesn't count as the task. A relative path is read from `repository` for `local`,
  or from the PR's repository at `head_sha` for `remote`.
- `artifacts` (array of strings, optional): URLs or paths of other material, such as documentation,
  diagrams or related tickets. Relative paths resolve like `task`; external URLs and absolute local
  paths keep their own source. A missing field or `[]` means none.
- `context` (string, optional): the user's explanations, constraints or focus areas. It doesn't
  replace `task`. A missing field or `""` means none.

## Local fields

- `repository` (string): the absolute path of the repository root.

`local` has no `pr_url` or `head_sha`:

```json
{
  "source": "local",
  "repository": "/home/dev/src/billing-api",
  "base_sha": "3f1c9a7e5b2d4c6a8e0f1b3d5c7a9e1f2b4d6c8a",
  "task": "docs/tasks/BILL-1342.md",
  "artifacts": [],
  "context": ""
}
```

## Remote fields

`remote` has no `repository`.

- `pr_url` (string): the URL of the PR, a GitHub pull request or a GitLab merge request, as the user
  gave it.
- `head_sha` (string): a full commit SHA, the last commit of the PR's branch. Files are read at this
  SHA, never at a branch name. The coordinator reads it from the PR, never asks the user.
