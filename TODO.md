- Try the coaching flow on real games and tune COACH.md
- Allow to render position with additional info like clocks, sidebar with moves, evaluation bar, taken pieces... like on an online board
- Interactive board: the shared board works (`live_board.py`). Still to do:
  - Practise openings on it (try the Scotch first, to see what it needs)
  - Play against me and explain at the same time
  - Maybe also make it Claude-chat ready with an interface that allows interactive coaching like e.g. widgets or whatever...
  - Or maybe just render boards inline, have a way to render via unicode or whatever, maybe illustrate images and tell the coach to use them more...
- Render more like Lichess with e.g. marks like "checkmate" and "blunder", etc.
- Render themes
- Setup helper for initializing the skill and its dependencies
- Ensure stuff like Lichess login works in Claude Chat
- Help the SKILL understand if it's running on a persistent or ephemeral environment and behave differently

---

Do you think we should reorganize the skill for token saving and/or improving efficiency and context dirtiness? Or would it be counter-productive because it makes you have less context?

---

Online persistence: my games, notes and preferences should follow me to other computers and to Claude chat

- Simplest start: a private git repo only for the study data, separate from the skill. Claude chat would need something more
- Maybe the folder shouldn't be the same as the skill development folder? Or maybe yes?

---

Review competitors:

- https://www.reddit.com/r/ClaudeCode/comments/1rawjdj/i_gave_claude_17_chess_tools_via_mcp_and_it/
- https://chessdrive.io/chess-in-claude
- https://mcpmarket.com/tools/skills/chess-commentator
- https://github.com/atomic14/chess-tutor
- https://encroissant.org/
- https://lichess.org/insights/<username>
- https://gadycosteff.com/cql/index.html
- https://github.com/philphilphil/blunderbase
