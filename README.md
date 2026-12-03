# review-hub

A code review framework: run any set of checks on a change and get one merged report. Each check is
an agent or a skill that reviews the change for one concern. Plug in the review skills you trust and
tune the set to your team. The bundled checks are meant to be worth running as they ship.

The checks run in parallel on the same input, and a coordinator merges their answers into one report.

The plugin is a draft: it isn't installed anywhere or listed in a marketplace. The manifests are
[.claude-plugin/plugin.json](.claude-plugin/plugin.json) for Claude Code and
[plugin.json](plugin.json) for other compatible hosts.

## What it reviews

- **Local changes**: the diff from a chosen commit to the current working tree, uncommitted and
  untracked files included. Your static checks (linters, tests) run first, and the review starts only
  when they pass. A check that needs to build the project or run a tool, such as the tests with a
  race detector, claims it through the executor, a shared queue. Commands run one at a time, each
  only once until the code changes, and every check sees the result. The report goes to the
  conversation. A separate fixer agent fixes failed static checks and findings, after asking you or
  at once, as you configure; after a fix, everything runs again, within the limits you set.
- **GitHub pull requests and GitLab merge requests**: the agent reads the code at pinned commits,
  without a clone, and runs nothing. It uses a GitHub or GitLab integration it is allowed to use,
  such as an MCP server or the `gh` and `glab` CLIs, and never raw HTTP requests. The review starts
  only when the CI is green. The report is posted as one comment, and the conversation gets a short
  summary. Nothing else in the PR changes.

To start a review, ask the agent to review your local changes or give it a PR or MR URL: this runs
the `start-review` skill. A review needs a link to the task, either a ticket or a requirements file.
A PR review needs GitHub or GitLab access connected in the host.

## Bundled checks

| Check | Group | What it reviews |
|---|---|---|
| `requirements` | core | the change against the task and its acceptance criteria |
| `code-check` | core | logic, error handling, concurrency, resource cleanup |
| `security` | risk | authorization, trust boundaries, injection, data exposure |
| `migrations-check` | risk | data integrity and migrations |
| `cross-service-impact` | risk | contracts and compatibility between services |
| `performance-check` | quality | compute cost, memory, database access |
| `readability` | quality | clarity, naming, structure, needless complexity |
| `deployment-notes` | release | notes for rollout, monitoring and rollback |

The `default` profile runs every group; `quick` runs only `core`.

To compare profiles, ask for a review with two or more of them, such as "review this with profiles
default and quick". Each profile runs on the same code without seeing the others' results, and you
get one report per profile at the end.

None of these checks reviews test quality or coverage. The agent prompts are in [agents/](agents/).

## Configuration

The config is YAML on three levels, each overriding the one before:

1. the bundled defaults, [config/config.yml](config/config.yml);
2. your global config, `~/.config/review-hub/config.yml` (another directory with `REVIEW_HUB_HOME`);
3. the project config, `.review-hub/config.yml` in the reviewed repository.

`enforce: true` in the global config makes it override the project config.

In a config you can:

- add your own checks: installed skills or agents that work read-only and don't launch other agents;
- arrange checks into groups and groups into profiles, and pick the profile that runs;
- set the static check command, usually a script that runs your linters and tests;
- set `fixer-mode`: `ask` to confirm every fix, `auto` to fix at once;
- limit the fixer: `fixer-budget` fixes in a row for failed static checks, and `max-rounds` rounds
  of review and fixes;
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

Every review keeps its config, input, check answers, reports, fixer answers and command logs in
`~/.local/state/review-hub/reviews/` (`$XDG_STATE_HOME/review-hub/reviews/` if that is set), in a
directory per project, branch and start time. In each round, `static/index.md` lists the commands
that ran, `static` included, next to their logs. Nothing cleans the reviews up.

## Layout

- [start-review](skills/start-review/SKILL.md): the coordinator skill, the entry point of a review.
  - [start-check](skills/start-review/references/start-check.md): how to start one check and accept its
    answer.
  - [check-prompt](skills/start-review/references/check-prompt.md): the prompt every check gets, a
    wrapper around the check's own prompt.
  - [remote](skills/start-review/references/remote.md): how to read a PR without a checkout and post
    the comment.
  - [report](skills/start-review/references/report.md): the report template.
  - [start-fixer](skills/start-review/references/start-fixer.md): how to start the fixer.
- [configure](skills/configure/SKILL.md): the skill that sets up a project config, changes configs and
  explains what runs.
- [scripts/config.py](scripts/config.py): merges and validates the config levels.
- [scripts/exec.py](scripts/exec.py): the executor, the queue and journal of the commands that run
  in a local round.
- [contracts/input.md](contracts/input.md) and [contracts/output.md](contracts/output.md): a
  check's input and the format of its answer; [contracts/fixer.md](contracts/fixer.md): the fixer's
  answer. Each has an example next to it.

## Roadmap

- **Analyzer**: a replaceable job that picks the checks a change needs, from all of them down to a few
  for a tiny change. Until then, every check of the active profile runs.
- **Stronger bundled checks**: the agent prompts in `agents/` are short drafts.
- **Fixing a PR**, with a push to its branch.
- **Reproducing findings**: a job that writes a failing test for each high finding of a local round,
  in a separate worktree, to confirm it before the fix.
- **Validator** for check answers against the contract.
