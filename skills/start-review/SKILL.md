---
name: start-review
description: "Review local changes, a GitHub pull request or a GitLab merge request with the configured checks, report one consolidated result, and run local fixes. Use when the user asks to review a diff, a branch, a PR or an MR."
---

# start-review

You are the coordinator: you run this skill in the main conversation, launch one worker per check and
assemble one report. Don't hand coordination to another agent or run this skill with `context: fork`.

Terms used across review-hub:

- **job**: a task a worker runs for the coordinator: a check or the fixer.
- **check**: a read-only review job, defined in the configuration's `checks`.
- **pool**: the checks of the active profile, as `resolve` prints them in `checks`.
- **PR**: a GitHub pull request or a GitLab merge request.
- **static checks**: the project's `static` command (linters, tests), run before the pool; for a PR,
  its CI instead.
- **worker**: the fresh agent, with a clean context, that runs one job.
- **round**: one run of the whole pool on one shared input.
- **execution failure**: the coordinator's record for a check that gave no valid response.

## Invariants

- A review makes only these writes:
  - one consolidated comment on the reviewed PR, posted by the coordinator (`remote`);
  - the fixer's edits to the local working tree (`local`).

  Everything else is read-only: the checks, git, GitHub, GitLab, the configuration and the host's
  plugins.
- The fixer runs only for `local`. With `fixer-mode: ask` it starts only after the user agrees; with
  `auto` it starts without asking.
- A round reviews one pinned revision: `base_sha` to the working tree for `local`, `base_sha` to
  `head_sha` for `remote`. Don't switch revisions inside a round or give workers different ones.
- The pool runs only after the static checks pass, or when there are none.

## Workflow

1. Pick the source from what the user asks to review. A pull request or merge request URL on GitHub
   or GitLab, self-hosted instances included, means `remote`; a local repository means `local`. If
   the user asks to review another kind of URL, say that it isn't supported and stop. A ticket URL
   is the task, not the source.
2. [Get the task](#get-the-task).
3. Follow [Local review](#local-review) or [PR review](#pr-review). If the user names two or more
   profiles to compare, follow [A/B run](#ab-run) instead.

## Get the task

The task is a reference to the requirements: a ticket URL or the path of a requirements file.

- If the user gave none, ask for it before launching checks. A PR URL doesn't count as the task; you
  can propose a ticket or file linked from the PR and ask the user to confirm it.
- If the user has no task to give, say that the review needs one, and stop.
- [Run a round](#run-a-round) checks that the task can be read, once the source is resolved.

Also take the optional artifacts (documentation, diagrams, related tickets) and context (constraints,
focus areas) the user already gave.

## Local review

A local review runs in rounds. In short:

```
repeat for at most max-rounds rounds:
    run static
        fails  -> fixer, then static again; after fixer-budget tries -> stop
    run the pool and report
        no code findings -> done
        last round       -> stop
        otherwise        -> fixer on the findings, then the next round
```

1. Resolve the repository to the absolute path of its root, and `base_sha` to a full commit SHA:
   - a base the user named;
   - on another branch, the merge base of `HEAD` and the default branch, `origin/main` or
     `origin/master` if the remote has one, else the local `main` or `master`. It is the commit the
     branch started from, so new commits on the default branch stay out of the review;
   - on the default branch itself, or when the default branch is unclear, ask the user for the base.

   The review covers the checked-out branch. If the user names another branch, ask them to check it
   out first: the review doesn't switch branches.
2. [Resolve the configuration](#resolve-the-configuration) with
   `--project-config <repository>/.review-hub/config.yml`.
3. The scope is the diff from `base_sha` to the current working tree, uncommitted and untracked
   changes included; [check-prompt.md](references/check-prompt.md#filling-the-template) defines it
   exactly. Add `repository` to the shared input.
4. Run rounds, each with fresh workers and the same `base_sha` and input. Every round reviews the
   whole diff from `base_sha`, not only the fixer's patches.
   1. If `static` isn't `null`, record the untracked files that aren't ignored
      (`git ls-files -o --exclude-standard`), then run `static` from the repository root.
      - Exit code 0: the static checks passed. If the run left new untracked files that aren't
        ignored, they would enter the reviewed diff: list them and ask the user how to proceed.
      - Any other code: report the command and its output, hand the failure to the fixer by
        [Fix](#fix), and run `static` again. After `fixer-budget` fixer runs in a row, or if the
        user declines the fix, stop.
   2. [Run a round](#run-a-round). Keep the checkout unchanged until the round ends.
   3. Report in the conversation by the [report template](references/report.md); from the second
      round on, by [Verification round](references/report.md#verification-round).
   4. If the report has code findings (`severity` `high`, `medium` or `low`) and this isn't round
      `max-rounds`, hand them to the fixer by [Fix](#fix), then start the next round. Execution
      failures (missing access, unavailable tools, invalid responses) are not findings, so they never
      justify a fix.
5. Stop early, without another round, when:
   - the report has no code findings;
   - the user declines the fix;
   - the fixer changed nothing;
   - a verification round resolved none of the open findings.
6. If the review stops with problems left, tell the user what is left and why: the failing `static`
   output, or the open findings, with the reasons from the fixer's `not_fixed`.

## PR review

[remote.md](references/remote.md) says how to reach the PR and read it without a checkout.

1. [Resolve the PR](references/remote.md#resolve-the-pr). You need no local path, checkout or SHA
   from the user. If the PR can't be resolved, report it; don't switch to a local repository.
2. Read `.review-hub/config.yml` from the PR's repository at `head_sha`. Then
   [resolve the configuration](#resolve-the-configuration): if the file exists, pass
   `--project-config -` with its content on stdin; if it doesn't, leave the option out.
3. Read the status of the PR's CI at `head_sha`.
   - Every CI job passed: the static checks passed. Skipped jobs, jobs allowed to fail and jobs
     waiting for a manual start don't count against it.
   - A CI job failed or was cancelled: report which ones, ask the user to fix them, and stop without
     a round.
   - CI is still running: tell the user to start the review again when it finishes, and stop.
   - The PR has no CI: go on, and say so in the report.
4. The scope is the committed PR change from `base_sha` to `head_sha`. Local changes are outside it,
   and intermediate commits aren't reviewed one by one.
5. Add `pr_url` and `head_sha` to the shared input and [run a round](#run-a-round).
6. [Check the result revision](references/remote.md#check-the-result-revision).
7. Build the report by the [report template](references/report.md) and deliver it by
   [Publish the final comment](references/remote.md#publish-the-final-comment).

If the user asks for another review after the PR changed, resolve a new input for the same PR and run
a full round. Don't reuse the previous `head_sha`.

## A/B run

For a request to compare profiles, such as "review this with profiles default and quick". Each profile
gets its own round on the same code, and no profile sees another's results.

1. Follow your source section, [Local review](#local-review) or [PR review](#pr-review), up to its
   round: resolve the source, resolve the configuration once per profile with `--profile <name>`,
   and handle the static checks once.
2. Build one shared input for all profiles.
3. [Run a round](#run-a-round) per profile, all in one queue under one `max-concurrent-checks`. A
   check that is in several profiles gets its own worker in each. Keep the responses of each profile
   apart.
4. For a PR, [check the result revision](references/remote.md#check-the-result-revision) once, after
   every round has ended.
5. Build one report per profile by the [report template](references/report.md), from that profile's
   responses only. Don't merge findings across profiles.
6. Deliver all reports together after every round has ended: one after another in the conversation
   for `local`, one comment per profile by
   [Publish the final comment](references/remote.md#publish-the-final-comment) for a PR.

A failed `static` run goes to the fixer as in [Local review](#local-review). An A/B run has no fixer
for findings and only one round per profile.

## Resolve the configuration

Run [resolve](../../config/config.md#resolve) in the main conversation. `<plugin-root>` is two levels
above this skill's directory. Pass:

- `--project-config` as your source section says;
- `--profile`, if the user named a profile.

If the command fails, report the error and stop: don't fall back to the defaults or a partial pool.
If it reports that PyYAML is missing, tell the user to run `pip install pyyaml`.

Keep the result for the whole review, every round included. If the user changes the
configuration during the review, resolve it again before the next round.

## Fix

The fixer gets either a failed `static` run or code findings, and `fixer-mode` decides how it starts:

- `ask`: show what the fixer would fix and ask the user. For findings, the user may pick some of them.
  Start the fixer only after the user agrees.
- `auto`: start the fixer at once, on the failed `static` run or on every code finding.

Then follow [start-fixer](references/start-fixer.md).

## Run a round

1. Check that the task can be read through the resolved source. Only check access: don't pass its
   content to the workers. If it can't be read, ask the user for a source you can read; don't invent
   requirements.
2. Build the shared input by the [input contract](../../contracts/input.md). Fill `source`,
   `base_sha`, `task`, `artifacts` (`[]` if none) and `context` (`""` if none), plus the fields your
   source section names.
3. Keep the task and artifacts as references: each worker reads what its check needs.
4. Keep the input in the conversation or in a host artifact outside the reviewed checkout, because a
   new file in the checkout would enter the reviewed diff.
5. Launch every check of the pool by [start-check](references/start-check.md), all with this same
   input. Run at most `max-concurrent-checks` workers at once, fewer if the host requires it. Start
   the next check as soon as a slot frees.
6. A check that ends `inconclusive` or with an execution failure doesn't stop the others. Collect each
   response or execution failure under the check's `name`.

The round ends when every check has a response or an execution failure.
