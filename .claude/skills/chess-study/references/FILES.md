# Where the files go

Which folders to use for the user's files, and the names and formats inside them. As everywhere in these docs, `data/` and `.cache/` stand for the real paths that `folders.py` shows.

## Choosing the folders

If `folders.py` says that nothing is settled, the tools can still answer, but the ones that save something stop. Settle it when you first need to save, by weighing what it reports. These are cases, not rules:

- **A computer they will use again:** the proposed folders are good if they can be written and the drive has space to spare after what this person may end up installing: from 100 MB for one engine to about 8 GB for everything, nearly all of it in the cache. Use them (`--save`). If the space is tight, or another drive is clearly better, ask before you download anything large. Their chess is small, so that doesn't have to hold up the answer: the two can be on different drives, and `--save --cache` changes the cache later.
- **A sandbox that doesn't let you write there:** ask for access to them, and to the settings file, if your environment has a way. If it doesn't, and the current folder is one for their chess or an empty one they made for this, use it (`--here`), and tell them to start you there each time. If it has something else in it, such as a project from work, ask.
- **Clearly temporary, such as a chat app's machine:** `--here`, run from the home folder or wherever you work, never from the skill's, and don't trouble them with folders. But their files are lost with it, so `SYNC.md` says how to find the copy that they may have in their storage, and how to offer to keep the new notes. If they upload a ZIP from another chat, unpack it so that its `data/` is the one in use, and read the notes. If they count on something from another chat ("like last time") and there is no copy to be found, explain that you can't see it, and that they can upload the ZIP if they have one.
- **If you can't tell,** treat it as one they will use again, and say what you assumed: notes lost by a wrong guess can't be recovered.

When you settle it, tell them where their chess is, except on a clearly temporary machine. If its path is in OneDrive, say that it's synced: a good backup, but the notes are personal. If they say that they have used this before and there is nothing here, look for their folder with them before starting an empty one.

On a computer they will use again, if it's settled only by what is in the current folder, their chess is found there and nowhere else. Carry on with it, and offer once, after you have helped them, to have it found from any folder: `--save --data data --cache .cache`, run from there, or the proposed folders. If they don't want to, note it in `data/knowledge/preferences.md`.

**Git:** a repository is a good place for `data/`: it gives them history, a backup and a way to take it to another computer. If it's in one of its own or one for their chess, there is nothing to say: just keep it up to date (`SYNC.md`, "Saving"). Say it once if it would go into a repository of something else, such as a project from work, or into a public one. If they want a backup or to use another computer, suggest a private one, or a folder that an app syncs: `SYNC.md` has how to keep it in step. `folders.py` keeps the cache out of git by itself.

## Global knowledge: `data/knowledge/`

- **`data/knowledge/profile.json`** says who the user is, and nothing more:
  ```json
  {"accounts": {"lichess": "<username>", "chesscom": "<username>"}, "updated": "YYYY-MM-DD"}
  ```
  Everything about those accounts (ratings, game history) lives in `data/players/`, like any other player's. `fetch_user.py <accounts> --set-me` writes it. Tools use the accounts to tell which side the user played (`--side me`, `--me`) and to show the user's games from their side.
- **Markdown files for everything else**, one topic per file: `lessons.md` (rules for the board drawn from reviewed games, each with the games where it was missed or applied; a lesson missed in several games is a weakness; format in `coach/REVIEW.md`; edit it with `lessons.py`), `strengths.md`, `preferences.md` (what they want from this, and how they like to be coached and to work: style, format, language; never what they struggle with or are good at, which goes in `lessons.md` and `strengths.md`).
- Keep entries short and dated. Correct or remove facts that turn out to be wrong rather than piling up contradictions.
- Record what the user says about themselves in their own terms. Don't add degree or ranking they didn't give ("the most", "especially", "often").

## Changes waiting: `data/inbox/`

Only there if some session couldn't edit the files. Read it with the knowledge, and apply it: `SYNC.md`, "Saving".

## Players: `data/players/<site>-<username>/`

One folder per account (username lowercased), the user's own accounts included, so other players (opponents, players to learn from) can be studied the same way:

- `profile.json`: account info and ratings, written by `fetch_user.py`.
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
