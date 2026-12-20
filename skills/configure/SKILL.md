---
name: configure
description: "Set up and change the review-hub configuration: create a project config, add or change checks and profiles, pick the profiles that run or compare, set the static command or concurrency, or explain what runs and why. Use when the user asks to configure review-hub, set it up for a project, change its settings, or asks why a check runs or doesn't."
---

# configure

Help the user with the review-hub configuration, in the main conversation: create a project config,
change a config, or explain the effective one. [config.md](../../config/config.md) describes the
levels, every field and the `resolve` command.

`resolve` prints only the effective values and the pools. For the bundled checks and profiles,
read `<plugin-root>/config/config.yml`; for the other levels, read their files.

## Invariants

- Edit only the global config or the project config. The bundled `config/config.yml` stays as it is.
- After every edit, [run resolve](#run-resolve). If it fails, fix your edit or undo it; never leave a
  config that doesn't resolve.
- Don't install or connect plugins, skills or agents.
- Don't start a review.

## Run resolve

Run [resolve](../../config/config.md#resolve) as a review would, so that you see what a review sees.
`<plugin-root>` is two levels above this skill's directory.

Inside a repository, pass `--project-config <repository root>/.review-hub/config.yml`. Outside one,
leave the option out.

## Set up a project

For "set up review-hub for this project" and similar requests.

1. If `<repository root>/.review-hub/config.yml` already exists, follow
   [Change the configuration](#change-the-configuration) instead.
2. Find the command the project already uses to check itself: a `check`, `lint` or `test` target in
   a `Makefile`, scripts in `package.json`, `tox` or `nox` sessions, `pre-commit` hooks, the CI
   config. Propose it for `static`, or a short script that runs these tools in turn. It runs from the
   repository root and passes with exit code 0. Prefer check-only modes, without formatters in write
   mode or hooks that fix files: a command that changes files stops every review with a question.
   Create a script only if the user agrees.
3. Ask about anything else the user wants to differ from the defaults, such as extra checks or
   `check-timeout`. Apply [Rules for edits](#rules-for-edits) to them.
4. Show the config you are going to write and wait for the user's confirmation. Write only the fields
   that differ from the defaults, with a comment where a value isn't obvious.
5. Create the file and [run resolve](#run-resolve). Show the effective config, and remind the user
   that the file applies to the team once committed.

## Change the configuration

1. Pick the level. "For this project" or "in this repository" means the project config; "everywhere"
   or "by default" means the global config. If the request doesn't say, ask.
2. Edit the YAML file of that level as text, by [Rules for edits](#rules-for-edits);
   [Levels](../../config/config.md#levels) gives its path.
3. [Run resolve](#run-resolve) and report the changed values from its output.
4. If you edited the project config and the global config has `enforce: true`, check that the values
   took effect. Where the global config wins, tell the user which global value applies, and offer to
   change the global config instead.

## Rules for edits

- Keep the user's comments and layout, and create the file if it doesn't exist.
- Write only the fields that change: a level inherits everything else.
- An entry replaces the lower level's entry whole. To change one field of a check or profile
  from a lower level, copy the whole entry into your level and change it there.
- A new check runs only when a profile that runs lists it. If the user didn't say which profiles
  get it, ask. To add it to a profile from a lower level, copy that profile's whole list.
- Before adding a check, make sure the skill or agent is available in the current host. If it isn't,
  report that without installing it. A check must work read-only and must not launch other agents.
- To run several profiles and compare their reports, set `run-profiles` to a list. A higher level's
  `run-profiles` replaces the lower one's whole, and the list order is the order of the reports.
- `enforce` belongs only in the global config.

## Explain the configuration

For "what runs in a review", "why doesn't this check run" and similar questions.

1. [Run resolve](#run-resolve). For a PR, the project config on its branch applies: pass its
   content with `--project-config -` on stdin.
2. Show the values the user asked about, or the effective config and the checks of each profile
   that runs.
3. To say where a value comes from, read the level files and apply
   [Levels](../../config/config.md#levels), `enforce` included.
4. For a check that doesn't run, find why: the check isn't defined, or no profile that runs lists
   it.
