# Start the fixer

The fixer is the [fixer agent](../../../agents/fixer.md): a job that edits the local working tree.
It isn't a check, so it is never in the pool. Start it only for `local`, after
[Fix](../SKILL.md#fix) has cleared it by `fixer-mode`.

1. Record the state of the working tree, to compare after the fix: `git status --porcelain`,
   `git diff HEAD`, and the hashes of untracked files that aren't ignored
   (`git ls-files -o --exclude-standard -z | xargs -0 sha256sum`).
2. Launch a fresh agent: the `review-hub:fixer` agent, or, if the host has no native agent
   registration, a generic worker that follows `agents/fixer.md`. Give it:
   - what to fix: the selected findings in full, as the report shows them, or the `static` command
     with its output, under the ID `static`;
   - the `static` command, if there is one, to check the fix with;
   - its limit: edit files in the working tree only, creating or deleting them if the fix needs it;
     no staging, commits or branch changes;
   - the shared input of the round, or for a `static` failure the repository path and `base_sha`;
   - the user's constraints;
   - the [fixer output contract](../../../contracts/fixer.md) with its example, as the form of its
     answer.
3. When it finishes, record the same state again and compare it with step 1. The comparison
   decides whether the code changed; if the fixer's `changed_files` disagrees with it, report the
   difference.
4. Report what it fixed and what it didn't, with the reasons from `not_fixed`. Strip a single
   ```` ```json ```` fence around the answer, as for a check. An answer that breaks the contract
   doesn't stop the review: report it, and go on by the comparison.
5. Go back to the step of [Local review](../SKILL.md#local-review) that started the fixer.
