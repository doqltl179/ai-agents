---
owns: "How an owner is run (subagent dispatch, fork, or role adoption) and the role protocol every owner follows"
volatility: evolving
reviewed: 2026-10-09
---

# Delegation

Every rendered agent file links here. This page owns the protocol that is the same for every role, so cards only state what is specific to them.

## When

- acting as, or dispatching, an owner.

## Route Away When

- choosing the owner: [routing.md](routing.md),
- the packet passed between owners: [handoff-contract.md](handoff-contract.md),
- whether and how many units run at the same time, and fan-in: [concurrency.md](concurrency.md).

## Running An Owner

The first matching row applies.

| Tool capability | How to run the owner |
|---|---|
| The owner is `orchestrator` | Run it in the main session; subagents usually cannot dispatch further subagents, so a dispatched orchestrator returns a unit plan instead of dispatching |
| The tool can fork this conversation into a subagent, and the unit needs much of what this session already read and is not a review gate | Fork it per «Forking» below; keep the main session as coordinator |
| The tool supports subagents and a rendered agent exists | Dispatch the subagent with a handoff packet; keep the main session as coordinator |
| No subagents, or the owner is not rendered | Adopt the role: read its card, then follow this protocol in the main session |

Dispatch costs tokens and coordination. Use it when the unit is independent, large, or benefits from a fresh context; adopt the role for small units.

## Forking

A fork starts with this conversation, so it rereads nothing this session already read; «Tool Notes» in [tool-adapters.md](../integration/tool-adapters.md) says which tools fork. It costs less than a fresh subagent when the unit needs much of that context, and more when the unit needs only a few parts, which a fresh subagent receives in its packet's `Read set`; a fork of a long session also starts with less room before compaction.

- A fork keeps this session's prompt, not the owner's card: give the rendered card, with its «Project Binding», as an `agentkit.py excerpt` under Received in the packet's `Read set`, and the fork adopts the role under «Role Protocol».
- A reading made on another checkout than the one the fork works in, or one that «Read Set» in [handoff-contract.md](handoff-contract.md) calls stale, is stale in the fork too: compare its `agentkit.py stamp` on both checkouts and put the current version of each changed part the unit relies on under Received.
- Never fork a review gate or another independent judgment, which must not rest on the author's context; dispatch a fresh subagent.

## Role Protocol

1. Start from what you have. Dispatched as a rendered agent or a fork, you work one unit under this protocol, not the request lifecycle or, unless you are `orchestrator`, routing; do not open `AGENTS.md` when its text is already in your context and the packet does not list it under May open. A rendered agent's card with its «Project Binding» is its prompt: do not open it. Adopting a role, in a fork or the main session, take its card and «Project Binding» (paths, stack packs, notes) from the packet when it gives them, else read them. Read the bound stack packs before editing, unless you already have them.
2. Work from the packet's `Read set`: do not open what it lists as received or already loaded, and open a May open entry only for the part it names. Check its stamps once, in one `agentkit.py stamp --check` call on the checkout you work in: reread only the parts you rely on whose stamp is `changed`, find the page that now owns a `missing` one, and report both. Before a hard-to-reverse decision (a release, data, a public interface) rests on an outside fact from an excerpt marked `overdue` or `volatile`, check it against that file's `sources`, and report it as an open question when you cannot.
3. Stay inside `Owns` and the bound paths. When work falls under `Does Not Own`, stop that part and hand it off with a packet; do not do it "just this once".
4. Sync the docs your change affects, and run the role's `Domain Checks` and the verification the change needs before reporting.
5. Leave quality gates to the quality plane; «Never Fake Success» in [integrity.md](../principles/integrity.md) owns the ban on approving your own work.
6. Report in the shape of [handoff-contract.md](handoff-contract.md), including anything you could not do and, in `Read set`, the stamps of files outside your write set that your result rests on.
7. Do not create further units or dispatch other owners unless you are `orchestrator`; report newly found scope instead.
