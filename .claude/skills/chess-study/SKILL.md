---
name: chess-study
description: Toolkit for studying chess games and coaching. Use when the user shares a Lichess or Chess.com game link, game id or username, wants to download, review, or study a chess game, Lichess study, or broadcast, wants to learn from their games or improve, asks about a position, or wants to see a chess position or diagram. Provides scripts that fetch games (and get Lichess server analysis for them), player profiles and whole game histories (with stats on results, openings and time trouble), analyse games and positions with a local Stockfish, list a position's tactical facts and name tactical motifs, query the opening explorer and endgame tablebase, and render positions as SVG, PNG, or HTML analysis sheets; plus a coaching guide for level-appropriate game reviews.
---

# Chess study toolkit

A set of small, composable command-line tools for working with chess games.
All scripts live in `scripts/` next to this file and need Python 3.10+.
`fetch_game.py`, `fetch_user.py`, `player_games.py`, `install_stockfish.py` and
`check_network.py` use only the standard library. The rest need python-chess (`python -m pip install --user chess`), and the
engine tools need Stockfish (`install_stockfish.py`). `chesskit.py` is a shared
module, not a tool.

Position-based tools (`eval_position`, `inspect_position`, `motifs`, `links`, `tablebase`,
`explorer`, `render_board`) share the same way of choosing a position: `--fen FEN`, or a PGN file
plus `--at` (`start`, `end`, `12w` / `12.` = after White's 12th move, `12b` / `12...`
= after Black's 12th, or a ply number). `--line "Qh5 g6"` plays moves from there first,
to look at a hypothetical position; `pass` in a line passes the turn, which shows what the
opponent threatens (`eval_position.py --at 21w --line pass`).

## Coaching: `coach/`

When the user wants to learn rather than just see (review a game of theirs, "what did I
do wrong", "why is this move bad", patterns across their games, opening or opponent prep),
read `coach/COACH.md` and follow it. It covers working out whose moves to focus on (or
asking), choosing between full explanations and pointers to explore (or asking),
pitching explanations to the user's level, picking and explaining key moments, links for
every move discussed, and recording lessons and how often they're missed.
`coach/themes.md` lists the themes to name, how to detect each, and the Lichess puzzle
themes to train them. `coach/strategy.md` explains positional moments: what the pawn
facts mean, and the usual plans for common structures, kings and pieces.

## Network access

The tools talk to these domains. Sandboxes such as Claude's code execution only reach
domains the user has allowed, so a feature can fail just because its domain isn't on
the list:

| Feature | Domains |
|---|---|
| Lichess games, studies, broadcasts, players, histories, server analysis, cloud evals | `lichess.org` |
| Opening explorer | `explorer.lichess.ovh` |
| Endgame tablebase, and downloading tables for Stockfish (optional) | `tablebase.lichess.ovh` |
| Chess.com games, players, histories | `www.chess.com`, `api.chess.com` |
| Installing Stockfish | `api.github.com`, `github.com`, `release-assets.githubusercontent.com` |
| Installing python-chess, if missing | `pypi.org`, `files.pythonhosted.org` |

- When a tool fails with a network error or a "blocked" message (they mention
  `check_network.py`), run `python scripts/check_network.py`. It probes every domain and
  prints which features are blocked and the exact domains to allow. `--only explorer,tablebase`
  checks just some features. In a sandboxed environment, running it once at the start of a
  session avoids surprises.
- Then tell the user which domains to add and what each one unlocks, and that they're
  added in their environment's network allowlist (in Claude apps, the code execution
  settings). Ask them to tell you when it's done, and re-run the check.
- Don't work around a block: no mirrors, other hosts or proxies. Carry on with what works
  (e.g. local Stockfish analysis without the explorer) and say what is missing.

## How to study a game

1. Fetch it into its folder: `fetch_game.py --into games <link>`.
   - **Lichess game without server analysis** (`meta.json` has `"has_evals": false`): by
     default, get Lichess's analysis too. Run `lichess_analysis.py <folder> --open --wait
     --into games` in the background, and tell the user that a browser tab is open and they
     need to click "Request a computer analysis" (Lichess doesn't let API tokens request it).
     Carry on with the next steps meanwhile. When it finishes, `source.pgn` has Lichess's
     evals; use them as a second opinion next to the local engine. Skip this if the user
     says not to bother.
   - Chess.com games: no Lichess analysis unless the user explicitly asks to import the game.
2. If `install_syzygy.py --status` says `missing`, ask the user whether to download the
   endgame tables first (see `install_syzygy.py`). Then run `analyse_game.py` on
   `source.pgn` (`--side me` if it's the user's game) with `--verify`, in the background
   (it takes a few minutes), and save the annotated PGN and JSON in
   `games/<id>/engine/`. Judge moves by the verified report.
3. For each critical moment, find out *why* before saying anything: `inspect_position.py`
   for the concrete facts (hanging pieces, forks, pins, threats) and the pawn structure
   (its Structure section), `eval_position.py` to test the candidate moves and lines you
   want to talk about, `explorer.py --deviation` for the opening, and `tablebase.py` for
   endgames with 7 or fewer pieces. `motifs.py` names the themes in the best line and in
   what was played. When no short tactic explains a moment, don't stop at "it's a long
   engine line": decide whether it is positional or engine-deep, and for a positional one
   work out the plan (`coach/COACH.md`, "Positional moments").
4. Show the moments with `render_board.py` (an HTML sheet for the user, PNGs for yourself).
   When you mention a move in text, add its links from `links.py`.

For a review aimed at the user's improvement, follow `coach/COACH.md` instead of stopping
here.

Never state an evaluation, a best move, or a tactic you have not checked with these
tools. Engine output says *what*; `inspect_position` helps say *why*.

Run them with the path relative to this skill's directory, e.g.
`python <skill-dir>/scripts/fetch_game.py ...`.

## Global knowledge: `knowledge/`

`knowledge/`, under the current working directory, holds what you learn about the user
that isn't tied to one game and is worth reusing in later sessions. Read it at the start
of any chess-study work. Update it whenever the user tells you something lasting, or you
notice a pattern across games.

- **`knowledge/profile.json`** says who the user is, and nothing more:
  ```json
  {"accounts": {"lichess": "<username>", "chesscom": "<username>"}, "updated": "YYYY-MM-DD"}
  ```
  Everything about those accounts (ratings, game history) lives in `players/`, like any
  other player's. `fetch_user.py <accounts> --set-me` writes it. Never guess a username;
  ask for it. Tools use the accounts to tell which side the user played (`--side me`,
  `--me`) and to show the user's games from their side.
- **`knowledge/machine.json`** (optional) holds the engine settings measured on this
  computer by `benchmark_engine.py`. The engine tools read it; don't edit it by hand.
- **Markdown files for everything else**, one topic per file, e.g. `repertoire.md`
  (openings they play), `lessons.md` (rules for the board drawn from reviewed games,
  each with the games where it was missed or applied; a lesson missed in several games is
  a weakness; format in `coach/COACH.md`; edit it with `lessons.py`), `strengths.md`,
  `preferences.md` (how they like to be coached and to work: style, format, language;
  never what they struggle with or are good at, which goes in `lessons.md` and
  `strengths.md`).
- Keep entries short and dated. Correct or remove facts that turn out to be wrong rather
  than piling up contradictions.
- Record what the user says about themselves in their own terms. Don't add degree or
  ranking they didn't give ("the most", "especially", "often").

## Players: `players/<site>-<username>/`

One folder per account (username lowercased), the user's own accounts included, so
other players (opponents, players to learn from) can be studied the same way:

- `profile.json`: account info and ratings, written by `fetch_user.py`. Ratings from
  different sites aren't on the same scale, and a rating with few games says little.
- `games/YYYY-MM.pgn`, `games.jsonl`, `history.json`: the game history and its index,
  written by `player_games.py sync`.
- `notes.md`: your own notes about that player (style, repertoire, recurring mistakes),
  short and dated, linking to `games/<id>/` folders as evidence. For the user, put lasting
  conclusions in `knowledge/` too.

## Where output goes: `games/<id>/`

Everything produced while working on a game goes in `games/<id>/` under the current
working directory: downloads, renders, annotated or modified PGNs, notes, analysis.
Never write game material anywhere else.

- **Getting the folder:** `fetch_game.py --into games <link-or-id>` downloads the game,
  creates the folder and prints its path.
- **Game ids** record the site and the input type, and `fetch_game.py` assigns them:
  `lichess-game-<id>`, `lichess-study-<study>[-<chapter>]`,
  `lichess-broadcast-<round>[-<game>]`, `chesscom-live-<id>`, `chesscom-daily-<id>`.
  Lichess's 12-character player links and `/black` links map to the same 8-character game.
- **Inputs that aren't site links:**
  - A local PGN whose `Site` header is a Lichess or Chess.com game: fetch that URL with
    `--into` and use its folder.
  - Any other PGN: `pgn-<file-stem>-<sha1(content)[:10]>`.
  - A bare position: `position-<sha1(fen)[:10]>`.
- **Fixed files:**
  - `source.pgn` is the game exactly as downloaded. Don't edit it. `--into` overwrites it
    on every re-fetch.
  - `meta.json` holds the id, canonical URL, the inputs used, the fetch time, and the
    board `orientation`: black if the link asked for Black's view or the user played Black
    (or, for games extracted from a history, that player's colour). `render_board.py` uses it
    by default for PGNs in the folder.
- **Your own files:** name them by content, e.g. `annotated.pgn`, `notes.md`,
  `renders/23b-fork.png`.
- **Subthreads:** when a line of inquiry deserves its own space (an opening
  investigation, a critical moment, a key-moments sheet), make a subfolder with a short
  descriptive slug, e.g. `games/<id>/key-moments/` or `games/<id>/opening-b5-push/`, and keep
  that thread's specs, renders and notes there. A spec's `pgn` path is relative to the
  spec, so use `"../source.pgn"`.

## Tools

### `scripts/fetch_game.py`: download games as PGN

```
python scripts/fetch_game.py <game> [<game> ...] [--into games] [-o FILE] [--no-clocks] [--no-evals]
```

`<game>` can be any of:

| Input | Example |
|---|---|
| Lichess game URL (any form: 8- or 12-char id, `/black`, `#ply`, `/embed/`, `/game/export/`) | `https://lichess.org/abcd1234/black#23` |
| Lichess study, or a single chapter | `https://lichess.org/study/1wzY0YmD/oOEEUJjV` |
| Lichess broadcast round or game | `https://lichess.org/broadcast/<tour>/<round>/<roundId>/<gameId>` |
| Chess.com live or daily URL (`/game/live/`, `/game/daily/`, `/game/<id>`, `/analysis/game/...`) | `https://www.chess.com/game/live/12345678901` |
| Bare id: letters+digits means Lichess, digits only means Chess.com | `abcd1234`, `12345678901` |
| Explicit prefix | `lichess:abcd1234`, `chesscom:123`, `chesscom:daily:123` |

Behaviour:
- With `--into DIR`, each input is saved to `DIR/<id>/source.pgn` plus `meta.json`, and its
  folder path is printed on stdout, one line per input. Without it, the PGN goes to stdout,
  or to a file with `-o`.
- Several inputs are joined into one multi-game PGN.
- Lichess games include clock (`[%clk]`) and engine eval (`[%eval]`, when the game
  was analysed) comments and an `Opening` tag; turn these off with `--no-clocks` / `--no-evals`.
  A study export includes every chapter, with comments and variations.
- Chess.com PGNs always include `[%clk]` comments. Chess.com has no public
  "game by id" endpoint, so the script reads the game's players and date from the
  site, then finds the PGN in either player's monthly archive. That needs at least one
  player's account to still be open, and the game to be finished.
- Errors go to stderr, one line per failed input; exit code is 1 if any input failed,
  but the games that did download are still written.

When the user gives a game to study, fetch it first and work from the PGN rather
than from memory of the game.

### `scripts/fetch_user.py`: player info

```
python scripts/fetch_user.py <user> [<user> ...] [--me] [--set-me] [--no-save] [--raw]
```

- `<user>` is `lichess:<name>`, `chesscom:<name>`, or a profile URL
  (`lichess.org/@/<name>`, `chess.com/member/<name>`). `--me` reads the accounts in
  `knowledge/profile.json`.
- Prints a JSON list with one object per user: username, title, status
  (active / closed / tos-violation), created, last seen, country, game totals, and per
  time control the rating, games played, provisional flag, and RD. Chess.com also gives best
  rating with its game, win/loss/draw and last played date; Lichess also gives recent
  rating progress. `--raw` prints the untouched API responses instead.
- Saves each user to `players/<site>-<name>/profile.json` (unless `--no-save`).
  `--set-me` also records the accounts as the user's own in `knowledge/profile.json`.
- Use it to refresh the user's profile at the start of a study session if its
  `fetched_at` is more than a few days old, and to size up an opponent.

### `scripts/player_games.py`: game history and stats

```
python scripts/player_games.py sync    <players | --me> [--since YYYY-MM-DD]
python scripts/player_games.py stats   <players | --me> [filters] [--top N]
python scripts/player_games.py list    <players | --me> [filters] [--limit N] [--json]
python scripts/player_games.py extract <study-id ...> [--into games]
```

- `sync` downloads a player's games into `players/<site>-<name>/`: everything the first
  time (`--since` to limit), then only new games. Lichess games come with clocks, evals
  (where analysed), opening and accuracy. Lichess uses the token if there is one, which is
  faster, especially for the user's own games (about a minute for 5,500 games). Re-sync
  before computing stats if the last sync is old.
- `stats` summarises: score overall and by colour, per speed with the rating trend,
  openings by family per colour with scores, how wins and losses ended (resign, mate, out
  of time, ...), how often the game ended with the player's or the opponent's clock low
  and the score in those games, score against stronger / similar / weaker opponents,
  median game length, and the sites' average accuracy.
- `list` shows matching games newest first: date, speed, colour, result, how it ended,
  opponent and rating, opening, length, clock left, study id and URL.
- Filters: `--since/--until`, `--speed blitz,rapid`, `--color`, `--result win|loss|draw`,
  `--how outoftime,resign,...`, `--opening <substring or ECO>`, `--opponent`,
  `--rated-only`, `--last N`, `--variant` (default standard).
- `extract` copies games from any synced history into `games/<id>/` without a download,
  oriented to that player's side. To study a game, extract it (or `fetch_game.py` it),
  then analyse it there.
- Use `stats` and `list` to find patterns and pick games worth studying, e.g. losses on
  time, the worst-scoring opening, or losses to lower-rated players. Back any pattern you
  report with the numbers, and note the sample size.

### `scripts/install_stockfish.py`: local Stockfish

```
python scripts/install_stockfish.py [--tag sf_19] [--force]   # install / update into .engines/stockfish/
python scripts/install_stockfish.py --which                   # print the engine path
python scripts/install_stockfish.py --check                   # installed vs latest release
```

- Downloads the official GitHub release for this OS (the "universal" build, which picks
  the best CPU code path itself) into `.engines/stockfish/<tag>/` under the current directory,
  checks that it answers UCI, and records it in `.engines/stockfish/engine.json`. Nothing is
  installed system-wide, and `.engines/` is gitignored. Old versions are removed after
  the new one works.
- Engine tools find it with `find_stockfish()` from this script: `$STOCKFISH`, then
  `.engines/stockfish/engine.json`, then `stockfish` on PATH. With python-chess:
  `chess.engine.SimpleEngine.popen_uci(find_stockfish())`.
- If `--which` fails, install it first rather than falling back to your own judgment of
  a position. No benchmark is needed afterwards (see `benchmark_engine.py`).

### `scripts/install_syzygy.py`: endgame tables for Stockfish (optional)

```
python scripts/install_syzygy.py --status | --decline | --remove
python scripts/install_syzygy.py [--dtz]
```

- Downloads the Syzygy tables for every position with 5 pieces or fewer into
  `.engines/syzygy/` (gitignored), and every engine tool then gives them to Stockfish.
  With them, Stockfish knows the exact result of such endgames wherever its search
  reaches them, so it judges trades into them correctly. `tablebase.py` reads them too
  for positions with 5 pieces or fewer, offline; it asks Lichess for 6-7 pieces.
- Default: the WDL tables (win/draw/loss, about 400 MB). `--dtz` adds the DTZ tables
  (about 590 MB more), which Stockfish only uses for the position it is asked about.
  An interrupted download resumes.
- A proved win or loss shows as `+TB` / `-TB` in the tools' evals.
- **Never download without asking.** It is large, and pointless on a short-lived
  machine. Before the first engine use in a session, run `--status`:
  - `missing`: ask the user whether to download them, saying what they're for and the
    size. Yes: run it in the background and carry on meanwhile (the tools work without
    them). No: run `--decline`, which records the answer for this machine.
  - `installed` or `declined`: don't ask.
  The engine tools print a note while the status is `missing`, as a reminder.

### `scripts/engine_server.py`: keep an engine running (optional)

```
python scripts/engine_server.py start NAME [--threads N] [--hash MB] [--idle S]
python scripts/engine_server.py list | clear NAME | stop NAME | stop --all
```

- Starts a Stockfish that stays up between tool calls. `eval_position.py`, `motifs.py`
  and `analyse_game.py --verify` use it with `--engine NAME`; without it, every tool
  starts its own, which is the normal way to work.
- Worth it for a burst of calls on related positions (checking all the key moments of one
  game, or one line in depth). Not for a few calls, and not for `--verify` on its own,
  which already uses one engine throughout.
- The gain is small: about 2 s per call, and slightly better evals, because a search
  starts from what earlier ones found (1 s searches on 12 positions were off by 0.75 win%
  points on average, against 1.42 with a fresh engine, but no better at finding the best
  move).
- Repeating a search to a fixed depth is not faster, whatever the hash size (so it isn't
  eviction): use `--movetime` with it, not `--depth`. Reported depth isn't comparable
  between one thread and many, or a cold and a warm hash; compare nodes too.
- One engine per job, named after it: unrelated positions just fill its memory. One tool
  at a time per engine; others wait their turn.
- `stop` it when done. It also stops itself after `--idle` seconds with no tool connected
  (600 by default); if a tool says it isn't running, start it again. Threads and hash
  are fixed at `start` (by default, enough hash for 5 s searches), and `clear` empties its memory. State and
  logs: `.engines/servers/`.

### `scripts/lichess_analysis.py`: Lichess server analysis

```
python scripts/lichess_analysis.py <lichess games or games/lichess-game-<id> folders> [--open] [--wait [S]] [--into games]
```

- Reports whether each game already has Lichess's computer analysis, and if so its per-side
  summary (accuracy, ACPL, inaccuracies, mistakes, blunders).
- Lichess's request endpoint only accepts its official apps' token scope, so a personal
  token can't request an analysis. For games without one, the tool prints the game link,
  and `--open` opens it in the browser for the user to click "Request a computer analysis".
- `--wait` polls (every 15 s, 600 s by default) until the analysis appears. `--into games`
  then re-downloads the game into `games/<id>/source.pgn`, now with `[%eval]` on every move.
- Only single Lichess games: no Chess.com games (import them into Lichess only if the user
  asks), studies or broadcasts.

### `scripts/benchmark_engine.py`: tune the engine for this computer (optional)

```
python scripts/benchmark_engine.py [--quick] [--show]
```

- **Not needed.** Without it, the engine tools choose their settings from the CPUs and
  free memory this process may use, container limits included:
  - threads: all but one. The whole-game pass uses that many one-thread engines, or fewer
    if memory is short;
  - hash: sized so a search ends at most half full, from its length and thread count (a
    5 s search on 12 threads gets 256 or 512 MB, a 15 s one 1 GB). The whole-game pass gets
    64 MB per engine, whatever the computer. All together, at most half of the memory
    left free after the engines themselves; a note says when that made it smaller.
  - `--threads`, `--workers`, `--hash` and `--verify-hash` override all this.
- **Worth it** on a computer used again and again: offer it to the user once. Never run
  it on a temporary machine. Run nothing else meanwhile.
- It measures, and saves to `knowledge/machine.json`:
  - whole-game analysis: the fastest split of the CPU into W engines × T threads, over a
    fixed set of positions at depth 18, engine start-up included;
  - single positions: nodes per second for each thread count, and how fast the search
    fills the hash. The size itself isn't saved, because it depends on each search's
    length and on the memory free at the time.
- Takes about 3 minutes (`--quick`: about 1). `--show` prints the saved settings. If the
  file was made for a different engine version or CPU, the tools ignore it and say so.
- Sources for the defaults: Stockfish's FAQ
  (https://github.com/official-stockfish/Stockfish/wiki/Stockfish-FAQ#optimal-settings)
  and `speedtest` (`src/benchmark.cpp`: all threads, hash about half full).

### `scripts/analyse_game.py`: whole-game engine analysis

```
python scripts/analyse_game.py <pgn> [--side white|black|me] [--all] [--depth 20 | --movetime S]
                               [--workers N] [--threads N] [-o annotated.pgn] [--json analysis.json]
                               [--verify [--verify-depth 24] [--verify-time 15] [--verify-hash MB]]
```

- Evaluates every main-line position with Stockfish and, for every move, computes the
  mover's win% drop, Lichess's judgment (inaccuracy `?!` ≥ 5, mistake `?` ≥ 10, blunder
  `??` ≥ 15 win% points), move accuracy, and the engine's best line. Per side it reports
  accuracy (Lichess formula, approximated), ACPL, and judgment counts.
- stdout lists the flagged moves (or all with `--all`) with an `--at` selector for each,
  evals before and after, win% before and after, time spent on the move and clock left
  (from `[%clk]`), and the best line. `--side me` keeps only
  the user's moves, using the accounts in `knowledge/profile.json`.
- `-o` writes an annotated PGN: `[%eval]` on every move, NAGs, a comment and the best line
  as a variation on flagged moves, with clocks and existing comments kept. `--json` writes
  every number.
- Runs several engines in parallel (see `benchmark_engine.py` for how many). A 75-ply game
  takes about 35 s at the default depth 20 on a 6-core CPU.
- The game is searched backwards in chunks of consecutive positions, so later
  refutations are already in the engine's memory. Results are reproducible: the same game
  at the same depth and hash gives the same report. The hash size (shown in the report)
  can tip a borderline judgment, so don't read much into a mark that is near a threshold.
- Depth matters: at depth 18, a refutation 3 moves deep (15... f5 after 15. Qg4 in the
  test game) went unseen. Only lower the depth for a rough first pass.
- `--verify` re-searches the positions before and after every flagged move, and every
  move within 3 win% points of being flagged, with one engine on all threads and a bigger
  hash: to `--verify-depth` (24), at most `--verify-time` (15 s) per search. A search
  that visited fewer positions than the first pass and got no deeper is tried once more,
  then discarded if still smaller, and the report says how many.
  Positions Lichess has a cloud eval for that is deeper than the target (the opening,
  usually) take that eval instead of a search. Latest positions go first, so refutations
  carry back. When a deeper eval changes a neighbouring move's judgment, that move is
  re-searched too. About 8 minutes for a 40-move game on this machine.
- The report ends with the judgments that changed, and the JSON marks each move
  `verified` (with `first_pass_judgment` when it changed). Judgments near a threshold do
  change. Time-limited searches on several threads aren't exactly reproducible.
- `eval_position.py`'s default 5 s reaches about the same depth as the first pass, so
  it is not a deeper second opinion; `--verify` is. Use `eval_position.py` for the
  candidate moves and lines you are going to talk about.
- Moves in already-lost positions rarely get flagged, because win% hardly moves.

### `scripts/eval_position.py`: test moves and lines

```
python scripts/eval_position.py <position> [--multipv 3] [--moves "Qh5,Nf3"] [--line "Qh5 g6"]
                                [--character] [--compare "O-O,O-O-O" --then "c6 f4"]
                                [--movetime 5 | --depth N] [--threads N] [--json]
```

- The top lines (default 3, 5 seconds) with eval (White's point of view), win% for the side
  to move, depth and the principal variation in SAN.
- Several lines cost depth: Stockfish measured 3 lines as clearly weaker than 1 in the
  same time. When the question is only "what's the best move or eval here?", use
  `--multipv 1`.
- `--moves` compares specific candidate moves, even bad ones the engine wouldn't list.
- `--line` plays moves first, to check a claimed continuation.
- Also shows Lichess's cloud eval when Lichess has one for the position: a cached deep
  evaluation (often depth 40-70) that exists mostly for opening and other popular
  positions; nothing once a game leaves well-trodden lines. It needs `lichess.org`;
  `--no-cloud` skips it, and it isn't asked with `--moves`.
- Names the opening (see `inspect_position.py`).
- `--compare "A,B" --then "x y"` plays each candidate, then the same follow-up, and gives
  the eval after the candidate and after the follow-up (or where the follow-up stops being
  legal). Use it to show what one move changes, like with like.
- `--character` adds evidence for whether the best move's edge is a short tactic,
  positional, or engine-deep: the moves that keep the eval, the opponent's replies to the
  best move that keep theirs, how forcing the best line is and the material it wins or
  gives, whether a depth-8 search already agrees, and which moves recur across the lines
  (where to look for the plan). It runs two extra searches. These are signs to weigh, not
  a verdict; see `coach/COACH.md`, "Positional moments".

### `scripts/inspect_position.py`: concrete facts, no engine

```
python scripts/inspect_position.py <position> [--line "..."] [--json]
```

Computed exactly from the rules, so safe to quote:
- the opening's name and ECO code, offline, from Lichess's list of named openings
  (`data/openings.tsv`): the position itself, so transpositions count, or else the last
  named position on the way there ("named after 1... b6"). A bare FEN only gets a name
  when it is a named position itself;
- material and bishop pair;
- king safety: attacked squares around each king, enemy pieces hitting that zone, pawn shield;
- pawns: passed, isolated, doubled, islands;
- structure (positional facts): open and half-open files, pawns no pawn can ever protect
  (and whether they sit on a file the opponent can use), squares in the opponent's half
  that no enemy pawn can ever attack, pawn breaks (a pawn that hits an enemy pawn now or
  after 1-2 pushes), majorities by wing, and each bishop's own pawns on its colour and
  own pawns blocking it. "Never" means by pawn advances; a pawn capture can change it.
  These are inputs for a plan, not the plan (see `coach/COACH.md`, "Positional
  moments");
- piece activity, for each piece but pawns and the king: the squares it can move to and
  how many are safe (no enemy pawn or cheaper piece attacks it, and it isn't attacked
  while undefended), pins respected and checks ignored; the pieces with the fewest safe
  squares; and the squares each side's pieces attack in the opponent's half, by wing.
  Few safe squares points at the worst piece; the wing counts say where the pieces
  are aimed. Both are counts, not verdicts: a piece with few squares can still be doing
  an important job;
- pieces en prise (the opponent wins material by capturing, by static exchange) and loose
  (undefended) pieces;
- contested pieces: every attacked piece with its attackers and defenders, counting pieces
  lined up behind others (doubled rooks, queen and bishop batteries);
- absolute and relative pins, and skewers;
- for the side to move: mate in one, checks, captures with exchange value, forks (and
  whether the forking piece is safe);
- what the other side would threaten if it were its move: mate in one, winning captures,
  safe forks.

### `scripts/motifs.py`: name the tactics in a line

```
python scripts/motifs.py <position> --best [PLIES] | --played [PLIES] | --line "Nxf6 c6 Nxe8+" [--json]
```

- Plays a line from the position and labels each move from the rules: check, double and
  discovered check, fork, discovered attack, new pins and skewers, capture of an undefended
  piece, recapture, removing a defender, interference, trapped piece, sacrifice, piece left
  en prise, ignored mate threat, promotion, mate (back-rank, smothered).
- From the rest of the line, on the move that starts the idea: deflection, attraction,
  clearance, x-ray and in-between moves. These only show when the follow-up is in the line,
  so give enough plies.
- The moves: `--best` the engine's line (default 8 plies; material it gives is a
  sacrifice), `--played` the next moves in the PGN (default 6), or `--line` your own.
  Here `--line` is the line to label, not moves to play first.
- Ends with the Lichess puzzle themes found and their training links.
- `--best` on the position before a mistake shows what the user missed; `--played` shows
  what went wrong. Labels are facts about the moves, not judgements: whether a "sacrifice"
  works is the engine's call.

### `scripts/lessons.py`: keep `knowledge/lessons.md` consistent

```
python scripts/lessons.py list
python scripts/lessons.py add --lesson <title or part> --game games/<id> --at 16w --missed|--applied --what "..."
python scripts/lessons.py new --title "..." --rule "..." [--training pin,fork]
python scripts/lessons.py recount
```

- `add` builds the row from the game folder (date, the user's colour, speed, the move with
  its judgment from `engine/analysis.json`, time spent and clock left, the game and
  explore links before the move); you give the lesson, missed or applied, and what
  happened. One row per game per lesson (`--replace` to rewrite one).
- Every command recounts: the summary lines (counts, first and last dates, the gap
  between misses) and the "Not learnt yet" table. `recount` alone after a hand edit.
- Format and rules for what goes in: `coach/COACH.md`, "Remembering lessons".

### `scripts/links.py`: links for a move

```
python scripts/links.py <position> [--before] [--line "..."] [--open end|start|N] [--alt "[N:]MOVES" ...]
                         [--full] [--flip] [--json]
```

- `--before`: the position before the selected move, for the user to try to find it.

- `game`: the game on its site at that move (Lichess games and studies: `#ply`, with
  Lichess's analysis and clocks; Chess.com: the game page).
- `board`: the position on the Lichess analysis board, to explore freely. It always opens
  as the move that led there, played from the position before, so that move is
  highlighted and the user knows where they are. Only a position with no such move (a
  bare `--fen`, the start, right after a `pass`) gets the position alone, so use a PGN
  and `--at` rather than `--fen` whenever the position comes from a game.
- With `--line`:
  - `line`: the move before the line, then the whole line, on the analysis board. It
    opens at the end of the line and the user steps back through it; `--open start`
    opens it on the position where the line starts, `--open N` after its first N moves.
  - `--alt "[N:]MOVES"` (repeatable) adds an alternative line to the `line` link, in
    place of the line's move N+1 (default N=0, its first move); `alt_san` gives its text.
  - `line_san`: the line as text ("14... h6 15. Bxa6 Bxa6"), for the link's anchor.
  - `board` is then the line's last position (with its last move).
- `--full`: `board` and `line` start from the game's first move instead of one move
  before, for when how the game got there matters.
- Orientation follows `meta.json`. With `--line`, the game link is at the move before
  the line.

### `scripts/explorer.py`: opening explorer

```
python scripts/explorer.py <position> [--db masters|lichess] [--ratings 1400,1600] [--speeds blitz,rapid]
python scripts/explorer.py <pgn> --deviation [--min-games N]
```

- Moves played in the position with game counts, results and average rating, the
  opening name, and notable games with Lichess links.
- `--deviation` walks the game until the played move is out of book (fewer than
  `--min-games` games) and shows the last book move and the popular alternatives at that
  point.
- `masters` works without an account. `lichess` (all rated Lichess games, filterable by
  rating band and speed) needs a Lichess API token in `$LICHESS_TOKEN` or
  `.secrets/lichess_token`, which is gitignored. If there's no token, tell the user how to
  create one (https://lichess.org/account/oauth/token, no scopes) instead of skipping it.

### `scripts/tablebase.py`: perfect endgame play

```
python scripts/tablebase.py <position> [--online] [--json]
```

- For 7 or fewer pieces: the exact result for the side to move (including 50-move-rule
  "cursed wins" and "blessed losses"), distance to mate and to zeroing, and every move
  grouped by result.
- With the local tables installed (`install_syzygy.py`), positions with 5 pieces or
  fewer are read from them: offline and instant, but without the distance to mate,
  which Syzygy doesn't store, and with DTZ sometimes one ply off (Syzygy stores it
  rounded in some positions; results are exact). Moves are then ranked by DTZ. Everything else (6-7 pieces,
  castling rights) and `--online` ask the Lichess tablebase, which adds the distance to
  mate. The output says which source answered.

### `scripts/render_board.py`: draw positions

```
python scripts/render_board.py [game.pgn] [--fen FEN] [--at SEL ...] [--arrow e2e4[:color]] [--mark f7[:color]]
                               [--flip] [--no-lastmove] [--no-coords] [--size PX] [--note TEXT] [--title TEXT] -o OUT
python scripts/render_board.py --spec sheet.json -o OUT.html
```

- Position source: a FEN, or a PGN (`-` for stdin, `--game N` for multi-game files) plus a
  move selector: `start`, `end` (default), `12w` / `12.` (after White's 12th move),
  `12b` / `12...` (after Black's 12th), or a bare ply number like `31` (same as Lichess `#31`).
- The output type comes from the `--out` extension:
  - `.svg`: one position.
  - `.png`: one position. Uses cairosvg if installed, otherwise headless Chrome or Edge.
  - `.html`: one or more diagrams (repeat `--at`) in a self-contained page. Each card shows
    the move, Lichess eval and clock from the PGN, any PGN comment, your note, the FEN
    with a copy button, a `Game ↗` link to the game at that move, and an `Analyse ↗` link
    that opens the position in the Lichess analysis board, with the last move played.
- Arrow and mark colors are `green`, `red`, `blue`, `yellow`. Arrows default to green and marks
  (circled squares) to red. The last move and checks are highlighted, and `[%cal]` / `[%csl]`
  arrows already in the PGN (e.g. from Lichess studies) are drawn too.
- For an annotated sheet with different arrows and notes per diagram, write a JSON spec:

  ```json
  {"title": "Key moments", "pgn": "game.pgn", "orientation": "white", "intro": "...",
   "diagrams": [
     {"at": "36b", "title": "The decisive slip", "note": "...", "arrows": ["e4f6", "a6f6:blue"], "marks": ["f7"]},
     {"fen": "8/8/8/8/8/8/8/8 w - - 0 1", "note": "A position from outside the game"}]}
  ```
  `pgn` is resolved relative to the spec file. Per-diagram keys: `at` or `fen`, `title`, `note`,
  `arrows`, `marks`, `lastmove` (false to disable), `pgn_arrows` (false to skip PGN arrows).

Usage notes:
- To look at a position yourself, render a `.png` and Read it. Board images are easier
  to check than ASCII.
- To show the user positions, prefer an `.html` sheet, which gives them evals, the FEN and
  a one-click Lichess analysis link. Tell them the file path.
- Only write notes you have checked. Verify tactics with python-chess (attackers, legal
  moves) and take evaluations from the PGN or an engine, not from intuition.
