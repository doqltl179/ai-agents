---
owns: "Local Git policy: branch roles, preflight, per-unit worktrees and task branches, the work folders units make, commit convention, staging, setting changes aside, integrating base changes, a unit's range, cleanup, and stop conditions"
volatility: evolving
reviewed: 2026-10-09
---

# Git Workflow

Branch names and switches come from the profile: `policy.integration_branch`, `policy.release_branch`, `policy.protected_branches`, `policy.worktrees`, `policy.worktree_root`, `policy.work_root`, `policy.branch_pattern`, `policy.commit_convention`, `policy.commit_language`.

## When

- before the first edit of a unit, before setting a change aside, before making a folder outside the checkout or a disposable copy of the project, and before any commit, merge, push, worktree, or branch deletion.

## Route Away When

- issues, pull request targets, and labels: [issues-and-prs.md](issues-and-prs.md),
- versions, tags, promotion to the release branch, urgent fixes, and merging the release branch back: [release.md](release.md),
- parallel units, stacked units, and fan-in: [concurrency.md](../operating-model/concurrency.md).

## Branch Policy

| Branch | Role |
|---|---|
| `policy.integration_branch` | Development. Every unit starts from it and its pull request targets it, except an urgent fix («Urgent Fixes» in [release.md](release.md)); a stacked unit starts from another unit's task branch («Stacked Units» in [concurrency.md](../operating-model/concurrency.md)) |
| `policy.release_branch` | Release. When it differs from the integration branch, changes arrive only through a promotion from it or an urgent fix («Promotion» and «Urgent Fixes» in release.md) |
| Task branch | One per unit, named by `policy.branch_pattern`, in the unit's own worktree when «Worktrees» gives it one |

- Never commit directly to a branch in `policy.protected_branches`; changes arrive through merged pull requests or, with `hosting.platform = "none"`, through the approved merge commit of «Scaling The Order» in [request-lifecycle.md](../operating-model/request-lifecycle.md) or of «Promotion» or «Urgent Fixes» in [release.md](release.md). The one exception is a repository with no commit yet: `kit-install` makes a single empty bootstrap commit directly on its first branch, and the installation unit's pull request, or its merge commit with `hosting.platform = "none"`, names that commit.
- With `policy.commit_convention = "conventional"`, the branch `<type>` is one of `feat`, `fix`, `docs`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, and the scope matches the commit scope. Otherwise `<type>` is a short lowercase word for the kind of change, such as `fix` or `feat`.
- One task branch carries one bounded unit and, when `policy.issue_first` is on, one issue.

## Preflight

Run in the main checkout before creating a unit's worktree, and in the worktree before committing:

```bash
git status --short --branch
git fetch origin
```

Stop if the checkout is not the one expected for this step, holds changes you cannot attribute, or its branch diverged from its remote.

## Worktrees

Every unit runs in its own worktree when `policy.worktrees` is on, and also when it runs at the same time as another unit or works on a pull request from someone else's fork, as «Code From Someone Else's Fork» in [integrity.md](../principles/integrity.md) requires, whatever the policy says (for the fork, `github-pr-review-respond` creates it from that pull request, and a review makes a detached one per «Review Protocol» in [review.md](review.md)):

```bash
git fetch origin
git worktree add --no-track -b <branch> <worktree_root>/<branch-with-slashes-as-dashes> origin/<integration_branch>
```

- The main checkout stays on the integration branch, clean. Use it only to coordinate: read, create issues and worktrees, merge a unit, a promotion, or an urgent fix when `hosting.platform = "none"` («Scaling The Order» in [request-lifecycle.md](../operating-model/request-lifecycle.md), «Promotion» and «Urgent Fixes» in [release.md](release.md)), keep a multi-unit plan and idea records in its ignored `.ai/tasks/`. Never edit project files there. Why: `git-worktree-cleanup` switches the main checkout to the integration branch after each merge, which would move a unit working there.
- Run every command of the unit inside its worktree. Dependencies and build outputs are per worktree; install them there with `commands.install`.
- Never share a worktree between units or reuse one for a different branch.
- `--no-track` keeps the task branch from tracking the integration branch; the first `git push -u origin <branch>` sets its own upstream.
- A fresh worktree holds only tracked files. It lacks dependency folders, build outputs, engine import caches, local configuration, and untracked links or junctions. `commands.worktree_setup` recreates what the project needs and runs right after the worktree is created. `commands.worktree_teardown` undoes what would block removal; the `git-worktree-cleanup` skill runs it inside the worktree before `git worktree remove`, and on Windows also clears the junctions left there («Work Folders»), because Git can follow a junction and delete the files it points to.
- Before relying on worktrees, weigh the setup cost per worktree: disk (`agentkit.py capacity` shows free disk) and first-setup time, such as a full engine re-import. When it outweighs the isolation, set `policy.worktrees = false`: a unit that runs alone then works in the main checkout.

When `policy.worktrees` is off and no other unit is open or will start before this one is cleaned up, cut the task branch in the current checkout: `git switch -c <branch> --no-track origin/<integration_branch>`. While a unit works in the main checkout, start no other unit until `git-worktree-cleanup` has run for it after its pull request merged; if another unit must start sooner, stop and ask the user.

## Work Folders

A work folder holds what a unit makes for its own run and throws away afterward: an engine mirror or cache, a disposable copy of the project, a tool's output or logs. The project's usual ignored build outputs and caches, and single temporary files such as a commit message, are not work folders.

- Keep it inside the unit's worktree, in a folder the project's `.gitignore` already ignores, when the work can run there: removing the worktree removes it.
- Otherwise put it at `<policy.work_root>/<project.name>/<unit>`: when it must lie outside the checkout, for example because of a path-length limit or because a tool must not see the repository, or when the unit has no worktree. `<unit>` is the unit's task branch with slashes as dashes. A project whose stack limits path length may give `<unit>` a shorter form in its overlay, derived from the task branch alone so cleanup can rebuild it. Work with no task branch, such as judging an idea, uses a short kebab-case name of the task and deletes its folder before its report.
- `policy.work_root` is an absolute path, starts with `~` for the home folder, or is `env:NAME` for a root that differs per machine: the value of the environment variable `NAME` on this machine, read with the shell's own syntax (`$NAME` in a POSIX shell, `$env:NAME` in PowerShell). The root in use, from the key or from that variable, must be absolute or start with `~`; when it is relative, stop and ask the user. An `env:NAME` whose variable is unset or empty gives an empty root.
- When the root or `project.name` is empty, ask the user for the missing value before making a work folder there. Do not set the answer in the profile within the unit: a profile change is read by every later unit, so it runs first and alone («Ordering Rules» in [concurrency.md](../operating-model/concurrency.md)). Propose it as a follow-up per «Leftovers Become Issues» in [issues-and-prs.md](issues-and-prs.md), or, for work with no issue such as judging an idea, in the report. For a root that is empty because the variable of an `env:NAME` key is unset or empty, keep the key and propose in the report, not as an issue, that the user set that variable on this machine: the profile is shared by every machine, so a root that differs per machine cannot live in it. When the user says the variable is set but it reads empty, tell them that an agent host started before the variable was set may need a restart to see it.
- Never make a work folder directly in a shared location, such as a drive root, the home folder, or the system temp folder. Why: the path shows which unit owns the folder. Without that, neither cleanup nor the user can tell what may be deleted, and the folders pile up.
- Each unit uses its own `<unit>` folder; units never share one. Every form of `<unit>`, a short form and the task name of work with no task branch included, must not end in `.` or a space, and must differ, ignoring letter case, from the `<unit>` of every other local or remote task branch. Check both before making the folder, listing the branches with `git for-each-ref --format='%(refname:lstrip=2)' refs/heads` and `git for-each-ref --format='%(refname:lstrip=3)' refs/remotes/origin`, skipping `HEAD` and this unit's own branch; when either fails, or when the path already exists and this unit did not make it, stop and ask the user. Why: on Windows, PowerShell and cmd drop a trailing `.` or space when they make a folder while Git Bash keeps it, so one path names different folders in different shells; Windows and macOS file systems usually ignore letter case; and units with the same `<unit>` would share a folder.
- The unit's pull request body names every work folder it made outside its checkout, by absolute path («Pull Request Body» in issues-and-prs.md). A folder made after the pull request opened is added to the body. With `hosting.platform = "none"` the unit has no pull request («Scaling The Order» in [request-lifecycle.md](../operating-model/request-lifecycle.md)), so the body of its merge commit, the unit's record there, names them instead, one line `Work-Folder: <absolute path>` per folder; a later merge of the same task branch repeats every line. Cleanup deletes only the folders the pull request body or that merge commit body names. That way it finds them even when `policy.work_root` was empty or has changed since, and never deletes a folder at the same path that another unit made.
- Delete a work folder by its exact path, never `<work_root>` or `<work_root>/<project.name>`, after making sure nothing is using it, including programs opened on it such as an engine editor. In the check and the delete below, write `<folder>` so that it ends with the folder's own name, with nothing after it: no trailing `/` or `\`, and no trailing `.` segment. With anything after the name, `test -L` reads the folder a link points to and reports no link; with a trailing `/` or `\`, `rm -rf` then deletes the contents of that folder. When the path holds `$`, a backtick, or a quote, stop and ask the user: the shell can read it as another folder. When the folder itself is a link or junction (`test -L "<folder>"` succeeds; on Windows, in PowerShell, `(Get-Item -LiteralPath "<folder>" -Force).Attributes` includes `ReparsePoint`), stop and ask the user. Otherwise, on Windows, clear the links in it per the next rule. Then delete it: `rm -rf -- "<folder>"` in a POSIX shell, `Remove-Item -LiteralPath "<folder>" -Recurse -Force` in PowerShell.
- On Windows, clear the links and junctions in a folder before anything deletes it, always in PowerShell; from another shell, run each command as `powershell.exe -NoProfile -Command '<command>'` and write the folder as `C:/…`. Stop and ask here too when the path holds `$`, a backtick, or a quote. When a command cannot find part of a path, or lists a line with nothing before its first colon, as with a path of about 260 characters or more while long paths are off in Windows, run it again with the folder written as `\\?\C:\…`, backslashes only. List them: `Get-ChildItem -LiteralPath "<folder>" -Recurse -Force -Attributes ReparsePoint | ForEach-Object { "$($_.LinkType): $($_.FullName)" }`. Delete the links, never what they point to: `(Get-ChildItem -LiteralPath "<folder>" -Recurse -Force -Attributes ReparsePoint) | Where-Object LinkType | ForEach-Object { $_.Delete() }`. List again; when that prints anything, an error included, stop and ask the user. Why PowerShell: Git Bash takes a junction whose target is a volume path (`\\?\Volume{…}\…`) for an ordinary folder, so `test -L` and `find -type l` miss it, and `rm -rf` deletes the files it points to (as of 2026-12, tested with Git for Windows 2.41.0).

## Task Branch

Always cut from the freshly fetched remote integration branch, never from whatever is checked out: a branch cut from an already-merged branch starts beside other work and conflicts late. The two exceptions are an urgent fix, cut from the release branch («Urgent Fixes» in [release.md](release.md)), and a stacked unit, cut from the unmerged unit it builds on («Stacked Units» in [concurrency.md](../operating-model/concurrency.md)).

## Commit Convention

- With `policy.commit_convention = "conventional"`: `<type>(<scope>): <subject>`, type and scope in English and lowercase, subject and body in `policy.commit_language` (or `project.language` when empty).
- One concern per commit. The body explains why, not what. When the unit has an issue (step 4 of «Required Order» in [request-lifecycle.md](../operating-model/request-lifecycle.md)), reference it (`Refs #<n>`).
- Never rewrite commits that are already pushed or reviewed.

## Staging

- Stage explicit paths for one concern. Never `git add .` or `git add -A` on a tree you have not inspected.
- Inspect `git diff --cached --stat` before every commit.
- Treat untracked files you did not create as the user's: do not stage, move, or delete them without asking.
- Never stage secrets, build outputs, or files the project ignores.

## Setting Changes Aside

Never set work aside with `git stash`. Why: every worktree of a repository shares one stash list, and `git stash pop` takes its newest entry, which may be another unit's change.

To run something with a change absent, keep the change in the index, which each worktree has for itself:

```bash
git add -- <changed paths>
git restore --source=HEAD -- <changed paths>
# run what needs the change absent
git restore -- <changed paths>
```

- The changed paths include the files the change added; the second command removes them until the last one brings them back.
- Go on only when `git add` succeeded: the second command overwrites every edit the index does not hold. `git add` fails and adds nothing when a path is a deletion that is already staged or committed; leave that path out of it.
- When the change, or part of it, is already committed, give the commit before its first commit as `--source`. Skip `git add` only when no part is uncommitted.
- Edit none of these paths until the change is back: the last command overwrites them.
- A path the change deleted or renamed away returns as an untracked file. Delete it again, and leave it out of the last command, which otherwise fails and restores nothing.
- Afterwards, `git status --short -- <changed paths>` shows no `??` line and nothing in its second column.

To leave a change for later, commit it on the task branch.

## Integrating Base Changes

- To bring a pushed branch up to date, merge the base into it (`git merge origin/<base>`; for a stacked unit, «Stacked Units» in [concurrency.md](../operating-model/concurrency.md) says what to merge). Do not rebase a pushed branch: it detaches review comments and breaks collaborators.
- Rebasing is acceptable only on local, unpushed commits that no review covers and no unit is stacked on.
- Resolve conflicts by reading both sides' intent (commit messages, linked issues, docs); never drop a side silently. The `git-conflict-resolve` skill walks this.
- Re-run verification after every merge; two passing sides do not guarantee a passing merge.

## Unit Range

After `git fetch origin`, `git log --oneline origin/<base>..<branch>` lists a unit's commits and `git diff origin/<base>...<branch>` shows its whole change. `<base>` is the branch the unit's pull request targets («Pull Request Targets» in [issues-and-prs.md](issues-and-prs.md)).

- Never compare with the local `<base>`. Why: it moves only when the main checkout is updated, so the commits of other units that merged since then look like this unit's.
- When the repository has no `origin`, skip the fetch and compare with the local `<base>`: units merge there.
- The range of a stacked unit starts at another branch: «Stacked Units» in [concurrency.md](../operating-model/concurrency.md).

## Cleanup

With head-branch deletion on («Repository Settings» in [issues-and-prs.md](issues-and-prs.md)), the platform deletes the remote task branch at merge. After a unit's pull request merged, the `git-worktree-cleanup` skill removes its worktree when it has one, its work folders («Work Folders»), and its task branch, and updates the main checkout, so the next unit starts from the latest integration branch. It deletes nothing else outside the worktree; it reports any other folder the unit made outside its checkout instead. This needs no further confirmation when every condition holds; otherwise stop and ask:

- the pull request is merged and `git log origin/<integration_branch>..<branch>` is empty,
- the worktree has no uncommitted or untracked changes,
- no other worktree lies inside the worktree,
- the main checkout is on the integration branch, or on the task branch for a unit without a worktree,
- no open pull request has the branch as its base, and no unmerged branch still needs it («Stacked Units» in [concurrency.md](../operating-model/concurrency.md)),
- this task created the worktree and branch.

## Stop Conditions

Stop and report instead of improvising when:

- a commit is about to land on a protected branch, other than the empty bootstrap commit «Branch Policy» allows or the approved merge of «Scaling The Order» in request-lifecycle.md or of «Promotion» or «Urgent Fixes» in release.md with `hosting.platform = "none"`, or project files are about to be edited in the main checkout while «Worktrees» gives the unit a worktree,
- the branch or worktree does not match the unit, or a task branch cut for it does not match the naming pattern,
- local and remote state diverged, or a push would overwrite remote work,
- files cannot be attributed to the current concern,
- verification or a required review is missing for what is about to be pushed.
