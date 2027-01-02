# Developing the chess-study skill

This repo is the `chess-study` skill (`.claude/skills/chess-study/`): `SKILL.md` is the guide and the index of the tools, `references/coach/` how to coach (`COACH.md` has the rules for any coaching, `REVIEW.md` and `PRACTICE.md` the two modes), `references/SETUP.md` how to set everything up the first time, `references/THEMING.md` how to change the look of the boards, `references/FILES.md` where the user's files go, `references/SYNC.md` how they follow the user to other places, `scripts/` holds the tools, in folders by use, each documented by its `--help`, and `scripts/support/` what they share. This file is for changing the skill. To use it, read `SKILL.md`.

Add a learning here when a change teaches something that applies to the next one, or to `DECISIONS.md` if it's about one tool or area, and always say **why**: what happened, or what it would cost to do otherwise. Without the reason, nobody can tell when a rule doesn't apply, or when it has stopped being true.

## Self-healing

When to do it is in `AGENTS.md`, because it comes up while using the skill. How:
- Answer the user first, unless the problem blocks the answer or makes it wrong.
  *Why:* they came to work on chess; the repair shouldn't take over the conversation.
- Find the root cause, and fix that ("Changing a rule or a tool" below). If a rule already covered it, find out why it wasn't followed instead of adding another.
  *Why:* "check the opponent's natural replies" was already in `COACH.md` when 15...Qxb5 went unexplained. It was buried in a note about a tool option.
- Prefer correcting or removing over adding.
  *Why:* a skill that only grows with each mistake ends up too long to follow.
- Try the fix on the case that failed, then tell the user what broke and what you changed, and leave it uncommitted for their review. If the fix is large or changes how they are coached, propose it first.
  *Why:* a repair can be wrong too, and a silent one can't be reviewed.
- A one-off slip needs no rule. Correct it and move on.
  *Why:* a rule for something that won't happen again hides the ones that matter.

## What belongs in the skill

- **The skill is for everyone, not for the user who develops it with you** (the user's rule, 2027-01-01). Decide for all the people who may use it: beginners and strong players, any speed, Lichess or Chess.com, any system that the skill supports, with or without a graphics card, in a terminal or in a chat app on a temporary machine, with any agent. The user's games and computer are one sample, handy to try things on. Before you turn something down or choose a default because of what you measured there, ask who else would get another result. Test it with other people's data, look up what you can't test, and say what is left unknown. **Never conclude from the user's computer what is faster or better on everyone's: we don't know how theirs fares.** What depends on the computer is an option that `benchmark_engine.py` measures on each one, and a default for before that needs a reason that holds without our timings, such as the size of the download. What only this user wants goes in `data/knowledge/`.
  *Why:* it's easy to slip into, because the user's files and computer are the ones at hand. On 2027-01-01, Claude judged a network that knows the clock by the user's reviews, and smaller copies of Maia-3's networks by the user's processor and GTX 1060. It nearly passed over what would help others the most: a lighter way to run Maia, for temporary machines and for Macs where it doesn't work today. The next day, with this rule already here, it timed that lighter way on the user's processor and proposed it in place of PyTorch for "everyone without an NVIDIA card", AMD cards included. It did list what it hadn't tested, but under a conclusion for everyone, which a list doesn't make right.
- **The skill is a belt of general tools, not an answer for every case** (the user's choice, 2026-12-30). It should be easy to reach for and to combine: an agent with a new question picks the tools that help and writes a short script for the rest. Such a script is how it's meant to work, not a gap to fill. The line is repetition: what is needed once is a script, and what is needed again and again is a tool. If a script does by hand what a tool already does (reading the games, replaying moves, talking to an engine), find out why it wasn't used: maybe it can't give its data to a script, or wasn't found.
  *Why:* nobody can foresee every question, and a language model adapts to each one. A tool for each would make the skill longer to read and still not cover the next. Claude had proposed adding to `player_games.py stats` the score that the ratings predict in each opening, because one analysis had needed it. That could make sense if it keeps coming up, but not for a single time.
- **Tools don't look for ideas.** A tool may count, list or look something up, or run the engine. Finding tactics, plans and causes is Claude's job.
  *Why:* the tools' conclusions were often wrong while their facts were right. Of the captures `inspect_position.py` called winning, 23% were mistakes compared with the best move, and so were 41% of its safe forks. It listed ...cxb5 as winning a knight when a pin made it lose.
- **Tools give the coach abilities; they don't decide how to coach.** When to speak, whether to stop after a mistake, when to hint: Claude chooses that for the moment, and the user can ask for something else in their own words. Don't turn it into modes, settings or defaults. `COACH.md` can suggest things to do, as long as it says that they are neither rules nor the whole list.
  *Why:* adapting to the person is what a language model is good at, and a setting takes that away. Reviewing other chess tools (2026-12-26), Claude kept proposing their settings as features, such as a choice of how often the coach speaks.
- **A search that misses something is worse than no search.** Remove it; a warning label isn't enough.
  *Why:* its silence reads as "nothing there", so Claude stops looking. With no search, Claude knows the looking is still to be done. `motifs.py` found only 26 of 48 pins and 13 of 46 discovered attacks, even when given the solution, and printed `-` for the rest.
- **Every list is complete for what its heading says**, and says what it leaves out. List everything rather than filter by "useful", and never print "none" for something that wasn't checked.
  *Why:* a filter is a hidden judgment, and a false "none" can't be noticed. The pin list dropped the pins it thought didn't matter; when a side was in check, the other side's captures showed as "none"; `explorer.py --deviation` could say 0 games for any move outside the top 10.
- **Add what is needed, not what might be.** Something we can tell will be needed soon counts as needed, even if nothing needs it right now; something that only **could** be useful doesn't. Which of the two it is, is a value judgment, case by case: say what you think and why, and settle it with the user.
  *Why:* the rule is against piling up things that nobody ends up using. Asked what was missing for coaching, Claude proposed training routines that nobody had needed yet, and the user turned them down. The one real gap was what had already been done by hand: openings and endgames over the whole history, now in `player_games.py stats`. Playing positions out against the engine waits for the same reason, and so did loading puzzles until the user gave a question that needed it (`puzzles.py`, 2027-01-01). But waiting can be wrong too: Claude wanted to hold back passing a move and taking a piece off on the live board until a lesson needed them (2026-12-27), when it was already clear that lessons would. And a missing tool is seldom missed, because Claude works around it without noticing.
- **Don't write down what Claude already knows, or what its environment tells it**, such as definitions of tactics, textbook plans, or where an app has its settings. Write what can't be known or guessed: which Lichess puzzle names exist, what a tool leaves out, a measured limit.
  *Why:* it costs context and adds nothing, and it invites fitting a textbook plan to the position. `strategy.md` was written from general knowledge, and wasn't opened for the next positional question. An app's settings also move, and the app's own message is updated with them.
- **Tell the agent what to achieve and what is easy to miss, not which steps to follow** (the user's choice, 2026-12-29). This goes for everything written for agents, `docs-llm/` included. Give the goal, the reason, and the gotchas that nobody would guess, such as "afterwards, turn on X if it's still off, because...". For how it's done in someone else's program (its menus, its commands), have the agent look up the current documentation. Give exactly only what is ours, because we change it together with the docs: our tools, names and folders.
  *Why:* language models are good at filling in the steps, and steps go out of date without anyone noticing, while a goal survives. The first `INSTALLING.md` had every command. Each test with a fresh agent found another case without one (an older version, one project only, a copy from the Claude account), and it was growing with each.
- **Don't write down the project's current figures**, such as a file's size or how many tools there are (the user's choice, 2026-12-29). What was measured on a date, as the reason for a decision, is fine, and so is a limit that a test checks.
  *Why:* they are wrong after the next change, and nobody notices. Whoever needs one can measure it.
- **Look, explain, then check.** The docs should ask for an explanation from the position first, and use the tools to test it.
  *Why:* starting from tool output limits the explanation to what the tools can name. The old rule "name a theme only when a tool shows it" would have ruled out the overloaded queen that explained a line. The analysis that inspired the positional tools was itself mostly reasoning, not tool output. On 2026-12-25 the user asked for an opinion on a position they had set up as a joke. Claude gave Stockfish's answer and missed the joke. Answers must still be checked with the tools, but not come only from them.
- **Prompts are fine; searches aren't.** The table of causes in `references/coach/REVIEW.md` stays.
  *Why:* it doesn't claim to have looked for anything. It makes Claude show evidence before saying why the user made a mistake.

`motifs.py`, `strategy.md` and `eval_position.py --character` were removed on 2026-12-23 (`f65ba2e`) for these reasons. Don't bring them back under another name.

## Where things go

- How a tool works and its limits: the docstring at the top of its script, which `--help` prints whole. `SKILL.md` only has the index: what each tool is for, and what must be known before running it (a limit that could mislead, "ask before downloading").
  *Why:* it used to be written in both, and Claude read both. In an A/B test (2026-12-23, 15 jobs, one run each) the index did as well: 15 of 15 right, and every `--help` was opened before use. It saves tokens only when few tools are needed; with 12 it cost slightly more, so keep the help texts short. The entries grew back little by little, so on 2026-12-29 what the help also said was taken out again. With Opus in Claude Code, agents reached for the same tools as before in 6 scenarios (`evals/`, one run each). Before adding to an entry, see whether it belongs in the help.
- A guide that only some sessions need goes in `references/`, the name that the [skill format](https://agentskills.io/specification#references) gives it, and `SKILL.md` names each one (the user asked for a folder, 2026-12-29). `skills/` or `subskills/` would suggest skills of their own, with a `SKILL.md` each.
- What could mislead whoever uses a tool goes in a few lines at the top of its docstring, under "Read first:", and only there. `support/helptext.py` prints them above the options. What only one subcommand needs goes in that subcommand's own help.
  *Why:* agents print only the beginning of a `--help`. On 2026-12-29, Sonnet in Claude Code cut it in 243 of 270 calls, nearly always with `head -30` or `-40`, and lost part of it in 218. The warnings were in the notes at the end, so they were the first to go. With them above the options, the agents saw all of them in every help that they opened, against about a sixth before (review, quiz, play and one move, 2 runs each). `SKILL.md` also asks to print the help whole: both reviews then did, for all the tools, but in shorter tasks most agents still cut it, so keep the block at the top.
- How to coach anyone: `references/coach/COACH.md` for what holds in any coaching, and one guide for each mode: `references/coach/REVIEW.md` to look back at games, `references/coach/PRACTICE.md` to do something now (the user's design, 2026-12-29). `SKILL.md` names both modes in the words that people use ("quiz me", "let's play it from here"), and says to read one file at a time.
  *Why:* it was one file of 45 KB, and agents missed most of it. Claude Code cuts a command's output at about 30 KB, so printing it whole gave them 2 KB, and some carried on with that. With the same wording in `SKILL.md`, one file against three, 8 runs each with Sonnet: the part they needed was read in 5 of 7 (one never loaded the skill) against 7 of 8, "Honesty" in 2 against 7, and the reviews got 8 of 21 points against 14, graded blind. Reviews cost about 40% more tokens, partly because the guides do get read. The wording mattered even more: while `SKILL.md` only said "when the user wants to learn", none of 8 agents asked to play opened a guide, whatever the files. Keep each file well under 30 KB, and don't split further without a test: a version with Socratic coaching in `PRACTICE.md` left it unread, because helping them find their mistakes is still looking back at a game.
- Changing how the boards look: `references/THEMING.md`, and only there (the user's choice, 2026-12-29). Few sessions need it, and the others shouldn't pay for it.
- Which folders to use, and the names and formats of what is saved: `references/FILES.md`. `SKILL.md` keeps when to save, when to read `references/FILES.md`, and the rules that do harm if they are missed (never choose between two folders with chess, ask before keeping the notes of a temporary machine).
  *Why:* a quick question needs none of it, and `SKILL.md` had grown to 30 KB. A rule that must not be missed stays in `SKILL.md`, because an agent that never thinks of saving never opens `FILES.md`.
- How the user's files follow them to other computers and chats: `references/SYNC.md`. `folders.py` leads to it when it sees signs of a temporary machine, waiting changes, or a `data/` shared with git.
  *Why:* most sessions run on one computer and need none of it.
- A guide apart from `SKILL.md` needs something that leads the agent to it at the right moment: a line in the list of guides isn't enough. For `references/FILES.md` it's `folders.py`, which every session that saves runs, and which ends by saying to read it. Test such a guide also when nothing else forces the agent to open it.
  *Why:* measured on 2026-12-29 with Sonnet in Claude Code. When the folders still had to be chosen, the 7 agents that saved had all read `FILES.md`, and it looked fine. When they were already chosen, which is the usual case, none of 18 did. With the reminder in `folders.py`, 4 of 4 read it whole before their notes, and saved as much and in the same places as 4 with the old `SKILL.md`. For a question about one move, 2 of the 3 that saved the game read part of it. The user suspected it before the test showed it.
- What to do when a tool fails: the tool says it when it happens, as `check_network.py` does for a blocked site. Don't move it from the docs to a `--help` (the user's concern, 2026-12-29).
  *Why:* a `--help` has to be asked for, so it's easy to miss. The output of a tool that has just failed can't be.
- A tool that waits, retries or takes more than about 10 seconds says so while it happens, on stderr, with how far it got and how long is left if it can tell: `support/progress.py` (the user's concern, 2027-01-01). Try it through a pipe, not only in a terminal.
  *Why:* otherwise whoever waits has to guess. `measure.py` worked for 40 minutes in silence, so Claude told the user that Chess.com had probably refused it, from the dates of its files. `game_databases.py` did show its progress, but only in a terminal, where no agent looks.
- One skill, with guides for what only some sessions need, and not several skills.
  *Why:* nearly every session needs the same basics, so an agent would have to load two or three skills instead of one, and each has a description that is in every conversation. What bundles several skills for installing (plugins) differs between agents, and one folder works in all of them (2026-12-29). Skills can load each other (tried in Claude Code), so this could change if there were a second product on the same tools, such as one for teachers.
- Setting up, for someone who wants everything ready on a computer where files stay: `references/SETUP.md`, and only there. Whoever asks a question about chess gets help with that, on any machine, with only what it takes: `SKILL.md`, "What this person needs now". There, the agent weighs how much of a good answer it can give now, whether a download is worth it to this person, and how long they would wait. Keep it as judgment, with reasons and examples: each time it became a rule ("answer first", "ask for the engine first"), it was wrong in some other case. The setup is only offered (the user's choices, 2026-12-28). `SKILL.md` says when to read it, and keeps the index of the setup tools and what holds on any machine ("never without asking"). It is written for the agent: what to find out, what to settle with the user and why, never commands or steps for the user (the user's choice, 2026-12-28).
  *Why:* most sessions don't need it, and when to offer each download was spread over `SKILL.md` and the tools' help. The agent can do all the work, so the user should only have to say what they want.
- What the skill offers, for the people who use it or are thinking about it: `README.md` (the user's request, 2027-01-02). Write it for someone who plays chess and may not program. **Keep it up to date in the same commit as a change** that alters what they can ask for, what they need, how they install or update it, what they can download and its size, or where their files are. Most changes alter none of that, so they don't touch it. When you do, see what it makes unnecessary: correct or remove before adding, and prefer replacing an example to adding one. Leave out what the agent handles or tells them when it comes up, such as builds, internal files and the names of tools.
  *Why:* features kept adding lines of their own to it. By 2027-01-02 it listed the files inside the cache and the builds for each graphics card, and still said that an engine was needed and that the agent always asked before installing one, after both had changed. It hardly mentioned playing, quizzes or converting ratings.
- Installing the skill: `README.md` for people, and `docs-llm/INSTALLING.md` for the agent they ask to do it. `docs-llm/` is for what an agent needs to know about the project from outside the skill, so it isn't packaged. The README has the exact steps, because people want them. The guide has goals and gotchas, and sends the agent to the current documentation.
  *Why:* the README's prompt used to send the agent to one section of a 16 KB page written for people, which couldn't say what an agent has to watch for: a second copy, an installer that waits for an answer, how to check the result (2026-12-29).
- How to change the skill: this file, and `DECISIONS.md` and `PUBLISHING.md` for when they are needed. `AGENTS.md` only has what is needed while using it.
  *Why:* `AGENTS.md` is loaded in every session here, coaching ones included, and an `@DEVELOPING.md` import in it would be too.
- `CLAUDE.md` only imports `AGENTS.md`: write the instructions there.
  *Why:* other agents read `AGENTS.md`, and two copies would drift apart. Claude Code reads `AGENTS.md` by itself only since 2.1.277, and not in every session, so the import stays.
- `data/knowledge/preferences.md`: only what this user wants from the coaching, and how they like it.
  *Why:* `data/knowledge/` isn't in git or in the packaged skill, so a general rule put there is lost to everyone else. It happened with "don't link lines with a skipped move" and "coach in the chat".
- What the user struggles with: `data/knowledge/lessons.md`, in their words, without adding "most" or "especially".
  *Why:* a struggle is something to learn, not a preference about how to be taught. The user rejected those words because they struggle in several ways: they were a guess written down as a fact.
- Scripts go in a folder by what they are used for: `setup/`, `platforms/` (Lichess and Chess.com), `engine/`, `position/`, `coaching/` (what the user sees, and the lessons), `scripting/` (for scripts that the agent writes), and `support/` for what isn't run by hand. None directly in `scripts/`, and no two with the same name (the user's choice, 2026-12-28).
  *Why:* 26 files in one folder didn't show what each is for, nor which ones aren't tools. They import each other across folders, by name, so each one puts all the folders in `sys.path`.
- What tools in several folders need goes in `support/`, not in one of them: connecting to sites is in `network.py`, and which engines there are and how to start them in `engines.py`. An installer or a downloader has only its own steps. The exceptions are `engine_server.py`, whose state `chesskit.py` and `engine_relay.py` read, and `eval_many.py`, which `benchmark_engine.py` measures.
  *Why:* both used to be in `fetch_game.py` and `install_engine.py`, so asking about a position loaded the installer, which loaded the game downloader.
- Only the list in `SKILL.md` gives a tool's folder. Everywhere else, its name is enough, except in a command to copy.
  *Why:* the folder would be repeated in hundreds of places, and would be wrong in all of them after a move.
- One place per fact, and no file too small to stand alone.
  *Why:* copies drift apart, and a tiny file is one more thing to remember to open. That is how `themes.md` ended up inside `COACH.md`.

## What is already decided

`DECISIONS.md`, next to this file, has the decisions about each part, with what was measured and what was turned down. **Before you change something in one of these, or propose something new there, read its section.** If you can't tell which one, search it for the tool's name. These are only the rules that are easiest to break:

- **Searching games** (`player_games.py`, `toolkit.py`, `cqli.py`, `game_databases.py`): the PGN files are the source, with no database and no faster reader of our own. No game is left out unless the search says so. Nothing may need CQLi.
- **Puzzles** (`puzzles.py`): by rating they come from Lichess's dataset on Hugging Face, and by theme from Lichess first. None are shipped or downloaded.
- **The user's files** (`folders.py`, `paths.py`): the tools never choose or guess between two folders with chess, and `folders.py` reports facts without deciding.
- **Engines** (installing, using and measuring them: `install_engine.py`, `benchmark_engine.py`, and all that ask one, such as `eval_many.py` and `analyze_game.py`): none is the default, they come from `install_engine.py` and not from a package manager, and the tools take them all in the same way.
- **The boards** (`live_board.py`, `render_board.py`, `web/`, themes): the conversation stays in the chat, only Lichess's marks are used, positions come from a tool and never from the agent's head, and without a theme everything looks like Lichess.
- **Links** (`links.py`): the position before the move stays inside each board link, and no other position is printed next to it, because agents mix them up.
- **Libraries**: the tools need no package besides python-chess, which comes with the skill, unchanged. What is shipped must have a license that the GPL accepts.
  *Why these are apart:* they were most of a file of 56 KB that had to be read before any change, and a change needs one or two of them (2026-12-29).

Versions, pull requests and releases, and what people see in the apps, are in `PUBLISHING.md`. Read it before you publish, or change the icon or the plugin's files.

## Changing a rule or a tool

- **Fix the root cause, not the case that showed it.**
  *Why:* a narrow rule only prevents the same mistake in the same place. 15...Qxb5 went unexplained because the line was read as the engine reads it, not as the user would. The first fix, "check for captures at the end of a line", would have missed the same problem in the middle of one.
- **Say what you think, including when you disagree.** Argue the other side before agreeing.
  *Why:* the user is testing an idea, and an echo gives them nothing to test it against. The plan for `motifs.py` changed twice in two messages just by following their hints, until they pointed it out.
- **Measure before claiming a gain**, and drop the feature if there isn't one.
  *Why:* plausible ideas often fail. Showing Stockfish's win/draw/loss chances only repeated the eval, and keeping an engine running helped far less than the first, unfair test suggested. Every feature kept has to be read and maintained.
- **Look in python-chess before writing chess code by hand.** It already reads PGNs, plays the moves, draws boards, runs engines and reads endgame tables.
  *Why:* `player_games.py stats` got its own PGN reader, which was no faster than `chess.pgn` with a visitor and was one more thing to maintain. It was replaced the same day.
- **Not every question needs a test.**
  *Why:* whether something belongs in the skill is often settled by thinking about how it will be used. The user stopped a round of measurements for this reason.

## Unit tests

`tests/` has one `test_<tool>.py` per tool. Run them all from the repo root, about 13 s: `python -m unittest discover -s tests -b`.

- **Every fix and every new feature comes with a test, in the same commit.** For a fix, see the test fail before the fix. Don't commit with a failing one.
  *Why:* on 2026-12-23 a review found 15 bugs in tools that had been used for days, all in cases nobody had run: a game that ends in mate, a connection that drops, a new user. Writing tests for the rest found three more, one of them `--since 2026-1-1` quietly dropping 770 of 812 games.
- No real engine, network or user files: `helpers.py` has stand-ins for the engines (`fake_engine.py`) and for a web server, and `TempDirTest` runs each test in an empty folder. It also sets $CHESS_STUDY_DATA and $CHESS_STUDY_CACHE, so import it before any tool: otherwise the tests would use the folders in this computer's settings.
  *Why:* the tests must be quick and give the same result anywhere, and `data/games/` and `data/knowledge/` can't be recovered if a test overwrites them.
- No test opens a browser, so after changing `web/`, try the page in one: drag a piece, draw an arrow, ask, and make the window narrow.
  *Why:* every server test passed while the user's arrows vanished after each question (Chessground forgets them when it's given a position). Only a screenshot showed it.
- They don't replace trying the change for real, on the case that failed.
  *Why:* the stand-ins do what we think Stockfish and Lichess do. That Lichess writes castling as `e1h1` was only found by asking Lichess.
- GitHub runs them on every push and pull request (`.github/workflows/test.yml`), on Linux and Windows, with the oldest Python that `SKILL.md` promises and the newest.
  *Why:* they had only run on one Windows machine with one version of Python and python-chess, and three tests failed with an older one. macOS is left out for now, so nothing is tested there: its jobs waited over five minutes for a machine (2026-12-23) when the others took about one, and releases wait for every job.
- `test_docs.py` checks the docs against the tools: scripts, options and sections that they name must exist.
  *Why:* `SKILL.md` promised a `--line` that `render_board.py` didn't have.
- They live outside the skill's folder.
  *Why:* everything in it is packaged and shipped.

## Evals

An eval gives a request to a fresh agent, and shows whether the skill's words work: does it find the right guide, and do what it says? Unit tests can't tell, because they only run the code. And you can't either: you know what you meant, and a fresh agent has only what is written.

They are in `evals/`, outside the skill so that nobody installs them: `evals.json` (in the [format of Agent Skills](https://agentskills.io/skill-creation/evaluating-skills), with what a good answer needs), and `triggers.json`, messages that should load the skill and messages that shouldn't. `evals/run.py --help` says how to run them.
*Why:* on 2026-12-29 the same requests were rewritten for each test, in a temporary folder, and the next session would have started from nothing.

- **Add one when** a single message is enough to see the behavior, the result can be checked against something (the files it left, the position, a tablebase), and a later change to the docs could break it without anyone noticing. The best reasons are that it already went wrong in a real session, and that a mistake would do harm: notes lost, an answer given away, something installed without asking.
  *Why:* each one has to be kept, run and graded, so one that would never fail only costs.
- **Use something else when** the code decides it (a unit test), you only need to find something out once (try it, and write the result in `DECISIONS.md`), or it depends on a whole conversation, a real app or a real connector (the user tries it: put it in `TODO.md`).
  *Why:* a run is one message, on this computer, with stand-ins. It can't show whether playing with the coach feels right, nor what Google Drive really does.
- **Run the ones that your change could affect** when you change what an agent reads: a guide, `SKILL.md`, a tool's `--help` or its messages. Not all of them, nor for every change. They use up the user's plan: ask first, unless they have asked for the test, and say how many runs.
- **The request says the situation, not what you hope to see.** `syncgit` never mentions git. *Why:* an agent that is told what to do shows nothing about the skill.
- Most are what a real user asked in past sessions. They are public, so leave out who asked, and use games of other people or of well-known players. Check the facts in `expected_output` with the tools, because the answers are graded by them.
- **Keep real things out of reach,** and look afterward at what changed. *Why:* the agents are real ones, on the user's computer. Until 2026-12-30 they could use the GitHub login there, which can change the user's repositories, and nobody had noticed. The same day, one looked for notes in the home folder, and read the user's real ones in a ZIP in their downloads, so its run said nothing about someone without notes. `evals/guard.py` now gives the agent an empty home folder, and refuses the places of the user's that a command names or that its Python opens. It's simple on purpose (the user's choice): Docker or `bubblewrap` in WSL would close what is left open, but they need another login to Claude and more to install.
- One run that passes shows that the skill can work, not how often it does. To know whether a rule is needed at all, or which of two wordings works better, give the same evals to both versions: "A/B testing a change", below.
- They go one at a time, unless they use neither Lichess nor an engine, as most of the `sync` ones: `--together` (the user's choice, 2026-12-30).
  *Why:* each run has its own folders, but they share the computer and its connection. Lichess refuses many requests at once, and engines that run together see less in the same seconds, which changes the answers.

## A/B testing a change

To find out whether a tool or a piece of documentation earns its place, give two subagents the same task, one with it and one without. If the one without it does as well, remove it.
*Why:* this tests whether it's **needed**; checking its output only tests whether it's correct. It settled `motifs.py` after arguing had gone back and forth: both agents found 14 of 14 moves, and their explanations were as good.

The evals ("Evals", above) are ready-made tasks for this, and `evals/run.py` can give them to several versions of the skill, or to none. What it says there about running them holds here too. If a test needs a new request that would be worth repeating, add it to them.

- Same prompt, positions and engine limits; also bar other tools that give the same information. *Why:* otherwise the result can't be put down to the thing under test.
- Use tasks with an answer key, such as Lichess puzzles (they come with solutions and themes), plus a few positions from real games. *Why:* the key keeps the grading honest; the real positions show whether it matters in actual use.
- Hide the key, and forbid saved reviews, the web and other files. *Why:* the reviews in `data/games/` contain the answers.
- Decide for each test what the agents can reach besides the prompt: their own memory (what they keep between conversations, apart from the skill's files), the user's settings and chess, the real home folder. Turn the memory off if it would only get in the way, and leave it on if how it works with the skill is part of the question. Afterward, look at where they really wrote.
  *Why:* it changes the result without being in the prompt, so it's easy to miss. In the first test of splitting `SKILL.md` (2026-12-29), 7 of the 8 agents asked to remember a game wrote to their own memory, with both versions. Five of them saved nothing with the skill, which looked like a failure of the skill. The notes also ended up in the user's real home folder.
- Start with the shortest test that shows the problem with the current version, and stop each version as soon as it has clearly failed or passed. Run again only what is still unclear. When only one step goes wrong, test that step: give the agent the tools' output in the prompt, and let it do the rest.
  *Why:* batches of 8 whole reviews ran for a quarter of an hour each, for versions that had failed in the first two or three (the user's request, 2026-12-30). A prompt with the tools' output showed the same mistake, links copied wrong, in a minute and a half.
- Decide beforehand what result would change your mind. *Why:* afterward, any small difference can be made to support what you already thought.
- Grade blind: shuffle, judge, then reveal who wrote which. *Why:* you already have an opinion about which should win.
- Ask each agent what misled it. *Why:* scores don't show it. The agent using `motifs.py` reported that it called a plain queen trade a fork.
- Say what the test doesn't show. *Why:* one run each on 18 positions only supports a clear difference, and agents who are told there is a strong move will look for one.

## Working with the user

- One change at a time: show it, wait for the review, and commit only when they say so.
  *Why:* they review every change, and their review often changes it.
- `TODO.md` is a live document: keep it up to date as you go. In the same commit as a change, remove what it finishes, cut a partly done entry down to what is left, and correct what it made out of date. Leave the user's own edits to the file out of the commit unless they ask.
  *Why:* the file then lists only open work, and the history shows which change closed what. An entry left behind gets proposed or built again. Other edits are theirs to commit.
- Large downloads and benchmarks are optional, and always asked for first.
  *Why:* the skill also runs on temporary machines, where a 1 GB download or a 3-minute benchmark is thrown away. So it also needs good defaults without them.

## Practical

- In a clone without a settings file, run the tools from the repo root.
  *Why:* that is where they then find `data/` and `.cache/` (`folders.py` says which are in use). Neither is in git, so what is lost in `data/` can't be recovered.
- Linux line endings (LF) everywhere. `.gitattributes` sets it for git; in Python, write with `newline="\n"`.
  *Why:* on Windows, Python writes CRLF by default, and git hides it by converting on commit. Seven files had drifted to CRLF in the working copy, and multi-line edits written with LF then failed to match in them.
- Soft wrapping in Markdown files: don't break lines inside a paragraph or a list item. Only a *Why:* starts its own line.
- American spelling everywhere: docs, output, comments, names in the code. The exceptions are names that aren't ours, such as python-chess's `engine.analyse()`.
  *Why:* the user asked for it (2026-12-27). Claude had written it all in British spelling, next to code and Lichess terms that use the American one ("color", "judgment").
- On Windows, start background programs with no console window.
  *Why:* the engine server once opened a window on the user's screen.
- `SKILL.md`'s description is there to get the skill loaded: say what the user may want or send, not how the tools work, and don't add to it for each new tool. Before changing it, try it on messages that should load the skill and on some that only sound like it. Those are in `evals/triggers.json`. Change it for what fails in the messages without `held_out`, and use the ones with it only to check the result. If you change it because of a held-out message, that one no longer proves anything: remove its mark, and hold out new ones.
  *Why:* a description tuned until its own test passes may only work for those words. With the one of 0.3.0, Opus got every message right three times out of three, also the held-out ones (2026-12-29). Only our skill was there, so this doesn't say how it does next to other skills.
  *Why:* every session pays for it, chess or not, and nothing else in the skill can help if it isn't loaded. It had grown to 878 characters by listing the tools. In a test with Sonnet (2026-12-28, 10 messages that should load it and 6 that shouldn't), that version missed 4 of the 10, all questions that Claude thought it could answer by itself, such as whether an endgame is a draw. The one of 556 characters got all 16 right, twice. What made the difference was "use it instead of answering from memory"; "even for quick chess questions" also loaded it for trivia. On 2026-12-29 it got "play": without it, 2 of 6 requests to play didn't load it ("let's play a game of chess", "1. e4, your move"). With it, all 17 messages tried were right, 6 of them ones that shouldn't load it, such as tic-tac-toe.
- **Keep what was slow to get, and work from the copy** (the user's choice, 2026-12-30): what a site sent, what an engine answered, a large download. Save it as it arrives and before analyzing it, so that a new question about it, or a script that stops halfway, doesn't ask for it all again. Before a long job, look for what is already there, and try the script on a small sample.
  - Any folder does while you work. What another session could use goes in `.cache/<topic>/<date>/`, which isn't in git, with a few lines on what it is and how it was made. Leave usernames out if they aren't needed.
  - *Why:* asking again loads other people's servers and the user's processor and graphics card, and they wait for it. For the table of ratings, Maia had to go through 24,000 positions twice because the first run was cut off, and Chess.com ended up refusing requests. All of it was in a temporary folder until the user asked.
- `main` always has to work, published or not.
  *Why:* the version only holds back Claude Code. Claude's apps, the skills installer and a copy by hand get whatever is on `main`.
