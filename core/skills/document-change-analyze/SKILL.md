---
name: document-change-analyze
description: "Work out what a new version of an imported outside document asks of the project: compare it with the version before, check the author's own change summary against the actual difference, find the documents, code, and open work each change affects, and list work items that each trace to a change, keeping unclear intent as questions. Use when an imported planning or requirements document was updated, or the user asks what changed in it and what work follows."
category: product
volatility: evolving
reviewed: 2026-12-23
---

# Analyze Document Changes

## Use When
- The repository's copy of an outside document was updated and the work that follows from it is not known yet.
- The user asks what changed between two versions of such a document.

## Do Not Use When
- The new version is not in the repository yet → `document-import` first.
- The repository holds only one version of the document → `requirements-spec-write`; there is nothing to compare.
- The work items are settled and need units and owners → `work-decompose`.

## Inputs
- The path of the copy, and the two versions to compare when they are not the latest two.
- `docs.specs_dir` from the profile.

## Steps
1. Fix the two versions as commits: `git log --oneline -- <copy>`, or the last commit and the working tree when the update is not committed. When their `converter` fields differ, compare from the commit that converted the older version again, per «Imported Documents» in [documentation.md](../../wiki/workflows/documentation.md); when there is none, tell the user that the comparison mixes in conversion differences, and ask whether to go on.
2. List the changes from `git diff <old> <new> -- <copy>`, numbered `C-1`, `C-2`, …: added, changed, or removed, its section, and the old and new content. Set aside text that only moved or wrapped differently. Done when every hunk belongs to a change or is set aside.
3. When the document has its author's own change summary, compare it with the list in both directions: changes it states that the difference lacks, and changes it leaves out. Each mismatch is a question for step 6.
4. For each change, find what it affects, searching for the old value and the changed terms:
   - other imported documents and specs that still state the old content or now contradict the new one,
   - code, data, and assets that implement it,
   - open issues, pull requests, and plans in `.ai/tasks/` whose work it makes wrong or unnecessary.

   Done when each change has its list or `none`.
5. Write the work items, each with one observable result and the changes it serves. Done when every change leads to an item, to `no work` with the reason, or to a question, and no item lacks a change.
6. List the questions: unclear intent, the mismatches of step 3, and the contradictions of step 4, each with the possible readings and who can answer it, the document's author or the user. Never fill in the author's intent by guessing. Settle the user's own with `decision-interview`.
7. Report the analysis and ask the user which items to take on. Pass each accepted one on: a spec that must change to `requirements-spec-write`, work for later to `github-issue-create` with its change and the document version quoted, and work to start now to `work-decompose`. Propose an update or close for each open issue the change overtook.

## Output
- The two versions compared, and the numbered changes with what each affects.
- The work items with their change numbers, where each accepted one went, and the open questions with who answers them. The analysis is a working record: it stays in the report and in the issues made from it, not in a repository file.
