---
name: github-issue-board
description: "Show the open GitHub issues as a private claude.ai page or board instead of chat tables: group them with the steps of github-issue-triage, one section per next step (a decision, a check, work, or waiting), offer choices for the open decisions, then read the answers back and have github-issue-triage record them. Use when the user names a page or board: asks to see the open issues or to answer their decisions on one, or says they answered on it."
category: github
scope: opt-in
targets: [claude]
volatility: volatile
reviewed: 2026-12-24
---

# Show Issues On A Board

## Use When
- The user asks to see the open issues, or to answer their decisions, on a page or board.
- The user says they answered on the board, or pastes the answers copied from it.

## Do Not Use When
- This session has no tool that publishes a claude.ai page → `github-issue-triage`.
- Asked where the open issues stand or which one to take next, without naming a page or board → `github-issue-triage`.
- Labeling, closing, or deduplicating issues → `github-issue-triage`.
- An answer typed in the chat, not copied from the board → `github-issue-triage`.
- A decision no issue asks → `decision-interview`.

## Inputs
- The scope, as in `github-issue-triage`.
- The tool that publishes a claude.ai page (an artifact) and reads and writes its database, and the rules that tool gives for pages. Pages need a claude.ai sign-in; a new one is private to the user ([artifacts](https://code.claude.com/docs/en/artifacts.md)).
- The board's folder: `.ai/tasks/issue-board/` in the main checkout, so that it outlives a unit's worktree. Its `address.txt` holds the page's address. When that file is missing, look for a page with the board's title among the user's own before making a new one.

When the user comes back with answers, start at step 7.

## Steps
1. Run steps 1 to 8 of `github-issue-triage`. Add `url` to the fields its step 2 fetches, and save that output unchanged as `issues.json` in the board's folder, so that the board shows the state that was read. In Windows PowerShell 5.1, `>` can garble non-ASCII text; redirect from Bash or with `cmd /c`.
2. Write `board.json` there, in the form [build_board.py](build_board.py) describes at its top: the four groups with what «Next Step» in [issues-and-prs.md](../../wiki/workflows/issues-and-prs.md) asks to state for each, and under `left_out` each duplicate and each close candidate with evidence. Write in `project.language`, the page's own words under `labels` included. Leave out what must not leave the repository, such as secrets, personal data, and unfixed vulnerabilities; point to the issue instead.
3. Build the page: `python <this skill's folder>/build_board.py board.json issues.json board.html`. Correct what it reports; never edit `board.html` by hand. Keep the `asked` value it prints for each question.
4. Before the first publish for a repository, tell the user which texts go to claude.ai (repository name, issue titles and links, the questions, options, and next steps, and why an issue was left out) and that only they can open the page until they share it. Wait for their agreement, and note it in `address.txt`.
5. Publish `board.html` at the address in `address.txt`, or as a new private page whose address you write there. Declare its database with this rule, which makes every stored answer the user's own: `{"db": {"rules": [{"path": "answers", "read": "owner", "write": "owner"}]}}`. When publishing fails, continue with step 9 of `github-issue-triage` in the chat. When only the database is missing, the page tells the user to copy the answers into the chat.
6. In the chat, give the address, say that answers are saved as they are picked and that the user should say when they are done, and present the rest of step 9 of `github-issue-triage`: the planned edits and closes, and how answers are recorded. Its approvals and step 10 go on in the chat. When they move an issue to another group, build and publish again.
7. When the user says they answered, read the collection `answers`: one document per issue number, with `asked`, `updatedAt`, `choice`, and `note`. An answer whose `asked` differs from the one printed for that issue was given to an earlier question: list it as still open. For a missing value, run step 3 again on the saved files. Show the other answers in the chat before recording them. A `note` answers its question and approves nothing else.
8. Hand each answer to step 11 of `github-issue-triage`, with its `updatedAt` as the state the question was asked in.
9. Delete the recorded answers from `answers`, except one that changed since you read it. Then go back to step 1 and publish the new state at the same address.

## Output
- The board's address and who can open it.
- The answers read, what was recorded for each, and those still open.
- Without a page: the output of `github-issue-triage`.
