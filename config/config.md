# Configuration

The fields of a review-hub config and how the levels combine. [config.yml](config.yml) holds the
bundled defaults; [example.yml](example.yml) is a project config.

## Levels

| Level | File |
|---|---|
| default | `config/config.yml` in the plugin |
| global | `~/.config/review-hub/config.yml`, or `config.yml` in `$REVIEW_HUB_HOME` when it is set |
| project | `.review-hub/config.yml` in the repository under review |

A level overrides the levels below it: the project overrides the global config, and the global config
overrides the defaults. With `enforce: true` in the global config the order becomes default, then
project, then global, so the global config wins wherever both set a value. Every level is optional
except the defaults, and every field is optional within a level.

How a field is overridden:

- `max-concurrent-checks`, `check-timeout`, `fixer-mode`, `fixer-budget`, `max-rounds`, `static` and
  `profile`: the higher level's value replaces the lower one.
- `checks`, `groups` and `profiles`: entries combine by name. An entry with the same name replaces the
  lower level's entry whole; other entries stay. An entry can't be deleted, but a check runs only
  when a group of the active profile lists it.

## Fields

- `enforce` (boolean, global config only; `resolve` rejects it in other levels): `true` makes the
  global config override the project.
- `max-concurrent-checks` (integer from 1): how many checks run at once.
- `check-timeout` (integer from 1): the minutes each check of the pool may run. A check that runs
  longer is an execution failure, reported as `inconclusive`. It is also the lease of a command
  claimed through the executor: a claim that isn't finished by then stops holding the queue.
- `fixer-mode` (`ask` or `auto`): what a local review does with failed static checks and with
  findings. `ask` asks the user before starting the fixer; `auto` starts it at once.
- `fixer-budget` (integer from 1): how many times in a row the fixer may fix failed static checks
  before a round. When the budget runs out and `static` still fails, the review stops.
- `max-rounds` (integer from 1): how many rounds a local review may take. The fixer fixes findings
  between rounds, so at most `max-rounds` − 1 times; `1` means no fixes of findings.
- `static` (string or `null`): the static check command, usually a project script that runs linters
  and tests in turn. It runs from the repository root, and exit code 0 means it passed. `null` means
  no static checks.
- `profile` (string): the name of the profile that runs.
- `checks` (mapping): check definitions by name. A name uses letters, digits, `-` and `_`; `fixer`
  is reserved. `type`, `target` and `priority` are required in every check.
  - `type`: `skill` or `agent`.
  - `plugin` (string): the full name of the plugin that provides the skill or agent. Leave it out for
    one installed locally, outside a plugin. Bundled checks use `review-hub`.
  - `target` (string): the skill or agent name without the plugin prefix. The check runs as
    `plugin:target`, or as `target` for a local one.
  - `priority`: `low`, `medium` or `high`, how much the check matters. It is reserved for the
    analyzer; reviews don't use it.
- `groups` (mapping): lists of check names by group name. Every name must be a check.
- `profiles` (mapping): lists of group names by profile name. Every name must be a group.

## Resolve

[scripts/config.py](../scripts/config.py) merges the levels, validates the result and prints the
effective config as JSON. It needs Python 3.9+ and PyYAML (`pip install pyyaml`).

```bash
python3 <plugin-root>/scripts/config.py resolve [--project-config <file>|-] [--profile <name>]
```

`<plugin-root>` is the directory of the installed plugin, the one that holds `scripts/` and `skills/`.

- `--project-config`: the project config file, or `-` to read it from stdin. A missing file means the
  project has no config. Without the option there is no project level.
- `--profile`: run this profile in place of `profile`.

The output:

- `profile`, `max-concurrent-checks`, `check-timeout`, `fixer-mode`, `fixer-budget`, `max-rounds`,
  `static`: the effective values.
- `checks`: the pool, every check of every group in the active profile, each check once. Each check
  has `name`, `type`, `plugin`, `target` and `priority`. Bundled agents also have `instructions`, the
  absolute path of their prompt file, for hosts without native agent registration.

On an error the script exits with 1 and prints `review-hub: <message>`, naming the file at fault.
