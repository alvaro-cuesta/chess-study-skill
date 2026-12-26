- Try the coaching flow on real games and tune COACH.md
- Allow to render position with additional info like clocks, sidebar with moves, evaluation bar, taken pieces... like on an online board
- Interactive board: the shared board works (`live_board.py`). Still to do:
  - Practise openings on it (try the Scotch first, to see what it needs)
    - Maybe: list the common replies at my level that I don't have an answer to yet
  - Play against me and explain at the same time
    - Opponent: the moves people at my level play while Lichess has enough games, then an engine. No random moves to make it weaker
    - Ideas to explore, as things the coach can do and not as modes: the opponent waits after a mistake, so that I can take it back; the coach speaks more or less often; we go back to an earlier move and play on from there
  - Short answers next to the board, so that I don't have to look away. Explore the options first: the chat is a strength, and the conversation shouldn't be lost from it
  - Practise my own mistakes: show the position from my game with the next moves hidden, the least recently practised lesson first (needs a record of what I practised and when)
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
- A table of all my moves that the coach can question, instead of fixed charts: time spent, clock left, phase, piece, evaluation before and after. Evaluations only exist for the games Lichess analysed, which aren't a random sample
- Remind the coach in `SKILL.md` that it can search my games for any position or pattern with a few lines of Python, e.g. for other games where a lesson came up, or "have I been here before?", by any move order. It should say what it searched for: a pattern only finds what it describes
- Suggest in `COACH.md` asking me for my Lichess Tutor report (lichess.org/tutor) when it would help: it compares me with players at my rating, and only I can open it
- Render more like Lichess: Lichess's signs (`??`, zugzwang, attack...) and icons (pinned, undefended, trapped...), checkmate and a title on the note work in the renders and on the live board. Still to do:
  - How a game ended when the board doesn't show it, such as resigning or running out of time. Chessground has marks for them too
  - Links to Lichess's analysis board can't carry marks: it only reads the moves (checked 2026-12-26). Maybe through a Lichess study, which keeps signs and comments, but needs a token that can write studies
- Render themes
- Setup helper for initializing the skill and its dependencies
  - README: a prompt to paste into the agent that installs the skill
  - Make the repo installable as a Claude plugin, so that updating doesn't mean copying the folder again
- README: a picture of the live board
- Ensure stuff like Lichess login works in Claude Chat
- Help the SKILL understand if it's running on a persistent or ephemeral environment and behave differently
- Other affordances for each place where I may be using the skill, and sometimes several at the same time on the same conversation, so what works in one may not open in another. Then say in `SKILL.md` what to use where. What is known (2026-12-26, from the docs except where it says tried):

  | Place | The skill runs on | Files stay | Showing a picture | Live board |
  |---|---|---|---|---|
  | Claude Code CLI | my computer | yes | link to the file | yes |
  | Claude Code in VSCode | my computer | yes | link to the file (tried) | yes (tried) |
  | Claude Code from claude.ai or the phone (remote control) | my computer | yes | send the file (`SendUserFile`) | no: its link only opens on my computer |
  | Claude Chat, web and desktop app | a temporary machine | no | file, or drawn in the conversation | no |
  | Claude Chat on the phone | a temporary machine | no | file | no |

  - The coach can't always tell where I'm reading. Find out whether it can, or have it show things in a way that works in all of them

---

Do you think we should reorganize the skill for token saving and/or improving efficiency and context dirtiness? Or would it be counter-productive because it makes you have less context?

---

Online persistence: my games, notes and preferences should follow me to other computers and to Claude chat

- Simplest start: a private git repo only for the study data, separate from the skill. Claude chat would need something more
- To explore for Claude chat: a small server of my own that Claude connects to (MCP), as blunderbase has. It could hold the data and the live board, but it has to run on the internet
- Maybe the folder shouldn't be the same as the skill development folder? Or maybe yes?
