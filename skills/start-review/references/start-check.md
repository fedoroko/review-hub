# Start a check

The coordinator follows this for each check in the pool once a concurrency slot is free. A check
that [Resolve the configuration](../SKILL.md#resolve-the-configuration) already found unavailable
isn't started: it has its execution failure.

## Choose how to launch

Every check gets its own worker: a fresh agent with a clean context. The
check runs as `plugin:target`, or as `target` when `plugin` is empty; `name` is only its label.

- `type: skill`: find the installed skill by `plugin` and `target`. Launch a worker that uses it
  through the host's skill mechanism or by reading its `SKILL.md`. Don't run the skill in the
  coordinator.
- `type: agent`: find the registered agent by `plugin` and `target` and launch it directly, not
  through an intermediate agent that delegates again. If the host has no native agent registration,
  a bundled agent (`plugin: review-hub`) can run as a generic worker that follows its `instructions`
  file. Agents from other plugins have no such fallback.

Check that the skill or agent is available in the current host, not only present on disk. Each of
these is an execution failure, not a reason to look for a substitute:

- the skill or agent is missing or disabled;
- its instructions file is missing or empty;
- the host can't launch a worker with a clean context.

To make a check run, don't register agents, change permissions or start separate agent CLI
sessions.

## Write the prompt

Build the worker's prompt by [check-prompt.md](check-prompt.md). It wraps the check's own prompt, as
chosen above, with the state of the static checks, the shared input, the reading rules for the source
and the output format.

## Launch the worker

Launch the worker with that prompt and track it by the check's `name`.

## Receive the response

Accept one JSON object that matches the output contract: its field types, allowed values, and the
rules that tie `status` to `findings` and `limitations`. If the object is wrapped in a single
```` ```json ```` fence, strip the fence. Don't turn a free-form report into findings or fill in
missing fields for the worker.

If the response breaks the contract (malformed JSON, text around the JSON, a missing field, a status
that contradicts the findings), send the same worker one reminder: what is wrong, and a request to
answer again by the Output section of its prompt. A new response must come within the same
`check-timeout`. Ask only once; if the host can't send a message to a running worker, skip the
reminder.

These are execution failures of the check:

- a failed launch;
- no response within `check-timeout` minutes; stop the worker if the host can;
- a response that still breaks the contract after the reminder, or when no reminder could be sent.

Record an execution failure under the check's `name` with the reason and the raw response, if any.
Never write a response on the worker's behalf.

Keep a valid response as returned, whatever its `status`.

A check is finished when it responds, fails or times out. Free its slot then for the next check in
the queue, even if the host couldn't stop a timed-out worker, and ignore any response that comes after
the timeout.
