# review-hub

A code review framework: run any set of checks on a change and get one merged report per profile. Each check is
an agent or a skill that reviews the change for one concern. Plug in the review skills you trust and
tune the set to your team. The bundled checks are meant to be worth running as they ship.

The checks run in parallel on the same input, and a coordinator merges their answers into a report.

## Entities

- **Check**: an installed agent or skill that reviews the change for one concern, read-only, and
  answers in the [output format](contracts/output.md): a status and findings.
- **Profile**: a named list of checks. The profiles that run decide which checks the review runs;
  with several, you get a report per profile to compare.
- **Static checks**: a configurable set of static checks, such as linters and tests, run by one
  command (usually a script) before the review starts. Their results are kept, so the review checks
  don't run the same tools again. For a PR, its CI plays this part.
- **Executor**: the queue through which local checks run builds and tests, so every command runs
  once and its result is shared. See [Permissions](#permissions).

## How a review runs

Ask the agent to review your local changes, or give it a GitHub PR or GitLab MR URL. This runs the
`start-review` skill:

1. **Source and task.** A PR or MR URL means a remote review; otherwise the agent reviews the
   checked-out branch of your local repository. Every review needs a link to the task, a ticket or
   a requirements file: the agent asks for it if you didn't give one.
2. **What is reviewed.**
   - Local: the diff from the commit your branch started from (its merge base with `main` or
     `master`, or a commit you name) to the working tree, uncommitted and untracked files included.
   - PR: the diff from the merge base to the PR's head commit. The agent reads it without a clone,
     through a GitHub or GitLab integration you have connected, such as an MCP server or the `gh`
     and `glab` CLIs. It never sends raw HTTP requests.
3. **Configuration.** The agent merges the [config levels](#configuration) and takes the checks of
   the [profiles](#checks-and-profiles) that run. For a PR, the project config comes from the
   PR's branch. If a check of those profiles isn't installed or is disabled, the agent tells you and
   asks whether to go on without it; it never installs anything.
4. **Static gate.**
   - Local: your `static` command runs, usually a script with your linters and tests. If it fails,
     you get its output and the review stops.
   - PR: the agent reads the CI status. Red CI stops the review, running CI means "come back when it
     finishes", and a PR without CI is reviewed with a warning in the report. Nothing runs locally.
5. **Checks.** Every check runs in parallel as a fresh agent: same input, its own concern,
   read-only. A local check that needs to build the project or run a tool, such as the tests with a
   race detector, claims the command through the executor. Commands run one at a time, each only
   once, and every check sees the result, `static` included.
6. **Report.** The agent merges the answers into one report per profile: findings by severity,
   duplicates merged, and the result of every check.
   - Local: the reports go to the conversation.
   - PR: the agent checks that the PR hasn't moved on, posts each report as one comment and gives a
     short summary in the conversation. Nothing else in the PR changes.

The review doesn't change your code: you fix what it finds and ask for a new review.

## Checks and profiles

A **check** is an installed agent or skill that reviews the change for one concern and answers in
the [output format](contracts/output.md). `known-profiles` defines the profiles, each a list of
checks by name, and `run-profiles` names the profiles that run.

```yaml
checks:
  security:
    type: agent                # or skill
    plugin: my-review-tools    # leave it out for an agent or skill installed outside a plugin
    target: security-review    # the agent's or skill's name in that plugin
    priority: high             # low, medium or high

known-profiles:
  default: [requirements, code-check]
  strict: [requirements, code-check, security]

run-profiles: [default]
```

With this config a review runs `requirements` and `code-check`. To run another profile once, name
it: "review this with profile strict". To set it for good, set `run-profiles: [strict]`.

To compare profiles, name several: `run-profiles: [default, strict]` in the config, or "review this with
profiles default and strict" for one review. Each profile runs on the same code without seeing the
others' results, and you get one report per profile at the end, to compare yourself.

### Bundled checks

| Check | What it reviews |
|---|---|
| `requirements` | the change against the task and its acceptance criteria |
| `code-check` | logic, error handling, concurrency, resource cleanup |

The bundled `default` profile runs both. The bundled checks don't cover security,
performance, tests and other concerns: add your own checks for them. Their prompts are in
[agents/](agents/).

## Configuration

The config is YAML on three levels, each overriding the one before:

1. the bundled defaults, [config/config.yml](config/config.yml);
2. your global config, `~/.config/review-hub/config.yml` (another directory with `REVIEW_HUB_HOME`);
3. the project config, `.review-hub/config.yml` in the reviewed repository.

`enforce: true` in the global config makes it override the project config.

In a config you can:

- add your own checks: installed skills or agents that work read-only and don't launch other agents;
- list checks in profiles and pick the profile that runs, as
  [Checks and profiles](#checks-and-profiles) shows;
- set the static check command, usually a script that runs your linters and tests;
- set how many checks run at once, and how long each may run.

Edit the files by hand or ask the agent. "Set up review-hub for this project" creates a project config
with your lint and test command; the `configure` skill also changes configs and explains what runs.
[scripts/config.py](scripts/config.py) merges and validates the levels; it needs Python 3.9+ and
PyYAML (`pip install pyyaml`). [config/config.md](config/config.md) describes every field, and
[config/example.yml](config/example.yml) is a project config.

## Permissions

In a local review, checks run builds, tests and tools with their own shell, so your usual permission
rules apply to every command. The executor, `python3 <plugin>/scripts/exec.py` where `<plugin>` is
the plugin's directory, runs nothing: it only keeps the queue and the journal. Allowing it in the
host's permissions is safe and saves a prompt per call.

## Review files

Every review keeps its config, input, check answers, reports and command logs in
`~/.local/state/review-hub/reviews/` (`$XDG_STATE_HOME/review-hub/reviews/` if that is set), in a
directory per project, branch and start time. Its `static/index.md` lists the commands that ran,
`static` included, next to their logs. Nothing cleans the reviews up.

## Roadmap

- **Analyzer**: a replaceable job that picks the checks a change needs, from all of them down to a few
  for a tiny change. Until then, a review runs every check of its profiles.
- **Stronger bundled checks**: the agent prompts in `agents/` are short drafts.
- **More bundled checks**: security, migrations, compatibility, performance, tests, project
  conventions, dependencies.
- **Fixer**: a job that fixes failed static checks and findings in a local review, then reviews the
  result again, within limits the config sets.
- **Reproducing findings**: a job that writes a failing test for each high finding of a local
  review, in a separate worktree, to confirm it.
- **Validator** for check answers against the contract.
