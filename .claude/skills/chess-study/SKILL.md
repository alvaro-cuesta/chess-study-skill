---
name: chess-study
description: Toolkit for studying chess games. Use when the user shares a Lichess or Chess.com game link, game id or username, wants to download, review, or study a chess game, Lichess study, or broadcast, or wants to see a chess position or diagram. Provides scripts that fetch games as PGN, fetch player profiles and ratings, and render positions as SVG, PNG, or HTML analysis sheets.
---

# Chess study toolkit

A set of small, composable command-line tools for working with chess games.
All scripts live in `scripts/` next to this file and need Python 3.10+.
`fetch_game.py` uses only the standard library; `render_board.py` needs
python-chess (`python -m pip install --user chess`).

Run them with the path relative to this skill's directory, e.g.
`python <skill-dir>/scripts/fetch_game.py ...`.

## Global knowledge: `knowledge/`

`knowledge/`, under the current working directory, holds what you learn about the user
that isn't tied to one game and is worth reusing in later sessions. Read it at the start
of any chess-study work. Update it whenever the user tells you something lasting, or you
notice a pattern across games.

- **`knowledge/profile.json`** holds machine-readable identity that tools may read:
  ```json
  {"accounts": {"lichess": "<username>", "chesscom": "<username>"},
   "ratings": {"lichess-blitz": {"rating": 1850, "games": 2600},
               "chesscom-bullet": {"rating": 1400, "games": 14, "provisional": true}},
   "updated": "YYYY-MM-DD"}
  ```
  `fetch_user.py --me --update-profile` refreshes it. Ratings from different sites aren't
  on the same scale, and a perf with few games says little about the player.
  Use `null` for unknown values. Never guess a username; ask for it. Use the accounts to
  tell which side the user played, show boards from that side, and focus on their moves.
- **Markdown files for everything else**, one topic per file, e.g. `preferences.md`
  (questions first or explanations first, visual or text), `repertoire.md`
  (openings they play), `weaknesses.md` (recurring mistakes, with links to the
  `games/<id>/` folders that show them).
- Keep entries short and dated. Correct or remove facts that turn out to be wrong rather
  than piling up contradictions.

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
  - `meta.json` holds the id, canonical URL, the inputs used, the fetch time, and
    `orientation: black` if the link asked for Black's view. `render_board.py` uses that
    orientation by default for PGNs in the folder.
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
python scripts/fetch_user.py <user> [<user> ...] [--me] [--update-profile] [--profile PATH] [--raw]
```

- `<user>` is `lichess:<name>`, `chesscom:<name>`, or a profile URL
  (`lichess.org/@/<name>`, `chess.com/member/<name>`). `--me` reads the accounts in
  `knowledge/profile.json`.
- Prints a JSON list with one object per user: username, title, status
  (active / closed / tos-violation), created, last seen, country, game totals, and per
  time control the rating, games played, provisional flag, and RD. Chess.com also gives best
  rating with its game, win/loss/draw and last played date; Lichess also gives recent
  rating progress. `--raw` prints the untouched API responses instead.
- `--update-profile` saves the accounts and their ratings into the profile file.
- Use it to refresh the user's profile at the start of a study session if `updated` is
  more than a few days old, and to size up an opponent.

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
  a position.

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
    with a copy button, and a link that opens the position in the Lichess analysis board.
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
