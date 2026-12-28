---
name: chess-study
description: Toolkit for studying chess games and coaching. Use when the user shares a Lichess or Chess.com game link, game id or username, wants to download, review, or study a chess game, Lichess study, or broadcast, wants to learn from their games or improve, asks about a position, wants to see a chess position or diagram, or wants to go over moves on an interactive board. Provides scripts that fetch games (and get Lichess server analysis for them), player profiles and whole game histories (with stats on results, openings and time trouble), analyze games and positions with local chess engines, list the facts of a position, query the opening explorer and endgame tablebase, render positions as SVG, PNG, or HTML analysis sheets, and share a live board with the user in their browser; plus a coaching guide for level-appropriate game reviews.
license: GPL-3.0-or-later
compatibility: Needs Python 3.10+ and python-chess. Engine analysis needs a chess engine (an installer script is included). PNG output needs cairosvg or Chrome/Edge. Needs network access to Lichess and Chess.com for games, openings and endgames, and to GitHub, PyPI and a few other sites for installing.
---

# Chess study toolkit

A set of small, composable command-line tools for working with chess games. All scripts live in the folders of `scripts/`, next to this file ("Tools" says which is where; elsewhere they are named without the folder), and need Python 3.10+. `fetch_game.py`, `fetch_user.py`, `player_games.py`, `lichess_login.py`, `install_engine.py` and `check_network.py` use only the standard library (`player_games.py moves` needs python-chess, and `stats` leaves out the endgames and winning chances without it). The rest need python-chess (`python -m pip install --user chess`), and the engine tools need a chess engine (`install_engine.py`). What is in `scripts/support/` is used by the tools, not run by hand.

The tools keep their files in two folders under the current working directory: `data/` is the user's (games, knowledge, players) and worth keeping, and `.cache/` is what the tools can get again (engines, the live board's state, the Lichess token). If the user wants to back up their data or take it elsewhere, it's `data/`: never include `.cache/`, because of the token.

Position-based tools (`eval_position`, `inspect_position`, `links`, `tablebase`, `explorer`, `render_board`) share the same way of choosing a position: `--fen FEN`, or a PGN file plus `--at` (`start`, `end`, `12w` / `12.` = after White's 12th move, `12b` / `12...` = after Black's 12th, or a ply number). `--line "Qh5 g6"` plays moves from there first, to look at a hypothetical position; `pass` in a line passes the turn, which shows what the opponent threatens (`eval_position.py --at 21w --line pass`).

## Coaching: `coach/`

When the user wants to learn rather than just see (review a game of theirs, "what did I do wrong", "why is this move bad", patterns across their games, opening or opponent prep), read `coach/COACH.md` and follow it. It covers working out whose moves to focus on (or asking), choosing between full explanations and pointers to explore (or asking), pitching explanations to the user's level, picking and explaining key moments, links for every move discussed, naming themes and the Lichess puzzles that train them, and recording lessons and how often they're missed.

## Network access

The tools talk to these domains. Sandboxes such as Claude's code execution only reach domains the user has allowed, so a feature can fail just because its domain isn't on the list:

| Feature | Domains |
|---|---|
| Lichess games, studies, broadcasts, players, histories, server analysis, cloud evals | `lichess.org` |
| Opening explorer | `explorer.lichess.org` |
| Endgame tablebase, and downloading endgame tables (optional) | `tablebase.lichess.org` |
| Chess.com games, players, histories | `www.chess.com`, `api.chess.com` |
| Installing the `stockfish` engine | `api.github.com`, `github.com`, `release-assets.githubusercontent.com` |
| Installing the `maia3` engine | `github.com`, `codeload.github.com`, `huggingface.co`, `us.aws.cdn.hf.co`, `download.pytorch.org`, `pypi.org`, `files.pythonhosted.org` |
| Installing the `lc0` engine | `api.github.com`, `github.com`, `release-assets.githubusercontent.com`, `storage.lczero.org`, `raw.githubusercontent.com` |
| Installing python-chess, if missing | `pypi.org`, `files.pythonhosted.org` |

- When a tool fails with a network error or a "blocked" message (they mention `check_network.py`), run `python scripts/setup/check_network.py`. It probes every domain and prints which features are blocked and the exact domains to allow. `--only explorer,tablebase` checks just some features. In a sandboxed environment, running it once at the start of a session avoids surprises.
- Then tell the user which domains to add and what each one unlocks, and that they're added in their environment's network allowlist (in Claude apps, the code execution settings). Ask them to tell you when it's done, and re-run the check.
- Don't work around a block: no mirrors, other hosts or proxies. Carry on with what works (e.g. local engine analysis without the explorer) and say what is missing.

## How to study a game

1. Fetch it into its folder: `fetch_game.py --into data/games <link>`.
   - **Lichess game without server analysis** (`meta.json` has `"has_evals": false`): by default, get Lichess's analysis too. Run `lichess_analysis.py <folder> --open --wait --into data/games` in the background, and tell the user that a browser tab is open and they need to click "Request a computer analysis" (Lichess doesn't let API tokens request it). Carry on with the next steps meanwhile. When it finishes, `source.pgn` has Lichess's evals; use them as a second opinion next to the local engine. Skip this if the user says not to bother.
   - Chess.com games: no Lichess analysis unless the user explicitly asks to import the game.
2. If `install_syzygy.py --status` says `missing`, ask the user whether to download the endgame tables first (see `install_syzygy.py`). Then run `analyze_game.py` on `source.pgn` (`--side me` if it's the user's game) with `--verify` and the engine you choose (usually `--engine stockfish`, so that its marks compare with Lichess's), in the background (it takes a few minutes), and save the annotated PGN and JSON in `data/games/<id>/engine/`. Judge moves by the verified report.
3. The flagged moves are where to start, not the full list: go through the game yourself too. For each critical moment, find out *why* before saying anything. Look at the position and form your own explanation first, then test it (`coach/COACH.md`, "Think first, then check"): `inspect_position.py` for the facts, `eval_position.py` for the candidate moves and lines you want to talk about, `explorer.py --deviation` for the opening, and `tablebase.py` for endgames with 8 or fewer pieces. When no short tactic explains a moment, don't stop at "it's a long engine line": decide whether it is positional or engine-deep, and for a positional one work out the plan (`coach/COACH.md`, "Positional moments").
4. Show the moments with `render_board.py` (an HTML sheet for the user, PNGs for yourself). When you mention a move in text, add its links from `links.py`.

For a review aimed at the user's improvement, follow `coach/COACH.md` instead of stopping here.

Never state an evaluation, a best move, or a tactic you have not checked with these tools. Engine output says *what*; working out *why* is your job, and the tools check it. **No tool here looks for tactics or plans.** If you haven't looked, nobody has.

Run them with the path relative to this skill's directory, e.g. `python <skill-dir>/scripts/platforms/fetch_game.py ...`.

## Save as you go

A session can stop at any message, and the next one starts without this conversation. So don't keep things for the end: write each one down in the same turn you learn it, in the folder it belongs to (the next three sections):

- `data/games/<id>/`: conclusions about the game, checked lines and evals worth keeping, what the user was thinking, and what is still open (a moment half discussed, a topic they want to come back to). `review/review.md` for a review, `notes.md` for anything else.
- `data/knowledge/`: anything lasting about the user.
- `data/players/<site>-<username>/notes.md`: what a game shows about a player.

Correct a note when the discussion changes it. Leave out the answer to an exercise the user hasn't solved yet: they may read the file. When you pick up a game again, read its notes first and carry on from what is open.

## Global knowledge: `data/knowledge/`

`data/knowledge/`, under the current working directory, holds what you learn about the user that isn't tied to one game and is worth reusing in later sessions. Read it at the start of any chess-study work. Update it whenever the user tells you something lasting, or you notice a pattern across games.

- **`data/knowledge/profile.json`** says who the user is, and nothing more:
  ```json
  {"accounts": {"lichess": "<username>", "chesscom": "<username>"}, "updated": "YYYY-MM-DD"}
  ```
  Everything about those accounts (ratings, game history) lives in `data/players/`, like any other player's. `fetch_user.py <accounts> --set-me` writes it. Never guess a username; ask for it. Tools use the accounts to tell which side the user played (`--side me`, `--me`) and to show the user's games from their side.
- **`data/knowledge/machine.json`** (optional) holds what `benchmark_engine.py` measured on this computer. The engine tools read it by themselves; don't edit it by hand.
- **Markdown files for everything else**, one topic per file: `lessons.md` (rules for the board drawn from reviewed games, each with the games where it was missed or applied; a lesson missed in several games is a weakness; format in `coach/COACH.md`; edit it with `lessons.py`), `strengths.md`, `preferences.md` (how they like to be coached and to work: style, format, language; never what they struggle with or are good at, which goes in `lessons.md` and `strengths.md`).
- Keep entries short and dated. Correct or remove facts that turn out to be wrong rather than piling up contradictions.
- Record what the user says about themselves in their own terms. Don't add degree or ranking they didn't give ("the most", "especially", "often").

## Players: `data/players/<site>-<username>/`

One folder per account (username lowercased), the user's own accounts included, so other players (opponents, players to learn from) can be studied the same way:

- `profile.json`: account info and ratings, written by `fetch_user.py`. Ratings from different sites aren't on the same scale, and a rating with few games says little.
- `games/YYYY-MM.pgn`, `games.jsonl`, `history.json`: the game history and its index, written by `player_games.py sync`.
- `notes.md`: your own notes about that player (style, repertoire, recurring mistakes), short and dated, linking to `data/games/<id>/` folders as evidence. For the user, put lasting conclusions in `data/knowledge/` too.

## Where output goes: `data/games/<id>/`

Everything produced while working on a game goes in `data/games/<id>/` under the current working directory: downloads, renders, annotated or modified PGNs, notes, analysis. Never write game material anywhere else.

- **Getting the folder:** `fetch_game.py --into data/games <link-or-id>` downloads the game, creates the folder and prints its path.
- **Game ids** record the site and the input type, and `fetch_game.py` assigns them: `lichess-game-<id>`, `lichess-study-<study>[-<chapter>]`, `lichess-broadcast-<round>[-<game>]`, `chesscom-live-<id>`, `chesscom-daily-<id>`. Lichess's 12-character player links and `/black` links map to the same 8-character game.
- **Inputs that aren't site links:**
  - A local PGN whose `Site` header is a Lichess or Chess.com game: fetch that URL with `--into` and use its folder.
  - Any other PGN: `pgn-<file-stem>-<sha1(content)[:10]>`.
  - A bare position: `position-<sha1(fen)[:10]>`.
- **Fixed files:**
  - `source.pgn` is the game exactly as downloaded. Don't edit it. `--into` overwrites it on every re-fetch.
  - `meta.json` holds the id, canonical URL, the inputs used, the fetch time, and the board `orientation`: black if the link asked for Black's view or the user played Black (or, for games extracted from a history, that player's color). `render_board.py` uses it by default for PGNs in the folder.
  - `board.pgn`, `board-2.pgn`...: what was added on the live board, and `what-if.pgn`...: positions with pieces changed there. `live_board.py` writes them; open one with it to carry on.
- **Your own files:** name them by content, e.g. `annotated.pgn`, `notes.md`, `renders/23b-fork.png`.
- **Subthreads:** when a line of inquiry deserves its own space (an opening investigation, a critical moment), make a subfolder with a short descriptive slug, e.g. `data/games/<id>/opening-b5-push/`, and keep that thread's specs, renders and notes there. A sheet of the game's key moments goes in `data/games/<id>/review/`. A spec's `pgn` path is relative to the spec, so use `"../source.pgn"`.

## Tools

**Run a tool's `--help` before you first use it in a session.** It is the tool's full documentation: options, examples, what the output means and what it leaves out. The lines below only say which tool to reach for and what you must know before running it. Read several at once: `for t in coaching/links engine/eval_position; do python scripts/$t.py --help; done`. `player_games.py`, `lessons.py` and `engine_server.py` have subcommands, whose options are in their own help (`lessons.py add --help`).

Getting games and players:
- **`platforms/fetch_game.py`**: download a Lichess or Chess.com game, study or broadcast as PGN, from a link or id. When the user gives a game to study, fetch it first and work from the PGN rather than from memory.
- **`platforms/fetch_user.py`**: a player's ratings, game counts and account details.
- **`platforms/player_games.py`**: a player's whole history: download it, statistics (openings, types of endgame, how games end, time trouble), list games by filter, copy one into `data/games/`. `moves` gives every move as data (time spent, clock, piece, winning chances before and after), for a question about how someone plays that `stats` doesn't answer: write a short script that asks it.
- **`platforms/lichess_analysis.py`**: Lichess's own analysis of a Lichess game. Only the user can request it, with one click on the game page.

Engine:
- **`engine/analyze_game.py`**: every move of a game, with Lichess's judgments and best lines. Flagged moves are a starting list: no mark means no big drop in win% at this depth, not that nothing happened. `--verify` re-searches the flagged ones deeper.
- **`engine/eval_position.py`**: the best lines in a position, the eval of particular moves or lines, and two candidates compared with the same follow-up. Its default search is no deeper than `analyze_game.py`'s, so it isn't a second opinion on it. With `--engine maia3 --elo 1500` it says what people of that rating would play.
- **`engine/eval_many.py`**: any engine's answer about many positions, from hundreds to a whole history, as data. For questions across games: pick moves from `player_games.py moves --positions` with a short script, ask, and count the answers with another. Much faster than one call per position.
- **`engine/engine_server.py`**: keeps one engine running, for a burst of calls on related positions.

The tools that use an engine have no default one: say which with `--engine`. Choose by what you want to know, and use one, several or none as the moment asks. Their strengths are mainly what their authors or users say, with only small trials of our own:
- `stockfish` is the strongest, and the one Lichess analyzes with, so the evals can be compared. It's usually the one for the best moves and lines, and for checking a move or a claim before you teach it, also when it comes from one of the rest.
- `maia3` predicts what players of a given rating would play, with the chance of each move, mistakes included: which mistakes are normal at the user's level, or an opponent for them. It doesn't look ahead, so it isn't for judging moves.
- `lc0` (Leela) learned by playing itself, and is known for positional play and long-term plans. For the user who prefers it, or as a second opinion, but don't count on it for plans that Stockfish misses: on 37 balanced, quiet positions, its move was always among Stockfish's top five (`--multipv 5`). It works without a graphics card, only slower. With an NVIDIA one, on Windows, offer its `nvidia` build.

An engine can have several builds and networks installed side by side: `install_engine.py --list` shows them, and every engine tool takes `--build` and `--net` to choose. Without `--build` they use the faster one here, if both were benchmarked, and otherwise `nvidia` for Leela and `cpu` for Maia. Without `--net`, the first installed network in that list. The answer says which. Maia's `nvidia` build is a download of several GB, so offer it only for thousands of positions at once (`eval_many.py`): for one, the CPU answers in about a second or less.

**Leela's `nvidia` build uses the graphics card and `stockfish` the CPU, so ask both at the same time**, with two calls in parallel: they hardly slow each other down. Everything else shares the CPU, `--build cpu` included, and two `nvidia` builds would share the card: run those one after the other, or each sees less in the same time.

Position facts, openings and endgames:
- **`position/inspect_position.py`**: counts and lists from the rules, no engine: safe to quote, but it doesn't look for tactics or plans, or judge what it lists.
- **`position/explorer.py`**: what masters or Lichess players play in a position, and where a game left the book. The Lichess database needs a token: if there is none, tell the user how to get one (`lichess_login.py`) instead of skipping it.
- **`position/tablebase.py`**: exact result and best moves with 7 or fewer pieces, and for many positions with 8.

Showing and recording:
- **`coaching/links.py`**: links to a move in the game, or to a position or line on the analysis board. Use them for every move you mention.
- **`coaching/render_board.py`**: diagrams: PNG to look at yourself, HTML sheet for the user. Can also show the players, their clocks, the moves so far and an evaluation bar around the board.
- **`coaching/live_board.py`**: a board in the user's browser that you both control, for going over moves together: positions, side lines, what-ifs (take a piece off, pass), notes, arrows, signs, icons, pauses, a button to say "got it", and their questions. How to pace it: `coach/COACH.md`, "Teaching on the live board". Only when you run on the user's own computer.
- **`coaching/lessons.py`**: adds games and lessons to `data/knowledge/lessons.md` and keeps its counts. What goes in: `coach/COACH.md`, "Remembering lessons".

Setup, all optional except having an engine:
- **`setup/install_engine.py`**: installs the engines above. **Never without asking the user, with the size** that `--list` shows. If the one you need isn't there, offer to install it rather than judging a position yourself.
- **`setup/install_syzygy.py`**: endgame tables for the engines that can read them. **Never download them without asking the user.** Before the first engine use in a session run `--status`; if it says `missing`, ask.
- **`setup/lichess_login.py`**: gets a Lichess token by logging in from the browser, for the Lichess opening database and private studies. The user chooses: this, or a token they create and give you.
- **`setup/benchmark_engine.py`**: measures every engine, build and network here. The engine tools then take their defaults from it by themselves: threads, how many positions at once, the faster build. Without it they use sensible ones. On a computer that is used again and again, offer the user `--missing` after installing an engine, with the time it takes; if they don't want it, `--decline`, and `--show` will say so. Never on a temporary machine, where the results are lost.
- **`setup/check_network.py`**: which domains are blocked (see "Network access").

## Reporting problems and contributing

When a tool crashes or gives a wrong result, these docs turn out to be wrong, or the user is unhappy with the coaching, help them with it first. Then tell them once that they can report it at https://github.com/alvaro-cuesta/chess-study-skill/issues, and offer to write the report. If you fixed the skill itself, offer to send the fix as a pull request too. Skip this if the user is the skill's own maintainer.

Before writing either, read https://github.com/alvaro-cuesta/chess-study-skill/blob/main/CONTRIBUTING.md: it says what to include. The skill's version is `metadata.version` at the top of this file, if it's there.

Both are public. Leave out usernames, game links, personal notes and the conversation unless the user wants them in, and tokens always. Show them the whole text, and never post anything without asking.
