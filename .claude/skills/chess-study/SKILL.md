---
name: chess-study
description: Study chess and coach the user. Review games, find what to improve, analyze positions with engines, look up openings and endgames, get stats from or search whole game histories, show diagrams or a live board, and play against them. Use whenever the user wants to play, go over, download or discuss a chess game (even before sharing it), asks about a chess position, opening, endgame or player, wants to improve at chess, or shares a Lichess or Chess.com link, game ID or username, a PGN or a FEN. Even for quick questions about how to play, use it instead of answering from memory.
license: GPL-3.0-or-later
compatibility: Needs Python 3.11+. Engine analysis needs a chess engine (an installer script is included). PNG output needs cairosvg or Chrome/Edge. Needs network access to Lichess and Chess.com for games, openings and endgames, and to GitHub, PyPI and a few other sites for installing.
---

# Chess study toolkit

A set of small, composable command-line tools for working with chess games. All scripts live in the folders of `scripts/`, next to this file ("Tools" says which is where; elsewhere they are named without the folder), and need Python 3.11+ and no other packages: python-chess comes with them, in `scripts/vendor/`. The engine tools need a chess engine (`install_engine.py`). What is in `scripts/support/` is used by the tools, not run by hand.

The tools keep their files in two folders, which these docs call `data/` and `.cache/` wherever they are ("Where the files are"): `data/` is the user's (games, knowledge, players) and worth keeping, and `.cache/` is what the tools can get again (engines, what was measured on this computer, the live board's state). If the user wants to back up their data or take it elsewhere, it's `data/`: never include `.cache/`, because the Lichess token may be in it.

Position-based tools (`eval_position`, `inspect_position`, `links`, `tablebase`, `explorer`, `render_board`) share the same way of choosing a position: `--fen FEN`, or a PGN file plus `--at` (`start`, `end`, `12w` / `12.` = after White's 12th move, `12b` / `12...` = after Black's 12th, or a ply number). `--line "Qh5 g6"` plays moves from there first, to look at a hypothetical position; `pass` in a line passes the turn, which shows what the opponent threatens (`eval_position.py --at 21w --line pass`).

**Never draw or track a position in your head.** Take it from a tool every time, also after each move when you play with the user: `render_board.py` without `-o` prints the board and its FEN as text, and `--line` plays the moves first. A board worked out by hand looks right even when a pawn is missing, and everything said about it is then wrong too.

**Showing a position** to the user is another matter, and how depends on them and on where they are now. Go by what they have said they prefer (`data/knowledge/preferences.md`), and by what this app can show. If they have never said, send a picture (`render_board.py -o <file>.png`), and use text where pictures can't be seen. For text with chess symbols, it matters where you are: `--text wide-symbols` lines up only in apps and browsers, and `narrow-symbols` only in terminals, your own included if you run in one. If you can't tell, letters line up in both. The same person may want something else in another app, on the phone or in a terminal, so when you note a preference, say where it was.

## Guides

This file is for every session. These are for particular ones: when one applies, read it and follow it.

- **`references/coach/COACH.md`**, coaching: whenever the user wants to learn or to do something with you, not just see a fact. It has the rules for any coaching. With it, read the one for what they asked, one file at a time (some agents cut long outputs, and what they cut is lost):
  - **`references/coach/REVIEW.md`**, looking back at games: "review my game", "what did I do wrong", "help me find it myself", patterns, opening or opponent prep, recording lessons.
  - **`references/coach/PRACTICE.md`**, doing something now: playing against you or playing a position out ("let's play it from here"), "quiz me", drills, the live board.
- **`references/FILES.md`**, the user's files: before you first save something in a session, and when `folders.py` says that nothing is settled.
- **`references/SYNC.md`**, the same chess in several places: on a temporary machine, when what they ask needs their notes or there is something to save, and anywhere when they want their chess on another computer or in chats, or `folders.py` tells you to.
- **`references/SETUP.md`**, setting up: when the user wants to set up, install or change something. It isn't needed to start ("What this person needs now").
- **`references/THEMING.md`**, the look of the diagrams and the live board: when the user wants other colors, pieces, a font, or a board like one in a screenshot.

## Where the files are

Run `folders.py` at the start of a session that uses their files or saves something: it says where `data/` and `.cache/` are. Use those real paths wherever these docs or a tool's help say `data/...`, both in commands and in the files you write yourself.

- **If nothing is settled,** the tools can still answer, but the ones that save something stop. When you first need to save, read `references/FILES.md` and settle it.
- **If there is chess in two places,** the current folder and the one in the settings, the tools that use it stop and show both. Don't choose for them, not even to answer quickly: ask which one is theirs. The answer is remembered, and `folders.py --help` says how to give it and how to combine the two.
- **On a temporary machine,** such as a chat app's, their files are lost with it. But they may have a shared copy that you can reach, in cloud storage or in a git repository, so read `references/SYNC.md` before you use their notes or save. If there is none, once there are new notes worth keeping, tell them so in a sentence and ask whether to keep them for next time: in storage that they have connected, or else in a ZIP of `data/`, to upload at the start of their next chat. Do it only when they say yes to that.
- **If `data/` is in a git repository of its own, or one for their chess,** keep it up to date without asking: pull before you read their notes, and commit and push whatever you save, downloaded games included, before you end your turn (`references/SYNC.md`, "Saving"). If it's public or for something else, don't: it has notes about them and the people they play, so say so and ask first.

## What this person needs now

Someone with a question about chess wants an answer, not an interview. What helps them most depends on who is asking, what they asked and how, what is already here, and whether they will use this computer again. `folders.py` shows the signs of a temporary machine, so look at them before you offer a download, a benchmark or the live board. Think it through each time. What follows is how to weigh it, and the cases are examples, not rules: when they don't fit the person in front of you, do what helps that person. Only one thing is fixed: never install anything without asking, except Stockfish on a clearly temporary machine (below).

**How much of a good answer can you give right now?** A lot is at hand without a download: the rules and the facts of a position, the evals and best moves of a game that Lichess has analyzed (`engine/lichess.json`), the opening explorer, the online tablebase.

- **All of it:** answer, and don't offer an engine out of habit. "Is this mate?", a known opening position and an endgame with few pieces are often like this.
- **Most of it:** give them that straight away, say what is missing, and ask whether they want it. For example, why they lost is clear when the evals collapse on one move, and an engine would only add which other moves worked.
- **Little of it, or something that could be wrong:** stop before you do the work. Say what you need and why, and ask. A weak answer costs them time, and a wrong one teaches them something false. For example, "what can I learn from this game?" when it has no evals: you can see how it ended, but not which moment decided it, and the last blunder may have come when the game was already lost. So a lesson from the end is little of the answer, however true it is. A choice between moves in a sharp position that no database knows is often like this too.

**What would fill the gap, and is it worth it to them?**

- Take what fits the question: Stockfish for the best move or for where a game turned, Maia for what players at their level do, endgame tables for an engine that has to judge endings. For a Lichess game without evals, Lichess's own analysis takes one click of theirs and no download, but it can't judge other moves or their own ideas. Say what it adds here, and its size.
- On a computer they will use again, a download also serves the next questions, so it can be worth offering for a small gain today. On a temporary machine, such as a chat app's, it's gone afterward, so it has to be worth it for this answer alone.
- **On a clearly temporary machine, when the answer needs Stockfish, install it without asking,** and tell them in a sentence. For example, to go over a game without evals. Nothing changes on their computer, and asking only delays a better answer. Don't analyze by thinking instead. Still ask for anything larger, such as Maia, and when you aren't sure that the machine is temporary: a container can be permanent, and a temporary current folder can be on their own computer. If they said not to install anything, don't.
- If they will use this computer again and nothing was settled when you began (`folders.py`), they may want the whole setup rather than one thing at a time. Say once, in a sentence, after you have helped them, that you can set everything up.

**How long are they happy to wait?** Run anything slow in the background, and go on with them meanwhile.

- Questions about how they play need their history. All of it is best, and for most players it arrives in minutes. When it would keep them waiting (tens of thousands of games, or they want an answer now), you can get the latest games first, answer from those, and let the rest download in the background (`player_games.py --help`). Say which games an answer is based on.
- Stop and wait only when the question really needs every game, and tell them why.
- A new engine works without being measured, but on a computer they will use again, a few minutes of `benchmark_engine.py` make every later search get more done. It needs the computer to itself: next to other work it slows that down and measures wrong. So offer it when it doesn't stand between them and their answer, such as when you have answered or they are about to take a break, and run it in the background then. Before a long job, such as thousands of positions, it can be worth doing first. If they already said no to it (`--show` says so), leave it.

## Network access

When a tool fails with a network error, a "blocked" message or a refusal (HTTP 403), run `check_network.py`: it says which sites are blocked or refuse us, and what to do about each. In a sandbox, running it once at the start of a session avoids surprises.

Don't work around a block or a refusal: no mirrors, other hosts or proxies, and no engines from a package manager (`apt`, `pip`...). Carry on with what works, and tell the user what failed and what is missing when it happens, not only if they ask.

## How to study a game

This is a whole study. A single question may need only part of it ("What this person needs now").

1. Fetch it into its folder: `fetch_game.py --save <link>`.
   - **Lichess game without server analysis** (`meta.json` has `"has_evals": false`): if there is no engine here yet, settle first with the user how to check the game ("What this person needs now"). Otherwise, by default, get Lichess's analysis too. Run `lichess_analysis.py <folder> --open --wait --save` in the background, and tell the user that a browser tab is open and they need to click "Request a computer analysis" (Lichess doesn't let API tokens request it). Carry on with the next steps meanwhile. When it finishes, `source.pgn` has Lichess's evals; use them as a second opinion next to the local engine. Skip this if the user says not to bother.
   - Chess.com games: no Lichess analysis unless the user explicitly asks to import the game.
2. Run `analyze_game.py` on `source.pgn` (`--side me` if it's the user's game) with `--verify` and the engine you choose (usually `--engine stockfish`, so that its marks compare with Lichess's), in the background (it takes a few minutes), and save the annotated PGN and JSON in `data/games/<id>/engine/`. Judge moves by the verified report.
3. The flagged moves are where to start, not the full list: go through the game yourself too. For each critical moment, find out *why* before saying anything. Look at the position and form your own explanation first, then test it (`references/coach/REVIEW.md`, "Think first, then check"): `inspect_position.py` for the facts, `eval_position.py` for the candidate moves and lines you want to talk about, `explorer.py --deviation` for the opening, and `tablebase.py` for endgames with 8 or fewer pieces. When no short tactic explains a moment, don't stop at "it's a long engine line": decide whether it is positional or engine-deep, and for a positional one work out the plan (`references/coach/COACH.md`, "Positional moments").
4. Show the moments with `render_board.py` (an HTML sheet for the user, PNGs for yourself). When you mention a move in text, add its links from `links.py`.

For a review aimed at the user's improvement, follow `references/coach/COACH.md` and `references/coach/REVIEW.md` instead of stopping here.

Never state an evaluation, a best move, or a tactic you have not checked with these tools. Engine output says *what*; working out *why* is your job, and the tools check it. **No tool here looks for tactics or plans.** If you haven't looked, nobody has.

Run them with the path relative to this skill's directory, e.g. `python <skill-dir>/scripts/platforms/fetch_game.py ...`.

## Save as you go

A session can stop at any message, and the next one starts without this conversation. So don't keep things for the end: write each one down in the same turn you learn it, in the folder it belongs to. **Read `references/FILES.md` before you first save something in a session**: it has the names and formats, which the tools and later sessions count on.

- `data/games/<id>/`: conclusions about the game, checked lines and evals worth keeping, what the user was thinking, and what is still open (a moment half discussed, a topic they want to come back to). `review/review.md` for a review, `notes.md` for anything else.
- `data/knowledge/`: anything lasting about the user that isn't tied to one game. Read it at the start of any chess-study work, and update it whenever they tell you something lasting, or you notice a pattern across games. Never guess their username: ask for it.
- `data/players/<site>-<username>/notes.md`: what a game shows about a player.

Correct a note when the discussion changes it. Leave out the answer to an exercise the user hasn't solved yet: they may read the file. When you pick up a game again, read its notes first and carry on from what is open.

## Tools

**Run a tool's `--help` before you first use it in a session, and print it whole, without `head`.** It is the tool's full documentation: options, examples, what the output means and what it leaves out. The lines below only say which tool to reach for and what you must know before running it. Read several at once: `for t in coaching/links engine/eval_position; do python scripts/$t.py --help; done`. `player_games.py`, `lessons.py` and `engine_server.py` have subcommands, whose options are in their own help (`lessons.py add --help`).

Getting games and players:
- **`platforms/fetch_game.py`**: a Lichess or Chess.com game, study or broadcast as PGN, from a link or id. When the user gives a game to study, fetch it first and work from the PGN rather than from memory.
- **`platforms/fetch_user.py`**: a player's ratings, game counts and account details.
- **`platforms/convert_rating.py`**: one rating from another: between Lichess and Chess.com, between speeds, to Lichess puzzles, and the `--elo` to give `maia3` so that it plays like a given person, which isn't their rating. With `--me` it starts from all the user's saved ratings. Use it instead of a rule of thumb.
- **`platforms/player_games.py`**: a player's whole history: download it, statistics, list games by filter, copy one into `data/games/`. For a question about how someone plays that `stats` doesn't answer, `moves` gives every move as data (time spent, winning chances before and after...) to a short script of yours.
- **`platforms/lichess_analysis.py`**: Lichess's own analysis of a Lichess game, without a download. Only the user can request it, with one click on the game page.
- **`platforms/puzzles.py`**: Lichess puzzles by rating, theme or opening, or one from its link, with the solution. Don't show it, or the themes, to whoever is going to solve it. A puzzle's rating isn't on the scale of game ratings: `convert_rating.py` goes from one to the other.
- **`platforms/game_databases.py`**: collections of other people's games, of every level and variant, to search with `toolkit.py`. For what the explorer can't answer, because it only knows exact positions: model games for a structure or a plan, what really happens at a rating (does this advice hold there?), positions for exercises. **Ask the user before a download, with its size**, except for `classics`, which are small.

Engine:
- **`engine/analyze_game.py`**: every move of a game, with Lichess's judgments and best lines. The flagged moves are where to start: no mark doesn't mean that nothing happened.
- **`engine/eval_position.py`**: the best lines in a position, the eval of particular moves or lines, or what people of a rating would play in it (`--engine maia3 --elo 1500`).
- **`engine/eval_many.py`**: the same about many positions, from hundreds to a whole history, as data, for questions across games.
- **`engine/engine_server.py`**: keeps one engine running, for a burst of calls on related positions.

They have no default engine: say which with `--engine`. Choose by what you want to know, and use one, several or none as the moment asks:
- `stockfish`: the strongest, and the one Lichess analyzes with, so the evals can be compared. For the best moves and lines, and for checking a move or a claim before you teach it, also when it comes from one of the rest.
- `maia3`: what players of a given rating would play, mistakes included, with the chance of each move. It doesn't look ahead, so it isn't for judging moves. `convert_rating.py` says which rating to give it for a given person. Those chances can answer many questions, about coaching or anything else. **These are only examples, not a full list**, so think of what else they could tell:
  - how intuitive a move is, and from which level (it takes several ratings at once);
  - which mistakes are normal at a level, and which good moves are hard to find there;
  - a position whose best move most people of a level would find, or hardly anyone;
  - whether someone finds the only good move as often as others of their level, over hundreds of such positions;
  - openings where the opponent's good replies are hard to find;
  - an opponent of any level, or what an advantage is worth in practice.
- `lc0` (Leela): known for positional play and long-term plans. For the user who prefers it, or as a second opinion.

Position facts, openings and endgames:
- **`position/inspect_position.py`**: counts and lists from the rules, no engine: safe to quote, but it doesn't look for tactics or plans, or judge what it lists.
- **`position/explorer.py`**: what masters or Lichess players play in a position, and where a game left the book. The Lichess players' database needs a token (`lichess_login.py`).
- **`position/tablebase.py`**: exact result and best moves with 7 or fewer pieces, and for many positions with 8.

Your own scripts:
- **`scripting/toolkit.py`**: a Python module for scripts of your own, or for a quick question (`-c`): searches every game here for a position ("have I been here before?") or a pattern of pieces or moves (other games where a lesson came up), and edits PGNs. Use it for whatever no other tool answers, instead of working out moves in your head or starting a script from nothing.
- **`scripting/cqli.py`**: optional, for what `toolkit.py` is too slow for: what *could* have been played (such as mates in one that nobody saw), and hundreds of thousands of games. **Never install it without asking the user.**

Showing and recording:
- **`coaching/links.py`**: links to a move in the game, or to a position or line on the analysis board. Use them for every move you mention.
- **`coaching/render_board.py`**: diagrams, as a picture, as text or as an HTML sheet with several ("Showing a position", above).
- **`coaching/live_board.py`**: a board in the user's browser that you both control, for going over moves together. How to pace it: `references/coach/PRACTICE.md`, "Teaching on the live board". Only when you run on the user's own computer.
- **`coaching/lessons.py`**: adds games and lessons to `data/knowledge/lessons.md` and keeps its counts. What goes in: `references/coach/REVIEW.md`, "Remembering lessons".

Setup, all optional except the folders and having an engine:
- **`setup/folders.py`**: where `data/` and `.cache/` are, and the facts to choose them by. When and how: "Where the files are".
- **`setup/install_engine.py`**: installs the engines above. **Never without asking the user, with the size** that `--list` shows, except Stockfish on a clearly temporary machine ("What this person needs now"). If the one you need isn't there, offer to install it rather than judging a position yourself.
- **`setup/install_syzygy.py`**: endgame tables for the engines that can read them. **Never without asking the user.**
- **`setup/lichess_login.py`**: gets a Lichess token by logging in from the browser, for the Lichess players' database and private studies. The user chooses: this, or a token they create and give you.
- **`setup/benchmark_engine.py`**: measures every engine here, and the engine tools then take the best settings from it by themselves.
- **`setup/check_network.py`**: which domains are blocked (see "Network access").

## Reporting problems and contributing

When a tool crashes or gives a wrong result, these docs turn out to be wrong, or the user is unhappy with the coaching, help them with it first. Then tell them once that they can report it at https://github.com/alvaro-cuesta/chess-study-skill/issues, and offer to write the report. If you fixed the skill itself, offer to send the fix as a pull request too. Skip this if the user is the skill's own maintainer.

Before writing either, read https://github.com/alvaro-cuesta/chess-study-skill/blob/main/CONTRIBUTING.md: it says what to include. The skill's version is `metadata.version` at the top of this file, if it's there.

Both are public. Leave out usernames, game links, personal notes and the conversation unless the user wants them in, and tokens always. Show them the whole text, and never post anything without asking.
