<!-- agentkit:generated from core/, .ai/project/. Do not edit: change the source, then run `python tools/agentkit.py sync`. Paths are relative to the project root. -->

# Project Catalog

Active owners, skills, and stack packs for this project. Choose an owner with [routing.md](core/wiki/operating-model/routing.md).

## Owners

### governance (governance)

| Owner | Use when | Binding |
|---|---|---|
| [`orchestrator`](core/agents/governance/orchestrator.md) | Decomposes a request into bounded units, selects the owner for each, orders them as a dependency graph, and sequences review gates through closeout. Use when a request spans several owners or surfaces, or when the right owner is unclear; not for implementing, writing plans, or approving quality. | — |
| [`role-governor`](core/agents/governance/role-governor.md) | Judges the structural fitness of the agent, skill, and stack catalog and its routing: overlap, missing ownership, routing ambiguity, and boundary violations. Returns `continue` or `rework` on structural changes to the kit's core. Use when a catalog or routing change is proposed or no owner fits a task; not for writing docs, content quality review, or task decomposition. | — |
| [`task-planner`](core/agents/governance/task-planner.md) | Records and updates plan files and progress in `.ai/tasks/` for units whose scope and owner are already decided. Use when a decomposed request needs a durable plan, or a unit's status, blocker, decision, or verification result changes; not for choosing owners or dependency order, structural verdicts, or implementing. | — |

### platform (execution)

| Owner | Use when | Binding |
|---|---|---|
| [`ci-cd-engineer`](core/agents/platform/ci-cd-engineer.md) | Maintains CI/CD pipeline definitions: build, test, and deploy jobs, container image builds, signing, installer, and store-upload jobs, artifact publishing, environment promotion, caching, and runners. Use when the change is to how code is automatically built, verified, published, or deployed; not for provisioning infrastructure, local developer tooling, test suite contents, or deciding what ships. | `.github/workflows/**`; github-actions |
| [`devtools-engineer`](core/agents/platform/devtools-engineer.md) | Maintains developer tooling inside the repository: local scripts and CLIs, engine-independent tooling, dev containers and toolchain pins, cross-compilation and flashing tools, linter, formatter, build-tool, and monorepo configuration, and git hooks. Use when the change is to how developers build, lint, flash, or run the project locally; not for CI pipelines, test frameworks, or product code. | `tools/**`; python |

### documentation (execution)

| Owner | Use when | Binding |
|---|---|---|
| [`kit-librarian`](core/agents/documentation/kit-librarian.md) | Maintains agent-facing docs: kit core files in the kit repository and the project overlay `.ai/project/`; keeps links valid, runs `agentkit.py sync` and `check`, and updates `reviewed` stamps after verification. Use when a wiki page, agent card, skill, stack pack, or profile must be added, changed, or regenerated; not for structural verdicts, radar scans, human docs, or editing `.ai/kit/`. | `core/**`, `.ai/project/**` |
| [`localization-specialist`](core/agents/documentation/localization-specialist.md) | Translates and localizes text into target languages directly from the source language: localized docs, UI strings, store listings, product and game text, plus the glossary renderings and style notes that keep terms and tone consistent. Use when text needs a version in another language or translations must follow a changed source; not for writing source text or i18n code. | `docs/**` |
| [`technical-writer`](core/agents/documentation/technical-writer.md) | Writes and maintains human-facing project docs: README, guides, tutorials, API reference prose, and changelog wording, in the source language. Use when user- or developer-facing documentation must be created, corrected, or synced with shipped behavior; not for translations, agent-facing kit or overlay docs, documenting unverified behavior, or executing releases. | `README.md` |

### quality (quality)

| Owner | Use when | Binding |
|---|---|---|
| [`code-reviewer`](core/agents/quality/code-reviewer.md) | Reviews review-ready changes to code, configuration, or docs for correctness, regressions, compatibility, maintainability, test adequacy, and doc sync, and returns approve or rework. Use when a unit is implemented and verified and needs a quality gate; not for fixing the findings or security-specific review. | — |
| [`security-reviewer`](core/agents/quality/security-reviewer.md) | Reviews review-ready changes through a security lens: new attack surface, input handling and injection, authentication and authorization, secrets, dependency and supply-chain risk, and data exposure or privacy; returns approve or rework. Use when a change touches a trust boundary, credentials, personal data, permissions, or dependencies; not for fixing findings or general correctness review. | — |

### release (execution)

| Owner | Use when | Binding |
|---|---|---|
| [`release-manager`](core/agents/release/release-manager.md) | Cuts releases and integrates multi-owner work: version bumps, changelog finalization, tags, release notes, publication and update channels, and fan-in of approved branches in dependency order. Use when approved work is ready to ship or several owners' branches must be merged; not for implementing features, adding changelog entries, release pipelines, approving quality, or semantic conflicts. | `VERSION`, `CHANGELOG.md` |

### evolution (evolution)

| Owner | Use when | Binding |
|---|---|---|
| [`trend-scout`](core/agents/evolution/trend-scout.md) | Monitors the sources the tech radar lists (AI coding tools, model families, agent standards), records dated, sourced intake items, and keeps `core/wiki/evolution/tech-radar.md` entries. Use in the kit repository when a scan is due or an external release, deprecation, or format change may affect the kit; not for stack-pack sources, editing other kit files, or structural decisions. | `core/wiki/evolution/tech-radar.md` |

Inactive core owners (enable in `.ai/project/profile.toml` when work needs them): `accessibility-reviewer`, `ai-application-engineer`, `android-engineer`, `backend-api-engineer`, `cloud-infrastructure-engineer`, `cross-platform-app-engineer`, `data-analyst`, `data-engineer`, `database-engineer`, `desktop-app-engineer`, `embedded-engineer`, `game-runtime-engineer`, `game-tools-engineer`, `graphics-engineer`, `ios-engineer`, `ml-engineer`, `observability-engineer`, `performance-engineer`, `realtime-engineer`, `requirements-analyst`, `software-architect`, `test-automation-engineer`, `ux-designer`, `web-frontend-engineer`

## Skills

### git

| Skill | Use when |
|---|---|
| [`git-branch-start`](core/skills/git-branch-start/SKILL.md) | Start a unit's workspace: run the preflight in the main checkout, then create the unit's own worktree and task branch from the freshly fetched integration branch (or, with worktrees off and no other unit running at the same time, cut the branch in place), named from the unit's issue when it has one, stopping on any unexpected repository state. Use when a unit is about to change tracked files and has no worktree or task branch yet. |
| [`git-conflict-resolve`](core/skills/git-conflict-resolve/SKILL.md) | Bring base-branch changes into a task branch by merging, read the intent of both sides before editing any conflict, resolve, re-verify, and record every override in the merge commit. Use when a task branch lags its base, a pull request reports conflicts, or a merge stopped with conflicted paths. |
| [`git-worktree-cleanup`](core/skills/git-worktree-cleanup/SKILL.md) | Clean up after a unit merged: confirm the merge, confirm nothing unsaved and nothing that still needs the branch, then remove the worktree (when the unit has one) and the unit's work folders, delete the task branch, and update the main checkout to the latest integration branch. Use when a unit's pull request has merged, or its task branch merged into the integration branch, or the user asks to clean up merged worktrees or branches. |

### github

| Skill | Use when |
|---|---|
| [`github-issue-create`](core/skills/github-issue-create/SKILL.md) | Open a GitHub issue with the gh CLI, in the current repository or in another one it is given: search for duplicates first, write the body from the required fields, apply existing labels, and mark it blocked when it depends on unfinished work. Use when a defect, request, or leftover task needs a tracked record on GitHub. |
| [`github-issue-triage`](core/skills/github-issue-triage/SKILL.md) | Review open GitHub issues with the gh CLI: find duplicates, correct labels, mark or unmark blocked issues, close issues only with evidence and a stated reason, group the rest by next step (a decision, a check, work, or waiting), propose a work order, and record the decisions the user makes. Use when the backlog needs grooming, before planning a batch of work, or when asked where the open issues stand or which one to take next. |
| [`github-pr-create`](core/skills/github-pr-create/SKILL.md) | Open a pull request for a finished task branch: confirm branch state, compose the body from the required fields, link issues, apply labels, and check mergeability. Use when a bounded unit is committed and verified and is ready for review. |
| [`github-pr-review-respond`](core/skills/github-pr-review-respond/SKILL.md) | Answer review feedback on an open GitHub pull request with the gh CLI: fetch every comment, classify it as defect, question, or preference, fix in new commits without rewriting history, reply to each thread, re-verify, and re-request review. Use when a pull request has unanswered review comments or a changes-requested review. |

### code-change

| Skill | Use when |
|---|---|
| [`dependency-upgrade`](core/skills/dependency-upgrade/SKILL.md) | Upgrade a library, framework, runtime, or toolchain: read the official release notes and migration guides for every version crossed, upgrade one dependency or one coupled set at a time with the lockfile's package manager, fix breakages in the code, and verify. Use when a dependency needs a newer version for a fix, feature, security advisory, or end of support. |

### review

| Skill | Use when |
|---|---|
| [`code-review-perform`](core/skills/code-review-perform/SKILL.md) | Review exact commits or an exact diff against its stated intent for correctness, regressions, compatibility, maintainability, test adequacy, and doc sync, then report findings and an approve or rework disposition. Use when a unit is implemented and verified and needs the code review gate, or the user asks for a review of a pull request, branch, or commit range. |
| [`security-review-perform`](core/skills/security-review-perform/SKILL.md) | Review exact commits or an exact diff through the security lens: map the trust boundaries it touches, threat-model each one, walk a vulnerability checklist, and report findings and an approve or rework disposition without exploiting live systems. Use when a change touches external input, authentication, authorization, secrets, cryptography, outbound calls, file paths, serialization, dependencies, or sensitive data. |

### localization

| Skill | Use when |
|---|---|
| [`translate`](core/skills/translate/SKILL.md) | Translate text into one or more target languages directly from its single source language: profile the genre, purpose, and tone, settle every term in the glossary, translate each target from the source (never through another translation; Chinese script variants excepted), localize instead of translating literally, protect code and placeholders, and verify completeness, terminology, and naturalness. Use when docs, UI strings, product or game content, or messages need a version in another language, or their source changed. |

### kit

| Skill | Use when |
|---|---|
| [`kit-agent-add`](core/skills/kit-agent-add/SKILL.md) | Add an agent card: confirm no existing owner fits, choose between a stack pack, a project-local extends card, and a new core card, pass a role audit (core) or an overlap check (local), scaffold and write the card, update neighbor boundaries, enable and bind it in the profile, then render and validate. Use when recurring work has no owner, or one project needs a narrower owner inside an existing surface. |
| [`kit-external-adapt`](core/skills/kit-external-adapt/SKILL.md) | Adapt an external prompt, article, policy, or workflow into kit guidance: record provenance, split it into single claims, separate durable patterns from vendor-specific details, keep or reject each, map kept items to their owning page, skill, card, or pack, paraphrase them with facts and inferences marked, and route structural changes to role-governor. Use when someone brings outside guidance and asks the kit to adopt it. |
| [`kit-freshness-review`](core/skills/kit-freshness-review/SKILL.md) | Review overdue kit and overlay files: list them with the freshness command, batch them by volatility, verify each against its sources and against reality, fix or confirm it, bump the reviewed date, record the review, and validate. Use when the freshness command or check reports overdue files, before a kit release, when the user asks for a freshness review, or when a release changes a language, framework, or tool that a stack pack covers. |
| [`kit-install`](core/skills/kit-install/SKILL.md) | Install the kit into a project as one tracked unit: open its issue and task branch, run the installer, adopt every hand-written or unmanaged instruction file it reports into the overlay (deleting them only with user confirmation), fill the profile through codebase onboarding with the policy the user confirms, render and validate, settle the integration branch and open the pull request into it, and after it merges propose the remaining repository settings and a label review. Use when a project has no `.ai/kit/` yet and should start using the kit. |
| [`kit-lesson-capture`](core/skills/kit-lesson-capture/SKILL.md) | Capture a lesson after a user correction or a durable discovery: screen out what must not be persisted, check whether an owner already states it, choose its destination in order (a code change, an automated check, or a written store: project lessons file, project wiki page, or an upstream kit proposal), and write one concise lesson with its reason. Use when the user corrects an agent's approach, or a task reveals a fact or pitfall that future tasks in this project will need. |
| [`kit-page-add`](core/skills/kit-page-add/SKILL.md) | Add a wiki page to the core kit or the project wiki: confirm no page owns the question yet, place it by question shape, scaffold it, write it to the page spec, replace duplicate copies elsewhere with links, then regenerate indexes and validate. Use when a rule, policy, or project fact has no owning page, or when a page must be split by question. |
| [`kit-page-update`](core/skills/kit-page-update/SKILL.md) | Change an existing wiki page: locate the single owning page, edit only that owner, classify the rule type, update links and dependent skills and cards, bump the reviewed date only after verification, then regenerate and validate. Invariant changes go through role-governor first. Use when a rule, fact, or route on an existing page is wrong, outdated, incomplete, or contradicted by another file. |
| [`kit-role-audit`](core/skills/kit-role-audit/SKILL.md) | Audit the boundaries of agents, skills, and stack packs for role-governor: list those involved, compare what they own or cover pairwise, grade overlap, find missing ownership and routing ambiguity, decide keep, narrow, split, merge, or reject for each, and issue a continue or rework verdict with required edits. Use when a core agent, skill, or stack pack is proposed, one is split, merged, narrowed, or removed, or routing keeps picking two owners or none. |
| [`kit-skill-add`](core/skills/kit-skill-add/SKILL.md) | Add a skill: confirm the need is a procedure rather than a role or a rule, confirm no existing skill covers it, make sure every policy it applies has an owning page, scaffold it, write steps that link policy instead of restating it, list it on the cards it belongs on, then render and validate. Use when several owners repeat the same ordered task with stable inputs and outputs and no skill holds it. |
| [`kit-stack-add`](core/skills/kit-stack-add/SKILL.md) | Add a stack pack to the kit repository: confirm a pack is the right asset and none exists, gather official sources first, scaffold it, write only what a capable model gets wrong or cannot know, with dated Version Notes and the sources that keep it current, then render and validate. Use when an owned surface uses a language, framework, or infrastructure tool the kit has no pack for. |
| [`kit-trend-scan`](core/skills/kit-trend-scan/SKILL.md) | Scan the tech radar watchlist for trend-scout: for each item due, read official release notes and changelogs, identify changes that affect kit files (tool formats, model capabilities, deprecations, new major versions, new practices), file an intake record per change with source and date, and update the radar's last-checked date and status. Edits nothing outside the radar. Use when watchlist items are due for a check, or a major release lands in a watched tool, standard, or model. |
| [`kit-update`](core/skills/kit-update/SKILL.md) | Update the kit installed in a project: record the current version, clear local kit edits, run the updater against the upstream or a local path, read the migration notes between versions, apply the required overlay changes, then render and validate. Use when a newer kit release exists, a migration note or fix is needed, or the user asks to update the kit. |
| [`kit-upstream-propose`](core/skills/kit-upstream-propose/SKILL.md) | Propose a kit change from an installed project to the upstream kit repository: confirm the change is generic, check it is not already fixed upstream, strip project details and secrets, and file an issue or pull request with evidence, the intended owning file, and an impact class. Never edits `.ai/kit/` locally. Use when the user asks for it, or `evolution.propose_upstream` is true and a core rule, skill, card, or pack is wrong, missing, or outdated for every project, not just this one. |

### planning

| Skill | Use when |
|---|---|
| [`codebase-onboard`](core/skills/codebase-onboard/SKILL.md) | Map an unfamiliar codebase quickly while reading narrowly: entry points, build and test commands, directory map, architecture, and conventions; propose values for .ai/project/profile.toml (commands, policy, hosting, docs, release, bindings, stacks) and draft .ai/project/wiki/overview.md and, for a project with navigable screens, the feature map. Use when the kit is newly installed in a project, or work starts in a codebase or area that no project doc describes. |
| [`decision-interview`](core/skills/decision-interview/SKILL.md) | Settle the open decisions behind a request, plan, or design with the user: list the decisions and their prerequisites, look up every fact yourself, ask in numbered rounds only the decisions whose prerequisites are settled, each with a recommended answer, repeat until none is open, and confirm the shared understanding. Use when several user-owned decisions are open before work starts, or the user asks to be questioned about a plan. |
| [`work-decompose`](core/skills/work-decompose/SKILL.md) | Break a request into bounded units with one owner each: extract the goal and acceptance criteria, map the surfaces touched, select owners from the project catalog, find dependency edges, choose serial or parallel execution within the node budget, assign verification and review gates, and produce a unit table. Use when a request spans several owners or surfaces, or its owner is unclear. |

### release

| Skill | Use when |
|---|---|
| [`release-cut`](core/skills/release-cut/SKILL.md) | Cut a requested release: confirm scope, choose the version, finalize the changelog, bump version files, commit, promote to a separate release branch, tag with release notes, and publish only after explicit confirmation. Use when the user or an approved plan asks to release the work merged into the integration branch, or the user decided that an urgent fix must ship. |

### ops

| Skill | Use when |
|---|---|
| [`ci-failure-triage`](core/skills/ci-failure-triage/SKILL.md) | Diagnose a failing CI run: fetch the failed logs, classify the failure as code defect, dependency upgrade, test flake, environment, configuration, or external outage, reproduce it locally with the matching profile command, then fix it or hand it to its owner without disabling checks or labeling flakes without evidence. Use when a CI check fails on a pull request, branch, or release, or a check is suspected to be flaky. |

## Stack Packs

| Pack | Kind | Paths | Bound to |
|---|---|---|---|
| [`github-actions`](core/stacks/infra/github-actions.md) | infra | `.github/workflows/*.y*ml`, `.github/actions/**` | ci-cd-engineer |
| [`python`](core/stacks/languages/python.md) | language | `**/*.py`, `**/*.pyi` | devtools-engineer |
