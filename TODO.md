# TODO and ideas

- Suggest in `references/coach/COACH.md` asking me for my Lichess Tutor report (lichess.org/tutor) when it would help: it compares me with players at my rating, and only I can open it

## Pending tests

Kinds of session to explore, by trying them for real: is the skill missing any tools or affordances for them? What we learn could also go into a playbook (see "Coaching playbooks")

- Collections of other people's games (`game_databases.py`, since 2026-12-29): if, in real sessions, the coach searches for the same things again and again, that could go in `toolkit.py` or a playbook
- Practice openings on the live board: go on with the Scotch (tried briefly on 2026-12-25, up to move 5), to see what it needs. For example, should the coach remember which openings I play, and which lines I've practiced?
  - Maybe: list the common replies at my level that I don't have an answer to yet
  - Practice the moves in "Opening moves to learn" (`lessons.md`), such as 6. e5 in the Scotch
- Practice my own mistakes: show the position from my game with the next moves hidden, the least recently practiced lesson first. That needs a record of what I practiced and when: `lessons.md` can hold dated notes, but is that enough?
- Play against me and explain at the same time (tried on 2026-12-27, from a position in one of my games)
  - See which of the ideas in `references/coach/PRACTICE.md` work best: waiting after a mistake so that I can take it back, speaking more or less often, going back to an earlier move and playing on from there
- Practice blindfold chess (not tried yet). Some ways: play a game or a few moves only by writing them in the chat, follow a line in my head and say where the pieces end up, or start from a position that I see for a moment
  - The coach has to keep the real position with a tool, not in its head, and not show it by accident: no diagrams, and links to the board only at the end
  - The live board can hide the next moves, but not the pieces. Would that help, or is the chat enough?

## Multi-environment support

- Ensure stuff like Lichess login works in Claude Chat, and installing the skill from the repo (Plugins > Add marketplace). For not having to log in again in each chat, see the local MCP server, below
- Interactive board: the shared board works (`live_board.py`). Still to do:
  - Maybe also make it Claude-chat ready with an interface that allows interactive coaching like e.g. widgets or whatever...
    - Explore the options before building one. A page (artifact) can hold a board to play on, as ChessDrive's do, but pages can feel awkward
    - A published page can also keep data that Claude reads and writes, and has a button-like way to send something to the Claude Code session that published it (from the docs on 2026-12-26, not tried). So one page could be the shared board everywhere, phone included. To test: does it work in the phone app, how fast does Claude hear a move, and can Claude Chat read the data too?
    - In Claude Chat on the web and the desktop app, Claude can draw inside the conversation, and a click there can send it a message. Not in the phone apps
    - A board inside the chat of Claude's desktop app, from a small MCP server that the app starts on my computer (MCP Apps, an open standard). A prototype, not in the repo, worked there on 2027-01-02: I played on from one of my games against Maia, with my theme, and the coach could read my games and notes
      - The coach doesn't hear the moves. The app accepts what the board tells it and doesn't pass it on ([a known bug](https://github.com/anthropics/claude-ai-mcp/issues/826)), and even without the bug it would only arrive with my next message. So it suits playing first and talking afterward, and the live board is still the one for teaching move by move
      - To try: does the coach read the board by itself when I write, now that the prototype tells it to? What does the "Talk about it" button do? The app accepts its message at once, but that doesn't say whether it was sent or is waiting for my yes
      - To decide, before any more work: would I use it instead of the live board for anything? If not, drop it
      - If it goes on, it's one more thing to install. A plugin's local server runs in Claude Code and Cowork, but not in chat, so the chat needs a desktop extension (not tried) or editing the app's settings by hand. Not for the web or the phone: they would need a server on the internet, which I don't want. VS Code's own chat has MCP Apps as experimental, and other apps haven't been tried, so the skill can't depend on it
- See how the skill does on other machines, when I use it there:
  - Claude Chat: does it make a ZIP only when I say yes?
  - A real sandbox: does the agent ask for access, instead of giving up or saving in the wrong place?
  - macOS and a Linux desktop: are the folders that `folders.py` proposes right?
- When Claude Chat can reach my computer through the desktop app, also from the phone while the PC is on: can the skill use my engines, databases and live board there? With a local MCP server, a chat in the desktop app could use Maia, my games and my notes (the prototype in "Interactive board", above). Not tried: the databases, the live board, and from the phone (see "Online persistence")
  - Offer my computer's engines (Stockfish, Leela, Maia) to the chat through that server, when the computer is on. They are likely faster than on the chat's temporary machine, which also has to download them first. Not measured
    - The coach has to find out whether my computer is there, and carry on with the temporary machine's engines when it isn't
    - What to offer: the engine itself, or whole jobs, such as analyzing a game? The skill's tools start an engine as a program, and on the temporary machine they probably can't call an MCP server: only the coach can
  - Use my Lichess login through it too, so that I don't have to log in again in each chat. Only temporary machines forget it: on my computer, `lichess_login.py` saves it for a year
    - Better if the server asks Lichess and gives the chat only the answer, so that the token never leaves my computer. Handing over the token would let the tools on the temporary machine use it as they are, but it would end up in the conversation
    - I would log in once, on the computer, as now: in the browser (OAuth), or with a token made by hand. A desktop extension can also ask for a token in its settings and keep it in the system's secure storage (from the docs on 2027-01-02, not tried)
    - When the computer is off, is there another way? A token with no permissions opens nothing private, so maybe it could be kept where every chat reads it, such as a project's instructions
  - What else it could offer, none of it tried unless it says so:
    - Sites that the temporary machine can't reach (`check_network.py` says which): my computer would download from Lichess or Chess.com for it
    - My whole history, the game databases and the endgame tables, without downloading them again in each chat
    - Reading my games and notes (worked in the prototype), and saving them, with no cloud storage and no `inbox/` (see "Online persistence")
    - Long jobs that go on after the coach has answered, such as analyzing many games, to ask for the result later
    - The live board: the chat opens it and moves it on my computer. The coach would still not hear my moves until I write
    - Pictures of the board as the answer of a tool: does the chat show them?
    - The same for agents that run on my computer but in a sandbox, without my programs or the internet: Cowork, and maybe those of other companies
  - To try first: one server for all of this, not one for each thing, that runs the skill's own tools on my computer. They already find the engines, the login and the files, so there would be little to build, and it would offer whole jobs. Only those tools, never any command, and careful with the options that delete or that write to any folder
  - Before building, look at the ones that exist. For Lichess there are at least two that run locally: [karayaman's](https://github.com/karayaman/lichess-mcp), with a token made by hand, and jamespdaily's, which logs in through the browser
  - Does it work from the phone? Claude's docs say that local servers don't, but a linked chat said that it can use them (see "Online persistence"). Try it early, because it decides how much this is worth
  - It can only be an extra: the skill has to work without it, and in any agent
- The license of Maia-3's networks: the authors haven't said whether the AGPL-3.0 of their code covers them (CSSLab/maia3 issues 8, 11 and 28, with no answer on 2027-01-02). Until they do, don't publish copies of ours
- Fix the versions of what Maia-3 installs with `pip` for its PyTorch builds, which today are the newest of the day. Only its code and its networks have a fixed one, and ONNX Runtime in the `onnx` build
- Other affordances for each place where I may be using the skill, and sometimes several at the same time on the same conversation, so what works in one may not open in another. Then say in `SKILL.md` what to use where. What is known (2026-12-26, from the docs except where it says tried):

  | Place | The skill runs on | Files stay | Showing a picture | Live board |
  |---|---|---|---|---|
  | Claude Code CLI | my computer | yes | link to the file | yes |
  | Claude Code in VSCode | my computer | yes | link to the file (tried) | yes (tried) |
  | Claude Code from claude.ai or the phone (remote control) | my computer | yes | send the file (`SendUserFile`) | no: its link only opens on my computer |
  | Claude Chat, web and desktop app | a temporary machine | no | file, or drawn in the conversation | no |
  | Claude Chat on the phone | a temporary machine | no | file | no |

  - The coach can't always tell where I'm reading: when I moved from the computer to the phone via Claude Code Remote Control (2026-12-27), nothing told it until I did. Find out whether it can, or have it show things in a way that works in all of them
  - Boards in the conversation: `render_board.py` has pictures, text with letters or chess symbols, and painted ones for a terminal (2026-12-29). Left: trying the narrow symbols in Claude Code's terminal, trying all of it on the phone, and maybe telling the coach to show boards more

## Context efficiency

Should we reorganize the skill so that the coach reads less, at the start of a session or during it? It would save tokens and keep the context cleaner. Or would it be counter-productive, because the coach would have less context? Ideas to explore, none decided:

- Shorter coaching guides, the ones in `references/coach/` (on hold)
  - For: a review reads two of them. In a small test (2026-12-23, 3 games), a shorter draft of what was then one `COACH.md` did as well as the full one
  - Against: a cut can change how it coaches in ways that a small test doesn't show, and what is lost is hard to notice
- Not reading all of `data/knowledge/lessons.md`: for example, `lessons.py list` could show each lesson's rule and counts, and the coach would open a lesson's games only when it comes up
  - For: the file grows with every game
  - Against: the games are the examples of each lesson, so with only the rule the coach may not notice when a new game repeats it, and it wouldn't know that it missed something
- Coaching playbooks (or routines), to explore: for each kind of session, which tools help, some ways to run it and what went wrong when we tried it (some of this already exists in `references/coach/`!). "Ways to practice" in `references/coach/PRACTICE.md` and "More than one game" in `references/coach/REVIEW.md` are already a short version
  - For: the coach would start from what worked before, so it has less to work out by itself in each session
  - For: the guides in `references/coach/` would grow less, because the rules and ideas for one kind of session can stay in its playbook. With each one in a separate file, the coach only reads the one it needs
  - Against: a playbook can turn into a script, and one written before trying the session only says what the coach already knows
  - Candidates, once they have been tried: practicing openings on the live board, my own mistakes, and blindfold chess (see "Pending tests")
  - Playbook, not cookbook. A cookbook has separate recipes, for when you know what you want to do ("how do I do X?"), and would suit examples of combining the tools in short scripts. A playbook is for a kind of situation ("we're in X, what now?"): several ways to go on, when each one fits, and what to do if it goes badly. Some people also use "playbook" for fixed steps to run in order, so the name alone doesn't tell the coach that it can choose
  - Whatever form they take, present them clearly as IDEAS: a ledger of what worked, open to interpretation, that the player or the coach can override at will. Never steps to follow
  - Players can create their own routines too. To explore: where they are kept (in the player's own files, not in the skill, so that an update doesn't touch them) and how the coach finds them. The first one (2026-12-29) is in `data/knowledge/routines/`, linked from `data/knowledge/routine.md`: see whether later sessions find it
  - Say in the README that this is possible: some example routines, and that you can make your own

## Online persistence

My games, notes and preferences follow me to other computers and to Claude chat since 2026-12-30 (`references/SYNC.md`). What is left:

- Claude Chat can be linked to a computer through the desktop app. Should the skill do something about it, for anyone who uses it and not only for my setup? Most people don't know what git is
  - Goal: a chat could use the chess folder on their computer directly, also from the phone. That would help people without cloud storage, who now get a ZIP, and with storage that doesn't let a chat change files, such as Google Drive, where it leaves notes in `inbox/`
  - If Dropbox or another app already syncs that folder, the chat could use it there instead of going through a connector. Is that risky? For example, with files that are only online, or changes that haven't synced yet
  - Tradeoff: it only works while the computer is on, with Claude's desktop app running and linked. That's something to take into account, not a reason to write it off
  - What a linked chat said that it can do (2027-01-01, not tried with the skill): change files in the folders that I connect, run commands in a Linux environment that only sees those folders and not my installed programs, and use local tool servers (MCP)
  - Still open: whether to adjust the skill for this at all, to only mention it in `references/SYNC.md`, or something more. `SYNC.md` only separates people's own computers from temporary machines
  - For engines, databases, the live board and the Lichess login, see "Multi-environment support"

## A folder per tool

For example, only Maia on another drive. `--dest` already installs an engine elsewhere, but nothing records where it went, so the engine tools don't find it. Moving the whole cache already works (`folders.py --save --cache`).

Preferred (2027-01-02, not built): a setting for each tool, in the settings file that already has the folders for `data/` and `.cache/`. For example, `folders.py --save --folder maia3=E:\chess-study\engines\maia3`, and then `install_engine.py maia3` as always

- For: `folders.py` sets and shows where everything is, installing, updating, removing and using a tool all follow it, and it isn't lost with the cache. It's a small change: all the engine tools look for the folders through `support/engines.py`
- `--dest` goes away, in both installers. Its check goes to the folders in the settings: never install in one that has other things in it
- For the engines and the endgame tables. Maybe the game databases too, which can also be large
- A tool without a setting stays in the cache. So does everything when there is no settings file, or when $CHESS_STUDY_CACHE is set, so that tests and trials don't touch the real engines
- Changing the folder doesn't move anything: `folders.py` says what is left in the old one
- If the drive isn't connected, the tools say so, instead of offering to download it again
- Then change my Maia from the link to the setting. It shouldn't need downloading again, but check it

Other solutions:

- `--dest` records the folder in a file in the cache. For: one step, when installing. Against: the folders are then settled in two places, and the record is lost with the cache
- Explain how to replace `engines/<engine>` in the cache with a link to the other folder, as I have with Maia on E: since 2026-12-28, or have `--dest` make the link. For: the engine tools already work with one. Against:
  - Each system has its own links. On Windows it has to be a junction, as mine is: a symbolic link needs developer mode or an administrator, and a junction can't point to a network drive
  - With the drive disconnected, the engine only shows as not installed
  - From reading the code, not tried: if the linked folder has other things in it, installing Stockfish or Leela deletes the subfolders it doesn't know, and `--remove` deletes everything

A bug to fix in any case: if `engines/syzygy` is a junction, `install_syzygy.py --remove` says "removed" and deletes nothing (tried on 2027-01-02)
