---
description: "A headed agent asked to make (or take over) a PR and merge it owns that PR until it is merged: mark it ready, queue it, watch its checks across turns, fix every real failure and conflict, and confirm the merged SHA before reporting done."
---

# A PR you open, or take over, is yours until it merges

**Read this if a person in your session asked you to make a pull request and merge it, or to take over an existing PR and see it merged.**

Opening or pushing the PR is the middle of the job, not the end. Until the PR is merged (or the owner closes it), it is yours to edit and fix. Do not leave it sitting as a draft, red, conflicted, or with cancelled checks, and do not end the job on "checks pending".

## What owning it means

1. **Make it ready.** A draft runs only the cheap audits (`docs/ci.md`), so a draft's red or skipped checks prove nothing. Mark it ready once the work is complete.
2. **Queue it.** Add the `shepherd:merge` label when the owner's ask covers merging ("make a PR and merge it" does). A new push drops the label (the shepherd binds it to the head it was approved on), so **re-add it after every push**. Never write shepherd marker comments by hand (`shepherd-markers.md`).
3. **Watch it across turns.** Poll `gh pr checks <n>` and `gh pr view <n> --json state,mergeable,mergeStateStatus`, and keep watching with `ScheduleWakeup`, a background `gh event listen`, or a Monitor loop. One look that reports "pending" is not watching.
4. **Fix what goes wrong yourself.** Real CI failures, conflicts against freshly fetched `origin/main`, review comments, shepherd digests. Re-run a flake once and say in the PR that you did.
5. **Report done only after it merges.** Confirm the merged SHA (and any follow-on run it was meant to turn green) before reporting the job complete.

## When you may stop short

Only when the owner says to, or when the PR is waiting on an open owner decision. Then say exactly what it waits on and who must act.

## Scope

This rule binds **headed** agents (a person is working with you in the session; see `pr-file-cap.md` for headed vs headless). Headless churn workers follow their launch prompt and the churn driver, which already reviews and merges their PRs. Merging always needs the owner's say-so; a request to "make a PR and merge it" or to "see it merged" is that say-so.
