- Try the coaching flow on real games and tune COACH.md
- Allow to render position with additional info like clocks, sidebar with moves, evaluation bar, taken pieces... like on an online board
- Interactive board so you can play me and explain at the same time
  - Maybe also make it Claude-chat ready with an interface that allows interactive coaching like e.g. widgets or whatever...
  - Also consider using existing Stockfish frontends and having a proxy that goes through Claude?
  - Or maybe just render boards inline, have a way to render via unicode or whatever, maybe illustrate images and tell the coach to use them more...
- Render more like Lichess with e.g. marks like "checkmate" and "blunder", etc.
- Render themes

---

So far the skill allows four things:

- Connecting with chess platforms
- General tools for analysis and output of boards as images, FEN, PGN etc.
- Analyzing a game
- Coaching a game

But there's more to teaching chess -- what do you feel is missing from a coaching perspective?

---

Related to that, do you think we should migrate some of the data to SQLite databases for ease of querying? Or maybe CSV/TSV. I like that some stuff is Markdown and readable by users, but it makes hard for you to query.

---

Also related to the previous: at some point you suggested building a database from my game history for easier querying and analysis.

Are there existing tools that help with that? If not, what would you build manually?

---

Related to the database: a table of openings and endgames in `player_games.py stats`, to choose what to work on.

- Question it answers: "I lose a lot in this opening. Is the opening the problem, or what I do afterwards?"
- Per opening: score with its margin of error, and winning chances after move 10 (from the evals Lichess saved in the games)
- Per type of endgame: what I enter it with and what I get out of it
- Limits: only about 1,470 of 5,500 games have evals, and it says where I lose points, not why
- Tried once by hand on 2026-12-23: results in `players/lichess-myname/notes.md`

---

Review the existing skill scripts and documentation in search of bugs and inconsistencies

---

Do you think we should reorganize the skill for token saving and/or improving efficiency and context dirtiness? Or would it be counter-productive because it makes you have less context?

---

Review competitors:

- https://www.reddit.com/r/ClaudeCode/comments/1rawjdj/i_gave_claude_17_chess_tools_via_mcp_and_it/
- https://chessdrive.io/chess-in-claude
- https://mcpmarket.com/tools/skills/chess-commentator
- https://github.com/atomic14/chess-tutor
