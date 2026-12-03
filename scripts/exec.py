"""Keep the journal of commands run in a local review round, so each command runs once, one at a time.

The script runs nothing. The caller claims a command, runs it with its own shell, so the host's
permission rules see the real command, and reports the exit code with `finish`. While a command
runs, other claims wait: commands run one at a time. A claim of a command already in the journal,
compared with whitespace collapsed, waits for it and gets its result instead of a new run.

A journal is a directory: `.state.json` holds the runs, `index.md` lists them for people, and
`<id>.log` holds each run's output. The coordinator creates it with `init` and, after the fixer
changes the code, marks every result outdated with `outdate`.

A claim can name its owner. The coordinator releases an owner's running runs when its worker ends,
so a dead worker doesn't hold the queue. A run that is neither finished nor released holds the queue
until its lease, set by `init`, expires. Then it stops counting: the next claim of any command may
start, even if the old run is still going, and the next claim of the same command starts it again.
"""

import argparse
import fcntl
import json
import shlex
import sys
import time
from contextlib import contextmanager
from pathlib import Path

STATE_FILE = ".state.json"
LOCK_FILE = ".lock"
INDEX_FILE = "index.md"
TAIL_LINES = 200
POLL_SECONDS = 1

RUNNING = "running"  # claimed and not finished; holds the queue until its lease expires
DONE = "done"  # finished with an exit code; claims of the same command get this result
RELEASED = "released"  # given up without a result
EXPIRED = "expired"  # its lease ran out before it finished
OUTDATED = "outdated"  # its result belongs to code the fixer has changed since
ACTIVE = (RUNNING, DONE)  # the statuses that `list` shows and that claims match
SHELL_OPERATORS = set(";&|#\n")
SCRIPT = Path(__file__).resolve()


class ExecError(Exception):
    pass


@contextmanager
def journal(path, write=False):
    """Lock the journal and yield its state; with write=True, save the state and the index after."""
    if not (path / STATE_FILE).is_file():
        raise ExecError(f"{path} is not a journal; create it with init")
    with open(path / LOCK_FILE, "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            state = json.loads((path / STATE_FILE).read_text())
            yield state
            if write:
                save(path, state)
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def save(path, state):
    tmp = path / (STATE_FILE + ".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(path / STATE_FILE)
    (path / INDEX_FILE).write_text(render_index(state))


def render_index(state):
    lines = ["# Runs", "", "| ID | Status | Exit code | Seconds | Command |", "|---|---|---|---|---|"]
    for run in state["runs"]:
        command = run["command"].replace("|", "\\|").replace("\n", " ↵ ")
        exit_code = "" if run.get("exit_code") is None else run["exit_code"]
        seconds = "" if run.get("seconds") is None else run["seconds"]
        lines.append(f"| {run['id']} | {run['status']} | {exit_code} | {seconds} | `{command}` |")
    return "\n".join(lines) + "\n"


def match_key(command):
    return " ".join(command.split())


def log_path(path, run_id):
    return path / f"{run_id}.log"


def expire_leases(state, now):
    for run in state["runs"]:
        if run["status"] == RUNNING and run["lease_until"] < now:
            run["status"] = EXPIRED


def find_run(state, run_id):
    if not 1 <= run_id <= len(state["runs"]):
        raise ExecError(f"no run {run_id}")
    return state["runs"][run_id - 1]


def describe(run):
    if run["status"] == DONE:
        result = f"exit code {run['exit_code']}, {run['seconds']}s"
    else:
        result = run["status"]
    return f"run {run['id']}: {result}: {run['command']}"


def init(path, lease):
    if lease < 1:
        raise ExecError("the lease must be a whole number of minutes from 1")
    path.mkdir(parents=True, exist_ok=True)
    if (path / STATE_FILE).exists():
        raise ExecError(f"{path} already holds a journal")
    save(path, {"lease": lease, "runs": []})
    print(path)


def claim(path, command, owner):
    if not command.strip():
        raise ExecError("the command is empty")
    key = match_key(command)
    waiting_for = None
    while True:
        with journal(path, write=True) as state:
            now = time.time()
            expire_leases(state, now)
            active = [run for run in state["runs"] if run["status"] in ACTIVE]
            same = next((run for run in active if run["key"] == key), None)
            busy = any(run["status"] == RUNNING for run in active)
            if same and same["status"] == DONE:
                print_result(path, same)
                return
            if same is None and not busy:
                run = {
                    "id": len(state["runs"]) + 1,
                    "command": command,
                    "key": key,
                    "status": RUNNING,
                    "started": now,
                    "lease_until": now + state["lease"] * 60,
                    "owner": owner,
                }
                state["runs"].append(run)
                print_claimed(path, run)
                return
            holder = same or next(run for run in active if run["status"] == RUNNING)
        if holder["id"] != waiting_for:
            waiting_for = holder["id"]
            print(f"waiting for run {holder['id']}: {holder['command']}", file=sys.stderr, flush=True)
        time.sleep(POLL_SECONDS)


def print_claimed(path, run):
    log = shlex.quote(str(log_path(path, run["id"])))
    me = f"python3 {shlex.quote(str(SCRIPT))} --journal {shlex.quote(str(path))}"
    command = run["command"]
    print(f"run {run['id']}: claimed by you: {command}")
    print("Run it now from the repository root, with its output in the log:")
    if SHELL_OPERATORS & set(command):
        print(f"{{ {command}\n}} > {log} 2>&1")
    else:
        print(f"{command} > {log} 2>&1")
    print(f"Then report its exit code: {me} finish {run['id']} <exit code>")
    print(f"If it is interrupted or you can't run it: {me} release {run['id']}")


def print_result(path, run):
    print(describe(run))
    log = log_path(path, run["id"])
    print(f"log: {log}")
    lines = log.read_text(errors="replace").splitlines() if log.is_file() else []
    if len(lines) > TAIL_LINES:
        print(f"... last {TAIL_LINES} of {len(lines)} lines; the log has all of them")
    print("\n".join(lines[-TAIL_LINES:]))


def finish(path, run_id, exit_code):
    with journal(path, write=True) as state:
        run = find_run(state, run_id)
        if run["status"] not in (RUNNING, EXPIRED):
            raise ExecError(f"run {run_id} is {run['status']}, not running")
        others = [r for r in state["runs"] if r["key"] == run["key"] and r is not run and r["status"] in ACTIVE]
        if others:
            run["status"] = RELEASED
            taken_by = others[0]["id"]
        else:
            run.update(status=DONE, exit_code=exit_code, seconds=round(time.time() - run["started"], 1))
            taken_by = None
    if taken_by:
        raise ExecError(f"run {run_id} expired and run {taken_by} took it over; that run's result counts")
    print(describe(run))


def release(path, run_id, owner):
    with journal(path, write=True) as state:
        if run_id is not None:
            runs = [find_run(state, run_id)]
            if runs[0]["status"] not in (RUNNING, EXPIRED):
                raise ExecError(f"run {run_id} is {runs[0]['status']}, not running")
        elif owner:
            runs = [r for r in state["runs"] if r.get("owner") == owner and r["status"] in (RUNNING, EXPIRED)]
        else:
            raise ExecError("release needs a run ID or --owner")
        for run in runs:
            run["status"] = RELEASED
            print(describe(run))


def outdate(path):
    with journal(path, write=True) as state:
        marked = [run for run in state["runs"] if run["status"] in ACTIVE]
        for run in marked:
            run["status"] = OUTDATED
    print(f"marked {len(marked)} runs outdated")


def list_runs(path):
    with journal(path, write=True) as state:
        expire_leases(state, time.time())
        runs = [run for run in state["runs"] if run["status"] in ACTIVE]
    if not runs:
        print("no runs")
    for run in runs:
        print(describe(run))


def show(path, run_id):
    with journal(path) as state:
        run = find_run(state, run_id)
    print(describe(run))
    log = log_path(path, run_id)
    if log.is_file():
        sys.stdout.write(log.read_text(errors="replace"))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--journal", required=True, help="the journal directory")
    parser.add_argument("--owner", help="who claims or releases: a check's name, or static")
    actions = parser.add_subparsers(dest="action", required=True)

    init_parser = actions.add_parser("init", help="create the journal")
    init_parser.add_argument("--lease", type=int, required=True, help="minutes a claimed run may take")
    claim_parser = actions.add_parser("claim", help="claim a command, or wait for its result")
    claim_parser.add_argument("command", help="the shell command, as one argument")
    finish_parser = actions.add_parser("finish", help="record the exit code of a claimed run")
    finish_parser.add_argument("id", type=int)
    finish_parser.add_argument("exit_code", type=int)
    release_parser = actions.add_parser("release", help="give up a run, or every running run of --owner")
    release_parser.add_argument("id", type=int, nargs="?")
    actions.add_parser("outdate", help="mark every result outdated after the code changed")
    actions.add_parser("list", help="list the running and finished runs")
    show_parser = actions.add_parser("show", help="print the full output of a run")
    show_parser.add_argument("id", type=int)

    args = parser.parse_args()
    path = Path(args.journal).expanduser().resolve()
    try:
        if args.action == "init":
            init(path, args.lease)
        elif args.action == "claim":
            claim(path, args.command, args.owner)
        elif args.action == "finish":
            finish(path, args.id, args.exit_code)
        elif args.action == "release":
            release(path, args.id, args.owner)
        elif args.action == "outdate":
            outdate(path)
        elif args.action == "list":
            list_runs(path)
        else:
            show(path, args.id)
    except ExecError as error:
        sys.exit(f"review-hub exec: {error}")


if __name__ == "__main__":
    main()
