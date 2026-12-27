# Discussion: Organising session-dashboard cards as a status board

**Date**: 2026-12-25
**Participants**: Priya, Jordan, Bella, Tomas
**Status**: Concluded

## Context
The user shared a screenshot of Herdr Fleet, a board with status columns, and asked whether it would be a better way to organise the session-dashboard cards. They like some of its ideas and know the dashboard lacks some of its functionality.

session-dashboard 0.1.5 today: one card per repository, one row per live session; states shown are waiting, your turn (chip for 10 minutes), busy, idle, with quiet (idle over 30 minutes) folded. cpm-next stories (needs you, blocked, building) are listed once per checkout at the foot of the card. Data comes from claude-monitor's sessions.json, session transcripts and epic docs. It only knows live sessions; nothing records finished work.

Mockups (sample data): https://claude.ai/artifact/Pf5S1ggSz57wRxY4uKV2hs

## Decisions
- The idea to take from Herdr Fleet is position: where a card sits tells you its state — the user's choice.
- Layout A, state columns — the user's choice; the dashboard is kept full screen on its own Mac desktop.
- One page that reflows to the narrow stack (C) when the window is narrow, so a second copy beside a terminal needs no separate view — Priya and Bella.

## Open Questions
- Do cards keep a stable order within a column, newest arrivals at the bottom (Priya, Tomas)?
- How is a session's time in its current state derived, and what shows when it can't be (Tomas)?

## Positions Not Taken
- B, repository lanes — more empty space and less text per card; nobody backed it.
- C at every width (Jordan) — the user chose A for full screen; C survives as the narrow form.
- Keep repository cards with a "needs you" strip (Jordan) — position by state was what the user wanted.
- "Done today" column — needs stored history of finished sessions; left out of a first pass (Bella).
- Herdr's stats bar, MVP and trophies — change nothing the user does next (Jordan).

## Recommended Next Step
`/cpm-next:plan docs/discussions/02-discussion-session-dashboard-board-view.md`, run in the repository that holds session-dashboard's source (not claude-skills).
