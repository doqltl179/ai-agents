<!-- agentkit:generated from core/START.md, .ai/project/profile.toml. Do not edit: change the source, then run `python tools/agentkit.py sync`. Paths are relative to the project root. -->

# Agent Start

This project uses agentkit: a shared wiki of rules, agent roles, skills, and stack packs. Read this once per session, classify the task, open only the smallest route below, and stop at the first page that owns your question. Do not read the whole wiki.

## Path Conventions

- Kit: read-only rules, roles, skills, and stack packs. Its root is shown in «This Project» (`.ai/kit/` in installed projects).
- Overlay `.ai/project/`: project-owned facts. `profile.toml` (parameters, commands, active roles, bindings), `agents/`, `skills/`, `wiki/`, `lessons.md`.
- Generated, never edit: `AGENTS.md`, `CLAUDE.md`, `.ai/generated/`, and the tool folders. Change the source, then run `agentkit.py sync`.
- Working records, not committed: `.ai/tasks/`.
- Paths in rendered agent files are relative to the project root.

## Where To Go

| You are about to… | Open |
|---|---|
| Work on one unit dispatched to you as a rendered agent | «Role Protocol» in [delegation.md](core/wiki/operating-model/delegation.md), unless your card already holds it; instead of the request lifecycle and routing rows |
| Handle any request from start to report | [request-lifecycle.md](core/wiki/operating-model/request-lifecycle.md) |
| Choose who does the work | [routing.md](core/wiki/operating-model/routing.md), then `.ai/generated/catalog.md` |
| Act as an owner, delegate, or hand off | [delegation.md](core/wiki/operating-model/delegation.md), [handoff-contract.md](core/wiki/operating-model/handoff-contract.md) |
| Plan non-trivial work | [planning.md](core/wiki/workflows/planning.md) |
| Decide how much a change may touch | [change-scope.md](core/wiki/workflows/change-scope.md) |
| Run several units or agents at the same time, or one step that may not fit in memory | [concurrency.md](core/wiki/operating-model/concurrency.md) |
| Add a dependency, change a public interface, or migrate data | [code-changes.md](core/wiki/workflows/code-changes.md) |
| Start a unit (worktree, task branch) or commit | [git-workflow.md](core/wiki/workflows/git-workflow.md) |
| Open or handle an issue or pull request | [issues-and-prs.md](core/wiki/workflows/issues-and-prs.md) |
| Verify a change | [verification.md](core/wiki/workflows/verification.md) |
| Review a change | [review.md](core/wiki/workflows/review.md) |
| Change human-facing docs | [documentation.md](core/wiki/workflows/documentation.md) |
| Translate text into another language | [translation.md](core/wiki/workflows/translation.md) |
| Release, promote the integration branch to the release branch, or urgently fix a released version | [release.md](core/wiki/workflows/release.md) |
| Edit agent docs (kit or overlay) | [authoring/README.md](core/wiki/authoring/README.md) |
| Store a fact, lesson, or decision | [memory-policy.md](core/wiki/operating-model/memory-policy.md) |
| Keep the kit current, or adopt outside guidance | [evolution/README.md](core/wiki/evolution/README.md) |
| Install, update, or configure the kit | [integration/README.md](core/wiki/integration/README.md) |
| Anything else | [wiki/README.md](core/wiki/README.md) |

Skills and their triggers are listed in `.ai/generated/catalog.md`; run one when its trigger matches instead of improvising the procedure. When your tool's skill list leaves out some or all descriptions, match the task against the triggers under «Skills» there before you start.

## Stop First

Each line's full rule lives on the linked page.

- Never fake success; never claim a check you did not run — [integrity.md](core/wiki/principles/integrity.md)
- Stop when the request is impossible; pause for scope expansion or a decision the user owns — [integrity.md](core/wiki/principles/integrity.md)
- Change only what the request needs, and remove what your change left unused — [change-scope.md](core/wiki/workflows/change-scope.md)
- Confirm before destructive, irreversible, or outward-facing actions — [integrity.md](core/wiki/principles/integrity.md)
- Each unit: issue first, its own worktree from the integration branch, pull request back into it; an urgent fix uses the release branch instead, and a stacked unit starts from the branch it builds on — [request-lifecycle.md](core/wiki/operating-model/request-lifecycle.md)
- Never commit directly to a protected branch or edit files in the main checkout — [git-workflow.md](core/wiki/workflows/git-workflow.md)
- One fact, one owner: link instead of copying; never edit generated or kit files — [ssot.md](core/wiki/principles/ssot.md)
- Read narrowly, do not reread what you already have unless it changed, and answer with the smallest complete result — [context-budget.md](core/wiki/operating-model/context-budget.md)
- Report to the user in the language set by `project.language` — [handoff-contract.md](core/wiki/operating-model/handoff-contract.md)

## This Project

- Project: **agentkit** — Portable, single-source-of-truth agent documentation kit (rules, roles, skills, stack packs, and a renderer) installed into other projects.
- Kit: version 1.4.2, this repository is the kit itself; kit root is the repository root. CLI: `python tools/agentkit.py <sync|check|capacity|freshness|excerpt|stamp|new|update>`
- Overlay: `.ai/project/` · Owners and skills: `.ai/generated/catalog.md` · Project wiki: `.ai/project/wiki/README.md` · Lessons: `.ai/project/lessons.md`
- Human-facing language: `ko`

### Project Rules

An entry that starts with `Replaces «<Section>» in <page>.md:` replaces, in this project, the rules of that core section it contradicts, including their summary lines in «Stop First», per «Layers and Precedence» in [ssot.md](core/wiki/principles/ssot.md).

- When README.md changes, update docs/ko/README.md and docs/ja/README.md in the same unit; localization-specialist translates each directly from README.md.

### Commands

| Key | Command |
|---|---|
| `commands.build` | `python tools/agentkit.py sync` |
| `commands.test` | `python -m unittest discover -s tools/tests -v` |
| `commands.lint` | `python tools/agentkit.py check` |

Not available (report the gap, do not guess): `install`, `format`, `typecheck`, `e2e`, `run`, `worktree_setup`, `worktree_teardown`

### Parameters

| Key | Value |
|---|---|
| `policy.integration_branch` | develop |
| `policy.release_branch` | main |
| `policy.protected_branches` | develop, main |
| `policy.issue_first` | true |
| `policy.worktrees` | true |
| `policy.worktree_root` | .worktrees |
| `policy.work_root` | — |
| `policy.max_parallel_units` | 0 |
| `policy.branch_pattern` | <type>/<scope>-<summary> |
| `policy.commit_convention` | conventional |
| `policy.commit_language` | ko |
| `policy.review_gate` | non-trivial |
| `hosting.platform` | github |
| `hosting.ci` | true |
| `hosting.area_labels` | core, tooling, repo |
| `docs.readme` | README.md |
| `docs.changelog` | CHANGELOG.md |
| `docs.source_locale` | en |
| `docs.specs_dir` | .ai/project/wiki |
| `docs.adr_dir` | .ai/project/wiki/decisions |
| `docs.glossary` | docs/glossary.md |
| `release.tag_pattern` | v{version} |
| `evolution.upstream` | https://github.com/doqltl179/ai-agents |
| `evolution.propose_upstream` | false |
