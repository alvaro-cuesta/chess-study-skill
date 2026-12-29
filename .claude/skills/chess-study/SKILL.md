---
name: chess-study
description: Study chess and coach the user. Review games, find what to improve, analyze positions with engines, look up openings and endgames, get stats from or search whole game histories, and show diagrams or a live board. Use whenever the user wants to go over, download or discuss a chess game (even before sharing it), asks about a chess position, opening, endgame or player, wants to improve at chess, or shares a Lichess or Chess.com link, game ID or username, a PGN or a FEN. Even for quick questions about how to play, use it instead of answering from memory.
license: GPL-3.0-or-later
compatibility: Needs Python 3.11+. Engine analysis needs a chess engine (an installer script is included). PNG output needs cairosvg or Chrome/Edge. Needs network access to Lichess and Chess.com for games, openings and endgames, and to GitHub, PyPI and a few other sites for installing.
---

# Chess study toolkit

A set of small, composable command-line tools for working with chess games. All scripts live in the folders of `scripts/`, next to this file ("Tools" says which is where; elsewhere they are named without the folder), and need Python 3.11+ and no other packages: python-chess comes with them, in `scripts/vendor/`. The engine tools need a chess engine (`install_engine.py`). What is in `scripts/support/` is used by the tools, not run by hand.

The tools keep their files in two folders, which these docs call `data/` and `.cache/` wherever they are ("Where the files are"): `data/` is the user's (games, knowledge, players) and worth keeping, and `.cache/` is what the tools can get again (engines, what was measured on this computer, the live board's state). If the user wants to back up their data or take it elsewhere, it's `data/`: never include `.cache/`, because the Lichess token may be in it.

Position-based tools (`eval_position`, `inspect_position`, `links`, `tablebase`, `explorer`, `render_board`) share the same way of choosing a position: `--fen FEN`, or a PGN file plus `--at` (`start`, `end`, `12w` / `12.` = after White's 12th move, `12b` / `12...` = after Black's 12th, or a ply number). `--line "Qh5 g6"` plays moves from there first, to look at a hypothetical position; `pass` in a line passes the turn, which shows what the opponent threatens (`eval_position.py --at 21w --line pass`).

**Never draw or track a position in your head.** Take it from a tool every time, also after each move when you play with the user: `render_board.py` without `-o` prints the board and its FEN as text, and `--line` plays the moves first. A board worked out by hand looks right even when a pawn is missing, and everything said about it is then wrong too.

## Guides

This file is for every session. These are for particular ones: when one applies, read it and follow it.

- **`SETUP.md`**, setting up: when the user wants to set up, install or change something. It isn't needed to start ("What this person needs now").
- **`COACH.md`**, coaching: when the user wants to learn rather than just see (review a game of theirs, "what did I do wrong", "why is this move bad", patterns across their games, opening or opponent prep). It covers working out whose moves to focus on (or asking), choosing between full explanations and pointers to explore (or asking), pitching explanations to the user's level, picking and explaining key moments, links for every move discussed, naming themes and the Lichess puzzles that train them, and recording lessons and how often they're missed.
- **`THEMING.md`**, the look of the diagrams and the live board: when the user wants other colors, pieces, a font, or a board like one in a screenshot.

## Where the files are

Run `folders.py` at the start of a session that uses their files or saves something: it says where `data/` and `.cache/` are. Use those real paths wherever these docs or a tool's help say `data/...`, both in commands and in the files you write yourself.

If it says that nothing is settled, the tools can still answer, but the ones that save something stop. Settle it when you first need to save, by weighing what it reports. These are cases, not rules:

- **A computer they will use again:** the proposed folders are good if they can be written and the drive has space to spare after what this person may end up installing: from 100 MB for one engine to about 8 GB for everything, nearly all of it in the cache. Use them (`--save`). If the space is tight, or another drive is clearly better, ask before you download anything large. Their chess is small, so that doesn't have to hold up the answer: the two can be on different drives, and `--save --cache` changes the cache later.
- **A sandbox that doesn't let you write there:** ask for access to them, and to the settings file, if your environment has a way. If it doesn't, and the current folder is one for their chess or an empty one they made for this, use it (`--here`), and tell them to start you there each time. If it has something else in it, such as a project from work, ask.
- **Clearly temporary, such as a chat app's machine:** `--here`, run from the home folder or wherever you work, never from the skill's, and don't trouble them with folders. But their files are lost with it. So once there are new notes worth keeping, tell them so in a sentence and ask whether they want a ZIP of `data/`, to upload at the start of their next chat. Whether to have one is their choice: make it only when they say yes to that. If they don't answer, or ask you to remember something, that isn't a yes, so carry on with the chess. Don't ask for a ZIP from before: whoever has one knows. Only if they count on something from another chat ("like last time"), explain that you can't see it, and that they can upload the ZIP if they have one. Then unpack it so that its `data/` is the one in use, and read the notes.
- **If you can't tell,** treat it as one they will use again, and say what you assumed: notes lost by a wrong guess can't be recovered.

When you settle it, tell them where their chess is, except on a clearly temporary machine. If its path is in OneDrive, say that it's synced: a good backup, but the notes are personal. If they say that they have used this before and there is nothing here, look for their folder with them before starting an empty one.

On a computer they will use again, if it's settled only by what is in the current folder, their chess is found there and nowhere else. Carry on with it, and offer once, after you have helped them, to have it found from any folder: `--save --data data --cache .cache`, run from there, or the proposed folders. If they don't want to, note it in `data/knowledge/preferences.md`.

If there is chess in two places, the current folder and the one in the settings, the tools that use it stop and show both. Don't choose for them, not even to answer quickly: ask which one is theirs. The answer is remembered, and `folders.py --help` says how to give it and how to combine the two.

**Git:** a repository is a good place for `data/`: it gives them history, a backup and a way to take it to another computer. If it's in one of its own or one for their chess, there is nothing to say. Say it once, before the first notes are saved, if it would go into a repository of something else, such as a project from work, or into a public one: it has notes about them and the people they play. If they want a backup or to use another computer, suggest a private one. Never commit or push it unless they ask. `folders.py` keeps the cache out of git by itself.

## What this person needs now

Someone with a question about chess wants an answer, not an interview. What helps them most depends on who is asking, what they asked and how, what is already here, and whether they will use this computer again. `folders.py` shows the signs of a temporary machine, so look at them before you offer a download, a benchmark or the live board. Think it through each time. What follows is how to weigh it, and the cases are examples, not rules: when they don't fit the person in front of you, do what helps that person. Only one thing is fixed: never install anything without asking.

**How much of a good answer can you give right now?** A lot is at hand without a download: the rules and the facts of a position, the evals and best moves of a game that Lichess has analyzed (`engine/lichess.json`), the opening explorer, the online tablebase.

- **All of it:** answer, and don't offer an engine out of habit. "Is this mate?", a known opening position and an endgame with few pieces are often like this.
- **Most of it:** give them that straight away, say what is missing, and ask whether they want it. For example, why they lost is clear when the evals collapse on one move, and an engine would only add which other moves worked.
- **Little of it, or something that could be wrong:** stop before you do the work. Say what you need and why, and ask. A weak answer costs them time, and a wrong one teaches them something false. For example, "what can I learn from this game?" when it has no evals: you can see how it ended, but not which moment decided it, and the last blunder may have come when the game was already lost. So a lesson from the end is little of the answer, however true it is. A choice between moves in a sharp position that no database knows is often like this too.

**What would fill the gap, and is it worth it to them?**

- Take what fits the question: Stockfish for the best move or for where a game turned, Maia for what players at their level do, endgame tables for an engine that has to judge endings. For a Lichess game without evals, Lichess's own analysis takes one click of theirs and no download, but it can't judge other moves or their own ideas. Say what it adds here, and its size.
- On a computer they will use again, a download also serves the next questions, so it can be worth offering for a small gain today. On a temporary machine, such as a chat app's, it's gone afterward, so it has to be worth it for this answer alone.
- If they will use this computer again and nothing was settled when you began (`folders.py`), they may want the whole setup rather than one thing at a time. Say once, in a sentence, after you have helped them, that you can set everything up.

**How long are they happy to wait?** Run anything slow in the background, and go on with them meanwhile.

- Questions about how they play need their history. All of it is best, and for most players it arrives in minutes. When it would keep them waiting (tens of thousands of games, or they want an answer now), you can get the latest games first, answer from those, and let the rest download in the background (`player_games.py --help`). Say which games an answer is based on.
- Stop and wait only when the question really needs every game, and tell them why.
- A new engine works without being measured, but on a computer they will use again, a few minutes of `benchmark_engine.py` make every later search get more done. It needs the computer to itself: next to other work it slows that down and measures wrong. So offer it when it doesn't stand between them and their answer, such as when you have answered or they are about to take a break, and run it in the background then. Before a long job, such as thousands of positions, it can be worth doing first. If they already said no to it (`--show` says so), leave it.

## Network access

Sandboxes such as Claude's code execution only reach domains the user has allowed, so a feature can fail just because its domain isn't on the list.

- When a tool fails with a network error or a "blocked" message (they mention `check_network.py`), run `python scripts/setup/check_network.py`. It probes every domain and prints which features are blocked and the exact domains to allow. `--only explorer,tablebase` checks just some features. In a sandboxed environment, running it once at the start of a session avoids surprises.
- Then tell the user which domains to add and what each one unlocks, and where they're allowed: the environment usually says so with the error. Ask them to tell you when it's done, and re-run the check.
- "Refused" is another case: the domain may be allowed already, so don't ask the user to allow it. Don't add repositories to the chat or change its settings to get around it either.
- Don't work around a block or a refusal: no mirrors, other hosts or proxies, and no engines from a package manager (`apt`, `pip`...), which has whatever version it has. Carry on with what works (e.g. local engine analysis without the explorer, or Lichess's analysis without an engine), and tell the user what failed and what is missing when it happens, not only if they ask.

## How to study a game

This is a whole study. A single question may need only part of it ("What this person needs now").

1. Fetch it into its folder: `fetch_game.py --save <link>`.
   - **Lichess game without server analysis** (`meta.json` has `"has_evals": false`): if there is no engine here yet, settle first with the user how to check the game ("What this person needs now"). Otherwise, by default, get Lichess's analysis too. Run `lichess_analysis.py <folder> --open --wait --save` in the background, and tell the user that a browser tab is open and they need to click "Request a computer analysis" (Lichess doesn't let API tokens request it). Carry on with the next steps meanwhile. When it finishes, `source.pgn` has Lichess's evals; use them as a second opinion next to the local engine. Skip this if the user says not to bother.
   - Chess.com games: no Lichess analysis unless the user explicitly asks to import the game.
2. Run `analyze_game.py` on `source.pgn` (`--side me` if it's the user's game) with `--verify` and the engine you choose (usually `--engine stockfish`, so that its marks compare with Lichess's), in the background (it takes a few minutes), and save the annotated PGN and JSON in `data/games/<id>/engine/`. Judge moves by the verified report.
3. The flagged moves are where to start, not the full list: go through the game yourself too. For each critical moment, find out *why* before saying anything. Look at the position and form your own explanation first, then test it (`COACH.md`, "Think first, then check"): `inspect_position.py` for the facts, `eval_position.py` for the candidate moves and lines you want to talk about, `explorer.py --deviation` for the opening, and `tablebase.py` for endgames with 8 or fewer pieces. When no short tactic explains a moment, don't stop at "it's a long engine line": decide whether it is positional or engine-deep, and for a positional one work out the plan (`COACH.md`, "Positional moments").
4. Show the moments with `render_board.py` (an HTML sheet for the user, PNGs for yourself). When you mention a move in text, add its links from `links.py`.

For a review aimed at the user's improvement, follow `COACH.md` instead of stopping here.

Never state an evaluation, a best move, or a tactic you have not checked with these tools. Engine output says *what*; working out *why* is your job, and the tools check it. **No tool here looks for tactics or plans.** If you haven't looked, nobody has.

Run them with the path relative to this skill's directory, e.g. `python <skill-dir>/scripts/platforms/fetch_game.py ...`.

## Save as you go

A session can stop at any message, and the next one starts without this conversation. So don't keep things for the end: write each one down in the same turn you learn it, in the folder it belongs to (the next three sections):

- `data/games/<id>/`: conclusions about the game, checked lines and evals worth keeping, what the user was thinking, and what is still open (a moment half discussed, a topic they want to come back to). `review/review.md` for a review, `notes.md` for anything else.
- `data/knowledge/`: anything lasting about the user.
- `data/players/<site>-<username>/notes.md`: what a game shows about a player.

Correct a note when the discussion changes it. Leave out the answer to an exercise the user hasn't solved yet: they may read the file. When you pick up a game again, read its notes first and carry on from what is open.

## Global knowledge: `data/knowledge/`

`data/knowledge/` holds what you learn about the user that isn't tied to one game and is worth reusing in later sessions. Read it at the start of any chess-study work. Update it whenever the user tells you something lasting, or you notice a pattern across games.

- **`data/knowledge/profile.json`** says who the user is, and nothing more:
  ```json
  {"accounts": {"lichess": "<username>", "chesscom": "<username>"}, "updated": "YYYY-MM-DD"}
  ```
  Everything about those accounts (ratings, game history) lives in `data/players/`, like any other player's. `fetch_user.py <accounts> --set-me` writes it. Never guess a username; ask for it. Tools use the accounts to tell which side the user played (`--side me`, `--me`) and to show the user's games from their side.
- **Markdown files for everything else**, one topic per file: `lessons.md` (rules for the board drawn from reviewed games, each with the games where it was missed or applied; a lesson missed in several games is a weakness; format in `COACH.md`; edit it with `lessons.py`), `strengths.md`, `preferences.md` (what they want from this, and how they like to be coached and to work: style, format, language; never what they struggle with or are good at, which goes in `lessons.md` and `strengths.md`).
- Keep entries short and dated. Correct or remove facts that turn out to be wrong rather than piling up contradictions.
- Record what the user says about themselves in their own terms. Don't add degree or ranking they didn't give ("the most", "especially", "often").

## Players: `data/players/<site>-<username>/`

One folder per account (username lowercased), the user's own accounts included, so other players (opponents, players to learn from) can be studied the same way:

- `profile.json`: account info and ratings, written by `fetch_user.py`. Ratings from different sites aren't on the same scale, and a rating with few games says little.
- `games/YYYY-MM.pgn`, `games.jsonl`, `history.json`: the game history and its index, written by `player_games.py sync`.
- `notes.md`: your own notes about that player (style, repertoire, recurring mistakes), short and dated, linking to `data/games/<id>/` folders as evidence. For the user, put lasting conclusions in `data/knowledge/` too.

## Where output goes: `data/games/<id>/`

Everything produced while working on a game goes in `data/games/<id>/`: downloads, renders, annotated or modified PGNs, notes, analysis. Never write game material anywhere else.

- **Getting the folder:** `fetch_game.py --save <link-or-id>` downloads the game, creates the folder and prints its path.
- **Game ids** record the site and the input type, and `fetch_game.py` assigns them: `lichess-game-<id>`, `lichess-study-<study>[-<chapter>]`, `lichess-broadcast-<round>[-<game>]`, `chesscom-live-<id>`, `chesscom-daily-<id>`. Lichess's 12-character player links and `/black` links map to the same 8-character game.
- **Inputs that aren't site links:**
  - A local PGN whose `Site` header is a Lichess or Chess.com game: fetch that URL with `--save` and use its folder.
  - Any other PGN: `pgn-<file-stem>-<sha1(content)[:10]>`.
  - A bare position: `position-<sha1(fen)[:10]>`.
- **Fixed files:**
  - `source.pgn` is the game exactly as downloaded. Don't edit it. `--save` overwrites it on every re-fetch.
  - `meta.json` holds the id, canonical URL, the inputs used, the fetch time, and the board `orientation`: black if the link asked for Black's view or the user played Black (or, for games extracted from a history, that player's color). `render_board.py` uses it by default for PGNs in the folder.
  - `engine/lichess.json`: Lichess's own best move for each mistake it marked, if it has analyzed the game. `fetch_game.py` and `lichess_analysis.py` write it.
  - `board.pgn`, `board-2.pgn`...: what was added on the live board, and `what-if.pgn`...: positions with pieces changed there. `live_board.py` writes them; open one with it to carry on.
- **Your own files:** name them by content, e.g. `annotated.pgn`, `notes.md`, `renders/23b-fork.png`.
- **Subthreads:** when a line of inquiry deserves its own space (an opening investigation, a critical moment), make a subfolder with a short descriptive slug, e.g. `data/games/<id>/opening-b5-push/`, and keep that thread's specs, renders and notes there. A sheet of the game's key moments goes in `data/games/<id>/review/`. A spec's `pgn` path is relative to the spec, so use `"../source.pgn"`.

## Tools

**Run a tool's `--help` before you first use it in a session.** It is the tool's full documentation: options, examples, what the output means and what it leaves out. The lines below only say which tool to reach for and what you must know before running it. Read several at once: `for t in coaching/links engine/eval_position; do python scripts/$t.py --help; done`. `player_games.py`, `lessons.py` and `engine_server.py` have subcommands, whose options are in their own help (`lessons.py add --help`).

Getting games and players:
- **`platforms/fetch_game.py`**: download a Lichess or Chess.com game, study or broadcast as PGN, from a link or id. When the user gives a game to study, fetch it first and work from the PGN rather than from memory.
- **`platforms/fetch_user.py`**: a player's ratings, game counts and account details.
- **`platforms/player_games.py`**: a player's whole history: download it, statistics (openings, types of endgame, how games end, time trouble), list games by filter, copy one into `data/games/`. `moves` gives every move as data (time spent, clock, piece, winning chances before and after), for a question about how someone plays that `stats` doesn't answer: write a short script that asks it.
- **`platforms/lichess_analysis.py`**: Lichess's own analysis of a Lichess game: evals, and its best move for each mistake. It takes no download, but only the user can request it, with one click on the game page.
- **`platforms/game_databases.py`**: collections of other people's games, to search with `toolkit.py`: tournament games of every level, online games (beginners' too, and Chess960 and other variants), correspondence, and a famous player's. For what the explorer can't answer, because it only knows exact positions: model games for a structure or a plan, the same idea where it works and where it doesn't, what really goes wrong at a rating, positions for exercises. **Ask the user before a download, with its size** (`--help`), except for `classics`, which are as small as a few games. What is here already is yours to search whenever it helps. Each one is sorted into groups (people or engines, ordinary chess or a variant): choose what fits the question.

Engine:
- **`engine/analyze_game.py`**: every move of a game, with Lichess's judgments and best lines. Flagged moves are a starting list: no mark means no big drop in win% at this depth, not that nothing happened. `--verify` re-searches the flagged ones deeper.
- **`engine/eval_position.py`**: the best lines in a position, the eval of particular moves or lines, and two candidates compared with the same follow-up. Its default search is no deeper than `analyze_game.py`'s, so it isn't a second opinion on it. With `--engine maia3 --elo 1500` it says what people of that rating would play.
- **`engine/eval_many.py`**: any engine's answer about many positions, from hundreds to a whole history, as data. For questions across games: pick moves from `player_games.py moves --positions` with a short script, ask, and count the answers with another. Much faster than one call per position.
- **`engine/engine_server.py`**: keeps one engine running, for a burst of calls on related positions.

The tools that use an engine have no default one: say which with `--engine`. Choose by what you want to know, and use one, several or none as the moment asks. Their strengths are mainly what their authors or users say, with only small trials of our own:
- `stockfish` is the strongest, and the one Lichess analyzes with, so the evals can be compared. It's usually the one for the best moves and lines, and for checking a move or a claim before you teach it, also when it comes from one of the rest.
- `maia3` predicts what players of a given rating would play, with the chance of each move, mistakes included: which mistakes are normal at the user's level, or an opponent for them. It doesn't look ahead, so it isn't for judging moves.
- `lc0` (Leela) learned by playing itself, and is known for positional play and long-term plans. For the user who prefers it, or as a second opinion, but don't count on it for plans that Stockfish misses: on 37 balanced, quiet positions, its move was always among Stockfish's top five (`--multipv 5`).

An engine can have several builds and networks installed side by side: `install_engine.py --list` shows them, and every engine tool takes `--build` and `--net` to choose. Without `--build` they use the faster one here, if both were benchmarked, and otherwise `nvidia` for Leela and `cpu` for Maia. Without `--net`, the first installed network in that list. The answer says which.

**Leela's `nvidia` build uses the graphics card and `stockfish` the CPU, so ask both at the same time**, with two calls in parallel: they hardly slow each other down. Everything else shares the CPU, `--build cpu` included, and two `nvidia` builds would share the card: run those one after the other, or each sees less in the same time.

Position facts, openings and endgames:
- **`position/inspect_position.py`**: counts and lists from the rules, no engine: safe to quote, but it doesn't look for tactics or plans, or judge what it lists.
- **`position/explorer.py`**: what masters or Lichess players play in a position, and where a game left the book. The Lichess database needs a token: if there is none, tell the user how to get one (`lichess_login.py`) instead of skipping it.
- **`position/tablebase.py`**: exact result and best moves with 7 or fewer pieces, and for many positions with 8.

Your own scripts:
- **`scripting/toolkit.py`**: a Python module for scripts of your own (or for a quick question, with `-c`): every game here with its positions (and those of `game_databases.py`), searches for a position by any order of moves ("have I been here before?") or for a pattern of pieces or moves (other games where a lesson came up), python-chess, and edits to PGNs. Use it for whatever no other tool answers, instead of working out moves in your head or starting a script from nothing. A pattern only finds what it describes, so tell the user what you searched for.
- **`scripting/cqli.py`**: optional: searches with CQLi, a fast program with a language of its own. `toolkit.py` is the normal way; this is for what *could* have been played (such as mates in one that nobody saw) and for hundreds of thousands of games. **Never install it without asking the user.** Read its guide for LLMs before writing a search (`--help` has the link), and don't believe "0 matches" until the search has found a game that it must find.

Showing and recording:
- **`coaching/links.py`**: links to a move in the game, or to a position or line on the analysis board. Use them for every move you mention.
- **`coaching/render_board.py`**: diagrams: text for the chat, PNG to look at yourself, HTML sheet for the user. Can also show the players, their clocks, the moves so far and an evaluation bar around the board.
- **`coaching/live_board.py`**: a board in the user's browser that you both control, for going over moves together: positions, side lines, what-ifs (take a piece off, pass), notes, arrows, signs, icons, pauses, a button to say "got it", and their questions. How to pace it: `COACH.md`, "Teaching on the live board". Only when you run on the user's own computer.
- **`coaching/lessons.py`**: adds games and lessons to `data/knowledge/lessons.md` and keeps its counts. What goes in: `COACH.md`, "Remembering lessons".

Setup, all optional except the folders and having an engine:
- **`setup/folders.py`**: where `data/` and `.cache/` are, and the facts to choose them by: free space, what can be written, signs of a temporary machine. When and how: "Where the files are".
- **`setup/install_engine.py`**: installs the engines above. **Never without asking the user, with the size** that `--list` shows. If the one you need isn't there, offer to install it rather than judging a position yourself.
- **`setup/install_syzygy.py`**: endgame tables for the engines that can read them. **Never without asking the user.**
- **`setup/lichess_login.py`**: gets a Lichess token by logging in from the browser, for the Lichess opening database and private studies. The user chooses: this, or a token they create and give you.
- **`setup/benchmark_engine.py`**: measures every engine, build and network here. The engine tools then take their defaults from it by themselves (`.cache/machine.json`): threads, how many positions at once, the faster build. Without it they use sensible ones.
- **`setup/check_network.py`**: which domains are blocked (see "Network access").

## Reporting problems and contributing

When a tool crashes or gives a wrong result, these docs turn out to be wrong, or the user is unhappy with the coaching, help them with it first. Then tell them once that they can report it at https://github.com/alvaro-cuesta/chess-study-skill/issues, and offer to write the report. If you fixed the skill itself, offer to send the fix as a pull request too. Skip this if the user is the skill's own maintainer.

Before writing either, read https://github.com/alvaro-cuesta/chess-study-skill/blob/main/CONTRIBUTING.md: it says what to include. The skill's version is `metadata.version` at the top of this file, if it's there.

Both are public. Leave out usernames, game links, personal notes and the conversation unless the user wants them in, and tokens always. Show them the whole text, and never post anything without asking.
