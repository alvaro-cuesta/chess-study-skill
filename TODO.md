- Try the coaching flow on real games and tune COACH.md
- Explicitly instruct the skill to be self-healing
- Allow to render position with additional info like clocks, sidebar with moves, evaluation bar, taken pieces... like on an online board
- Interactive board so you can play me and explain at the same time
  - Maybe also make it Claude-chat ready with an interface that allows interactive coaching like e.g. widgets or whatever...
  - Also consider using existing Stockfish frontends and having a proxy that goes through Claude?
  - Or maybe just render boards inline, have a way to render via unicode or whatever, maybe illustrate images and tell the coach to use them more...
- Render more like Lichess with e.g. marks like "checkmate" and "blunder", etc.
- Render themes

---

Add a top-level CLAUDE.md where you annotate learnings about developing the skill itself

---

How much of what we've done recently (and even non-recently) is adding heuristics into tools that might confuse you instead of help?

When you did the analysis that prompted all the tools in the recent non-Stockfish commits... did you write a tool like what you've built, or did you figure them out from first principles?

I am worried that adding too many heuristics is going to skew your analysis for the worse -- my take is that tools should be supportive, not dictating the analysis (unless you've been writing these ad-hoc analyzers already, in which case maybe they make sense to stay)

I am NOT against having such heuristic tools, but let's rethink from first principles if they are the way to go -- maybe they should stay but we need to clarify their usage (they are supporting, not the main way to go) or they are just shortcuts to find obvious stuff but you still need to rationalize... I don't know

Or e.g. strategy.md -- if you had the knowledge to generate it... do you even need it?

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

Review the existing skill scripts and documentation in search of bugs and inconsistencies

---

Do you think we should reorganize the skill for token saving and/or improving efficiency and context dirtiness? Or would it be counter-productive because it makes you have less context?

---

Review competitors:

- https://www.reddit.com/r/ClaudeCode/comments/1rawjdj/i_gave_claude_17_chess_tools_via_mcp_and_it/
- https://chessdrive.io/chess-in-claude
- https://mcpmarket.com/tools/skills/chess-commentator
- https://github.com/atomic14/chess-tutor
