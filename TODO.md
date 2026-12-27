- Interactive board: the shared board works (`live_board.py`). Still to do:
  - Practice openings on it (the Scotch was tried briefly on 2026-12-25, up to move 5: go on with it, to see what it needs)
    - Maybe: list the common replies at my level that I don't have an answer to yet
  - Short answers next to the board, so that I don't have to look away. Explore the options first: the chat is a strength, and the conversation shouldn't be lost from it
  - Practice my own mistakes: show the position from my game with the next moves hidden, the least recently practiced lesson first (needs a record of what I practiced and when)
  - Explore Claude Code channels, which push what I do on the board straight to Claude, without the 30-minute limit of `watch`. They are a research preview and need a special start option; check whether they work in VS Code
  - Later: read the coach's comments aloud
  - Maybe also make it Claude-chat ready with an interface that allows interactive coaching like e.g. widgets or whatever...
    - Explore the options before building one. A page (artifact) can hold a board to play on, as ChessDrive's do, but pages can feel awkward
    - A published page can also keep data that Claude reads and writes, and has a button-like way to send something to the Claude Code session that published it (from the docs on 2026-12-26, not tried). So one page could be the shared board everywhere, phone included. To test: does it work in the phone app, how fast does Claude hear a move, and can Claude Chat read the data too?
    - In Claude Chat on the web and the desktop app, Claude can draw inside the conversation, and a click there can send it a message. Not in the phone apps
  - Or maybe just render boards inline, have a way to render via unicode or whatever, maybe illustrate images and tell the coach to use them more...
- Engines other than Stockfish: each has different strengths, so compare them on real positions before adding one
  - Maia (plays like people at a given rating): as my opponent, and to tell which mistakes are normal at my level, by comparing what several ratings would play. Start with Maia-3 (github.com/CSSLab/maia3): one model for many ratings, and the 5M one runs without a graphics card. AGPL, so installed separately
  - Leela (a neural network, known for positional play, slow without a graphics card): a second opinion on quiet positions
  - Maybe Komodo Dragon: it can play in styles such as aggressive, positional or human, so as an opponent, not to check moves
- Local game databases, as another tool for the coach where the files stay (not in chat apps). Never shipped with the skill, and ask before downloading
  - Ajedrez Data - Correspondence (ajedrezdata.com, 1.5 million games, also as PGN; its author offers it for free): what holds up in an opening when both sides have days per move
  - Lumbra's Gigabase (10 million games, free for non-commercial use): only if Lichess's masters database isn't enough
  - CQLi (cql64.com, a search language for chess games, free): to search them for a pattern, if Python is too slow there
- A table of all my moves that the coach can question, instead of fixed charts: time spent, clock left, phase, piece, evaluation before and after. Evaluations only exist for the games Lichess analyzed, which aren't a random sample
- Remind the coach in `SKILL.md` that it can search my games for any position or pattern with a few lines of Python, e.g. for other games where a lesson came up, or "have I been here before?", by any move order. It should say what it searched for: a pattern only finds what it describes
- Suggest in `COACH.md` asking me for my Lichess Tutor report (lichess.org/tutor) when it would help: it compares me with players at my rating, and only I can open it
- Lichess's signs in links: links to its analysis board can't carry them, because it only reads the moves (checked 2026-12-26). Maybe through a Lichess study, which keeps signs and comments, but needs a token that can write studies
- Render themes
- README: a picture of the live board
- Ensure stuff like Lichess login works in Claude Chat, and installing the skill from the repo (Plugins > Add marketplace)
- Help the SKILL understand if it's running on a persistent or ephemeral environment and behave differently
- Other affordances for each place where I may be using the skill, and sometimes several at the same time on the same conversation, so what works in one may not open in another. Then say in `SKILL.md` what to use where. What is known (2026-12-26, from the docs except where it says tried):

  | Place | The skill runs on | Files stay | Showing a picture | Live board |
  |---|---|---|---|---|
  | Claude Code CLI | my computer | yes | link to the file | yes |
  | Claude Code in VSCode | my computer | yes | link to the file (tried) | yes (tried) |
  | Claude Code from claude.ai or the phone (remote control) | my computer | yes | send the file (`SendUserFile`) | no: its link only opens on my computer |
  | Claude Chat, web and desktop app | a temporary machine | no | file, or drawn in the conversation | no |
  | Claude Chat on the phone | a temporary machine | no | file | no |

  - The coach can't always tell where I'm reading: when I moved from the computer to the phone via Claude Code Remote Control (2026-12-27), nothing told it until I did. Find out whether it can, or have it show things in a way that works in all of them

---

Efficiency: should we reorganize the skill so that the coach reads less at the start of a session? It would save tokens and keep the context cleaner. Or would it be counter-productive, because the coach would have less context? Ideas to explore, none decided:

- A shorter `COACH.md` (on hold)
  - For: every coaching session reads all of it. In a small test (2026-12-23, 3 games), a shorter draft did as well as the full one
  - Against: a cut can change how it coaches in ways that a small test doesn't show, and what is lost is hard to notice
- Not reading all of `knowledge/lessons.md`: for example, `lessons.py list` could show each lesson's rule and counts, and the coach would open a lesson's games only when it comes up
  - For: the file grows with every game
  - Against: the games are the examples of each lesson, so with only the rule the coach may not notice when a new game repeats it, and it wouldn't know that it missed something

---

Online persistence: my games, notes and preferences should follow me to other computers and to Claude chat

- Simplest start: a private git repo only for the study data, separate from the skill. Claude chat would need something more
- To explore for Claude chat: a small server of my own that Claude connects to (MCP), as blunderbase has. It could hold the data and the live board, but it has to run on the internet
- Maybe the folder shouldn't be the same as the skill development folder? Or maybe yes?
