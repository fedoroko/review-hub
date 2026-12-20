---
name: start-review
description: "Review local changes, a GitHub pull request or a GitLab merge request with the configured checks, report the result of each profile. Use when the user asks to review a diff, a branch, a PR or an MR."
---

# start-review

You are the coordinator: you run this skill in the main conversation, launch one worker per check and
assemble one report per profile. Don't hand coordination to another agent or run this skill with
`context: fork`.

Terms used across review-hub:

- **job**: a task a worker runs for the coordinator. The only jobs are checks.
- **check**: a read-only review job, defined in the configuration's `checks`.
- **pool**: the checks of one profile, as `resolve` prints them under `run-profiles`.
- **PR**: a GitHub pull request or a GitLab merge request.
- **static checks**: the project's `static` command (linters, tests), run before the rounds; for a
  PR, its CI instead.
- **executor**: [scripts/exec.py](../../scripts/exec.py), the queue of the commands run in a local
  review. It runs nothing itself: a caller claims a command, runs it with its own shell and records
  the exit code. Each command runs once, one at a time, and every check sees its result.
- **journal**: the executor's directory, `static/` of the review directory: `index.md` lists the
  runs, and `<id>.log` holds each run's output.
- **checkout state**: what you compare to see whether the local checkout changed. Record the output
  of `git status --porcelain`, `git diff HEAD` and
  `git ls-files -o --exclude-standard -z | xargs -0 -r sha256sum` (the hashes of untracked files
  that aren't ignored), all run from the repository root. Ignored build output doesn't count.
- **review directory**: where a review keeps its files, by [Review directory](#review-directory).
- **`<plugin-root>`**: the absolute path of the plugin, two levels above this skill's directory.
- **worker**: the fresh agent, with a clean context, that runs one job.
- **round**: one run of one profile's pool on the shared input, by [Run the rounds](#run-the-rounds).
- **execution failure**: the coordinator's record for a check that gave no valid response.

## Invariants

- A review makes only these writes:
  - one comment per profile on the reviewed PR, posted by the coordinator (`remote`);
  - the build output that `static` and the commands of the checks leave in the local checkout
    (`local`);
  - the files of the review directory.

  Everything else is read-only: the checks, git, GitHub, GitLab, the configuration and the host's
  plugins.
- A review doesn't fix the code: it reports what it found, and the user fixes it.
- A review covers one pinned revision: `base_sha` to the working tree for `local`, `base_sha` to
  `head_sha` for `remote`. Don't switch revisions during the review or give workers different ones.
- The rounds run only after the static checks pass, or when there are none.

## Workflow

1. Pick the source from what the user asks to review. A pull request or merge request URL on GitHub
   or GitLab, self-hosted instances included, means `remote`; a local repository means `local`. If
   the user asks to review another kind of URL, say that it isn't supported and stop. A ticket URL
   is the task, not the source.
2. [Get the task](#get-the-task).
3. Follow [Local review](#local-review) or [PR review](#pr-review).

## Get the task

The task is a reference to the requirements: a ticket URL or the path of a requirements file.

- If the user gave none, ask for it before launching checks. A PR URL doesn't count as the task; you
  can propose a ticket or file linked from the PR and ask the user to confirm it.
- If the user has no task to give, say that the review needs one, and stop.

Also take the optional artifacts (documentation, diagrams, related tickets) and context (constraints,
focus areas) the user already gave.

## Review directory

Every review keeps its files in `<reviews>/<project>/<branch>/<started-at>/`:

- `<reviews>`: `$XDG_STATE_HOME/review-hub/reviews`, or `~/.local/state/review-hub/reviews` if
  `XDG_STATE_HOME` isn't set.
- `<project>`: for `local`, `_local/` and the name of the repository root's directory; for `remote`,
  the PR's host and project path, such as `github.com/acme/billing`.
- `<branch>`: the checked-out branch for `local`, the PR's source branch for `remote`. A detached
  HEAD is `detached-<short SHA>`.
- `<started-at>`: the UTC time you create the directory, such as `2026-12-03T14-05-12Z`.

In `<project>` and `<branch>`, replace every character outside `A-Za-z0-9._-` with `-`. Keep the `/`
after `_local` and between the parts of a remote project path. The directory is outside the
checkout, so its files never enter the reviewed diff.

Write each file as soon as you have its content:

| File | Content |
|---|---|
| `config.json` | the output of `resolve` |
| `input.json` | the shared input |
| `static/` | the journal (`local`) |
| `<profile>/responses/<check>.json` | a check's valid response, as returned |
| `<profile>/responses/<check>.txt` | a check's execution failure: the reason, then the raw response if there is one |
| `<profile>/report.md` | the profile's report |
| `comment.txt` | a line `<profile>: <URL>` for each published comment (`remote`) |

Each profile has its own `<profile>` directory, and all profiles share one journal.

## Local review

1. Resolve the repository to the absolute path of its root, and `base_sha` to a full commit SHA:
   - a base the user named;
   - on another branch, the merge base of `HEAD` and the default branch, `origin/main` or
     `origin/master` if the remote has one, else the local `main` or `master`. It is the commit the
     branch started from, so new commits on the default branch stay out of the review;
   - on the default branch itself, or when the default branch is unclear, ask the user for the base.

   The review covers the checked-out branch. If the user names another branch, ask them to check it
   out first: the review doesn't switch branches.
2. Create the [review directory](#review-directory).
3. [Resolve the configuration](#resolve-the-configuration) with
   `--project-config <repository>/.review-hub/config.yml`.
4. The scope is the diff from `base_sha` to the current working tree, uncommitted and untracked
   changes included; [check-prompt.md](references/check-prompt.md#filling-the-template) defines it
   exactly. [Build the input](#build-the-input) with `repository`.
5. Create the journal:
   `python3 <plugin-root>/scripts/exec.py --journal <review directory>/static init --lease <check-timeout>`.
6. Pass the [static gate](#static-gate). If it stops the review, stop here.
7. Record the checkout state, then [run the rounds](#run-the-rounds). Don't change the checkout
   until they end. If its state changed meanwhile, list the changed files in every report.
8. Give the reports in the conversation, one after another in the order of `run-profiles`.

## Static gate

For a local review. Skip it if `static` is `null`. `<exec>` below stands for
`python3 <plugin-root>/scripts/exec.py --journal <journal> --owner static`.

1. Record the checkout state.
2. Claim `static`: `<exec> claim '<static>'`, with the command quoted for the shell. Run the line
   the claim prints, from the repository root, then call `finish` with the exit code, as the claim
   says.
3. Exit code 0: the static checks passed. If the checkout state changed, list the changed files and
   ask the user whether to continue with these changes in the reviewed diff or stop.
4. Any other code: report the command and the end of its output, `<exec> show <id>`, with the log's
   path. Ask the user to fix it and start the review again, and stop.

## PR review

[remote.md](references/remote.md) says how to reach the PR and read it without a checkout.

1. [Resolve the PR](references/remote.md#resolve-the-pr). You need no local path, checkout or SHA
   from the user. If the PR can't be resolved, report it; don't switch to a local repository.
2. Create the [review directory](#review-directory).
3. Read `.review-hub/config.yml` from the PR's repository at `head_sha`. Then
   [resolve the configuration](#resolve-the-configuration): if the file exists, pass
   `--project-config -` with its content on stdin; if it doesn't, leave the option out.
4. Read the status of the PR's CI at `head_sha`.
   - Every CI job passed: the static checks passed. Skipped jobs, jobs allowed to fail and jobs
     waiting for a manual start don't count against it.
   - A CI job failed or was cancelled: report which ones, ask the user to fix them, and stop without
     a round.
   - CI is still running: tell the user to start the review again when it finishes, and stop.
   - The PR has no CI: go on, and say so in the report.
5. The scope is the committed PR change from `base_sha` to `head_sha`. Local changes are outside it,
   and intermediate commits aren't reviewed one by one.
6. [Build the input](#build-the-input) with `pr_url` and `head_sha`, then
   [run the rounds](#run-the-rounds).
7. [Check the result revision](references/remote.md#check-the-result-revision) once, after every
   round has ended.
8. Deliver the reports by
   [Publish the final comment](references/remote.md#publish-the-final-comment).

If the user asks for another review after the PR changed, start a new review from the first step.

## Resolve the configuration

Run [resolve](../../config/config.md#resolve) in the main conversation. Pass:

- `--project-config` as your source section says;
- `--profile <name>` for every profile the user named, such as "review this with profiles default
  and strict". They replace the configuration's `run-profiles`.

If the command fails, report the error and stop: don't fall back to the defaults or a partial pool.
If it reports that PyYAML is missing, tell the user to run `pip install pyyaml`.

Keep the result for the whole review. Then check that every check of the printed pools, the
profiles that run, is available, as [Choose how to launch](references/start-check.md#choose-how-to-launch)
says. If some aren't:

1. List each with its profile, `plugin:target` and what is wrong, such as "not installed" or
   "disabled".
2. Ask the user whether to go on without them or stop, so they can install or enable them. Don't
   install, enable or replace anything yourself.
3. If the user goes on, don't launch those checks. Record an execution failure for each, with the
   reason, so the report lists it as `inconclusive`.

## Build the input

Once per review, before the first round.

1. Check that you can open the task, the ticket or the file. Resolve a relative path from the
   repository for `local`, or from the PR's repository at `head_sha`. Only check access: don't pass
   its content to the workers. If you can't open it, ask the user for a task reference you can
   open; don't invent requirements.
2. Build the shared input by the [input contract](../../contracts/input.md). Fill `source`,
   `base_sha`, `task`, `artifacts` (`[]` if none) and `context` (`""` if none), plus the fields your
   source section names. Keep the task and artifacts as references: each worker reads what its
   check needs.
3. Write it to `input.json` in the review directory.

## Run the rounds

`resolve` prints a pool for every profile the review runs, under `run-profiles`: those of the
configuration's `run-profiles`, or those the user named. Each profile gets its own round on the same
code, and no profile sees another's results.

1. Queue the checks of every pool, profile by profile in the order of `run-profiles`. A check that is
   in several profiles gets its own worker in each.
2. Launch them by [start-check](references/start-check.md), all with the same input. Run at most
   `max-concurrent-checks` workers at once across all profiles, fewer if the host requires it.
   Start the next check as soon as a slot frees.
3. A check that ends `inconclusive` or with an execution failure doesn't stop the others. Collect each
   response or execution failure under its profile and the check's `name`.
4. For `local`, once a check is finished (it responded, failed or timed out), release the runs it
   left claimed, even if its worker still runs. Otherwise they hold the queue:
   `python3 <plugin-root>/scripts/exec.py --journal <journal> --owner <owner> release`, with the
   owner from its prompt.
5. Wait until every check of every profile has a response or an execution failure. Then build one
   report per profile by the [report template](references/report.md), in the order of
   `run-profiles`. Build each from that profile's responses only, without merging findings across
   profiles.
