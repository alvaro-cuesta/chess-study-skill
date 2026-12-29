# TODO and ideas

- Suggest in `COACH.md` asking me for my Lichess Tutor report (lichess.org/tutor) when it would help: it compares me with players at my rating, and only I can open it

## Pending tests

Kinds of session to explore, by trying them for real: is the skill missing any tools or affordances for them? What we learn could also go into a playbook (see "Coaching playbooks")

- CQLi (`cqli.py`): see whether Claude reaches for it when it helps, and writes searches that work, in real sessions. Nobody has tried the macOS version. A search for missed mates in two ran for over a minute and was never checked
- Collections of other people's games (`game_databases.py`, since 2026-12-29): see in real sessions whether the coach reaches for them by itself, and for what. If it searches for the same things again and again, that could go in `toolkit.py` or a playbook
- Practice openings on the live board: go on with the Scotch (tried briefly on 2026-12-25, up to move 5), to see what it needs. For example, should the coach remember which openings I play, and which lines I've practiced?
  - Maybe: list the common replies at my level that I don't have an answer to yet
- Practice my own mistakes: show the position from my game with the next moves hidden, the least recently practiced lesson first. That needs a record of what I practiced and when: `lessons.md` can hold dated notes, but is that enough?
- Play against me and explain at the same time (tried on 2026-12-27, from a position in one of my games)
  - What should the opponent play once Lichess has too few games at my level? Stockfish plays too well, and random mistakes to make it weaker don't feel like a person's (maybe Maia-3: `eval_position.py --engine maia3 --elo ...`)
  - See which of the ideas in `COACH.md` work best: waiting after a mistake so that I can take it back, speaking more or less often, going back to an earlier move and playing on from there
- Analyze my openings over my whole history (tried on 2026-12-27; it worked, but with one-off scripts): where do I score worse or better than expected, and which better moves do I keep missing? What we learned:
  - Compare each score with what the ratings, the color and the time control predict, not with 50%, and give the margin. Whole ECO volumes showed nothing, while single openings did. With about 100 groups, one or two will stand out by luck
  - The evaluation after move 10 helps to tell whether the opening itself goes wrong or what comes after it
  - The most useful part was the list of better moves: check with Stockfish every opening move that I play often and still play, instead of only my bad openings. Some were in openings where I score well (6.e5 in the Scotch), so the scores alone don't show them
  - It ended in two sections of `lessons.md`, weak openings and moves to learn. Next would be practicing those moves on the live board (see "Practice openings")
  - `player_games.py stats` can't do any of this. Should it get the expected scores, or are a few lines of Python each time enough? (For the better moves there is `eval_many.py --played` since 2026-12-28)
- Practice blindfold chess (not tried yet). Some ways: play a game or a few moves only by writing them in the chat, follow a line in my head and say where the pieces end up, or start from a position that I see for a moment
  - The coach has to keep the real position with a tool, not in its head, and not show it by accident: no diagrams, and links to the board only at the end
  - The live board can hide the next moves, but not the pieces. Would that help, or is the chat enough?

## Multi-environment support

- Ensure stuff like Lichess login works in Claude Chat, and installing the skill from the repo (Plugins > Add marketplace)
- Interactive board: the shared board works (`live_board.py`). Still to do:
  - Maybe also make it Claude-chat ready with an interface that allows interactive coaching like e.g. widgets or whatever...
    - Explore the options before building one. A page (artifact) can hold a board to play on, as ChessDrive's do, but pages can feel awkward
    - A published page can also keep data that Claude reads and writes, and has a button-like way to send something to the Claude Code session that published it (from the docs on 2026-12-26, not tried). So one page could be the shared board everywhere, phone included. To test: does it work in the phone app, how fast does Claude hear a move, and can Claude Chat read the data too?
    - In Claude Chat on the web and the desktop app, Claude can draw inside the conversation, and a click there can send it a message. Not in the phone apps
- See how the skill does on other machines, when I use it there:
  - Claude Chat: does it make a ZIP only when I say yes?
  - A real sandbox: does the agent ask for access, instead of giving up or saving in the wrong place?
  - macOS and a Linux desktop: are the folders that `folders.py` proposes right?
- Fix the versions of what Maia-3 installs with `pip` (PyTorch and the rest), which today are the newest of the day. Only its code and its networks have a fixed one
- Other affordances for each place where I may be using the skill, and sometimes several at the same time on the same conversation, so what works in one may not open in another. Then say in `SKILL.md` what to use where. What is known (2026-12-26, from the docs except where it says tried):

  | Place | The skill runs on | Files stay | Showing a picture | Live board |
  |---|---|---|---|---|
  | Claude Code CLI | my computer | yes | link to the file | yes |
  | Claude Code in VSCode | my computer | yes | link to the file (tried) | yes (tried) |
  | Claude Code from claude.ai or the phone (remote control) | my computer | yes | send the file (`SendUserFile`) | no: its link only opens on my computer |
  | Claude Chat, web and desktop app | a temporary machine | no | file, or drawn in the conversation | no |
  | Claude Chat on the phone | a temporary machine | no | file | no |

  - The coach can't always tell where I'm reading: when I moved from the computer to the phone via Claude Code Remote Control (2026-12-27), nothing told it until I did. Find out whether it can, or have it show things in a way that works in all of them
  - Maybe render boards inline in the conversation, as text (unicode) or as pictures, and tell the coach to use them more. The coach can already write one as text without a tool (only tried in VS Code, on 2026-12-27); it should work everywhere, phone included

## Context efficiency

Should we reorganize the skill so that the coach reads less, at the start of a session or during it? It would save tokens and keep the context cleaner. Or would it be counter-productive, because the coach would have less context? Ideas to explore, none decided:

- A shorter `COACH.md` (on hold)
  - For: every coaching session reads all of it. In a small test (2026-12-23, 3 games), a shorter draft did as well as the full one
  - Against: a cut can change how it coaches in ways that a small test doesn't show, and what is lost is hard to notice
- Not reading all of `data/knowledge/lessons.md`: for example, `lessons.py list` could show each lesson's rule and counts, and the coach would open a lesson's games only when it comes up
  - For: the file grows with every game
  - Against: the games are the examples of each lesson, so with only the rule the coach may not notice when a new game repeats it, and it wouldn't know that it missed something
- Coaching playbooks (or routines), to explore: for each kind of session, which tools help, some ways to run it and what went wrong when we tried it (some of this already exists in `COACH.md`!). "Other kinds of coaching" in `COACH.md` is already a short version
  - For: the coach would start from what worked before, so it has less to work out by itself in each session
  - For: `COACH.md` would grow less, because the rules and ideas for one kind of session can stay in its playbook. With each one in a separate file, the coach only reads the one it needs
  - Against: a playbook can turn into a script, and one written before trying the session only says what the coach already knows
  - Whatever form they take, present them clearly as IDEAS: a ledger of what worked, open to interpretation, that the player or the coach can override at will. Never steps to follow
  - Players can create their own routines too. To explore: where they are kept (in the player's own files, not in the skill, so that an update doesn't touch them) and how the coach finds them
  - Say in the README that this is possible: some example routines, and that you can make your own

## Online persistence

My games, notes and preferences should follow me to other computers and to Claude chat.

- Simplest start: a private git repo only for the study data (`data/`, all in one folder since 2026-12-28), separate from the skill. Claude chat would need something more
  - It can be `data/` itself, right where it is: this repo ignores it, so a `git init` inside makes a second repo and the settings don't change
  - To settle: does the agent commit by itself after each session, or only when I ask? And does it push, or is that up to me?
- To explore for Claude chat: a small server of my own that Claude connects to (MCP), as blunderbase has. It could hold the data and the live board, but it has to run on the internet
- For me: should the study data be in the same folder as the skill's development, or not? For now it stays there (2026-12-28), until we get to the rest of this section. Together, the coach can fix the skill while we use it (`AGENTS.md`). Apart, I'd use it as everyone else does, and my data wouldn't sit inside a public repo's folder. `folders.py --save` changes it
- A folder per tool, for example only Maia on another drive. `--dest` already installs an engine elsewhere, but then the engine tools don't find it. What works today: replacing `engines/<engine>` in the cache with a link to the other folder (a junction on Windows), as I have with Maia on E: since 2026-12-28. Would explaining that be enough?
- Maybe Git submodules, but also other sync solutions like rsync or cloud storage could be considered for keeping the study data consistent across machines.

## Packaging

- Alternately: maybe I just need to split the skill into actuall subskills instead? Wondering how this interacts with Chats. With subskills I mean just splitting things that are reached for situationally into .mds, keeping SKILL.md as the instructions we always want and the index. Note that some of these subskills might want to point to each other! Or maybe actually splitting some into skills for really really really situational ones? Putting the index in SKILLS.md might be just reinventing the concept of subskills.
  - E.g. it might make sense to have a skill that consists only of analysis, another one of only coaching, another one for theming, another one for setup, etc. etc.
- Split `DEVELOPING.md` (56 KB, and an agent has to read it before any change) into `docs-llm/`, where `INSTALLING.md` already is. An idea: the short rules, the tests and an index stay in it, the long reasons for each tool go to a `DECISIONS.md` that is read only for the tool being changed, and publishing to a `PUBLISHING.md`. The risk is that an agent skips the part it needed, and undoes something that was decided
