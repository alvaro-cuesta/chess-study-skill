# Developing the chess-study skill

This repo is the `chess-study` skill (`.claude/skills/chess-study/`): `SKILL.md` is the guide and the index of the tools, `COACH.md` says how to coach, `SETUP.md` how to set everything up the first time, `THEMING.md` how to change the look of the boards, `scripts/` holds the tools, in folders by use, each documented by its `--help`, and `scripts/support/` what they share. This file is for changing the skill. To use it, read `SKILL.md`.

Add a learning here when a change teaches something that applies to the next one, and always say **why**: what happened, or what it would cost to do otherwise. Without the reason, nobody can tell when a rule doesn't apply, or when it has stopped being true.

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

- **Tools don't look for ideas.** A tool may count, list or look something up, or run the engine. Finding tactics, plans and causes is Claude's job.
  *Why:* the tools' conclusions were often wrong while their facts were right. Of the captures `inspect_position.py` called winning, 23% were mistakes compared with the best move, and so were 41% of its safe forks. It listed ...cxb5 as winning a knight when a pin made it lose.
- **Tools give the coach abilities; they don't decide how to coach.** When to speak, whether to stop after a mistake, when to hint: Claude chooses that for the moment, and the user can ask for something else in their own words. Don't turn it into modes, settings or defaults. `COACH.md` can suggest things to do, as long as it says that they are neither rules nor the whole list.
  *Why:* adapting to the person is what a language model is good at, and a setting takes that away. Reviewing other chess tools (2026-12-26), Claude kept proposing their settings as features, such as a choice of how often the coach speaks.
- **A search that misses something is worse than no search.** Remove it; a warning label isn't enough.
  *Why:* its silence reads as "nothing there", so Claude stops looking. With no search, Claude knows the looking is still to be done. `motifs.py` found only 26 of 48 pins and 13 of 46 discovered attacks, even when given the solution, and printed `-` for the rest.
- **Every list is complete for what its heading says**, and says what it leaves out. List everything rather than filter by "useful", and never print "none" for something that wasn't checked.
  *Why:* a filter is a hidden judgment, and a false "none" can't be noticed. The pin list dropped the pins it thought didn't matter; when a side was in check, the other side's captures showed as "none"; `explorer.py --deviation` could say 0 games for any move outside the top 10.
- **Add what is needed, not what might be.** Something we can tell will be needed soon counts as needed, even if nothing needs it right now; something that only **could** be useful doesn't. Which of the two it is, is a value judgment, case by case: say what you think and why, and settle it with the user.
  *Why:* the rule is against piling up things that nobody ends up using. Asked what was missing for coaching, Claude proposed training routines that nobody had needed yet, and the user turned them down. The one real gap was what had already been done by hand: openings and endgames over the whole history, now in `player_games.py stats`. Loading puzzles and playing positions out against the engine wait for the same reason. But waiting can be wrong too: Claude wanted to hold back passing a move and taking a piece off on the live board until a lesson needed them (2026-12-27), when it was already clear that lessons would. And a missing tool is seldom missed, because Claude works around it without noticing.
- **Don't write down what Claude already knows, or what its environment tells it**, such as definitions of tactics, textbook plans, or where an app has its settings. Write what can't be known or guessed: which Lichess puzzle names exist, what a tool leaves out, a measured limit.
  *Why:* it costs context and adds nothing, and it invites fitting a textbook plan to the position. `strategy.md` was written from general knowledge, and wasn't opened for the next positional question. An app's settings also move, and the app's own message is updated with them.
- **Tell the agent what to achieve and what is easy to miss, not which steps to follow** (the user's choice, 2026-12-29). This goes for everything written for agents, `docs-llm/` included. Give the goal, the reason, and the gotchas that nobody would guess, such as "afterwards, turn on X if it's still off, because...". For how it's done in someone else's program (its menus, its commands), have the agent look up the current documentation. Give exactly only what is ours, because we change it together with the docs: our tools, names and folders.
  *Why:* language models are good at filling in the steps, and steps go out of date without anyone noticing, while a goal survives. The first `INSTALLING.md` had every command. Each test with a fresh agent found another case without one (an older version, one project only, a copy from the Claude account), and it was growing with each.
- **Look, explain, then check.** The docs should ask for an explanation from the position first, and use the tools to test it.
  *Why:* starting from tool output limits the explanation to what the tools can name. The old rule "name a theme only when a tool shows it" would have ruled out the overloaded queen that explained a line. The analysis that inspired the positional tools was itself mostly reasoning, not tool output. On 2026-12-25 the user asked for an opinion on a position they had set up as a joke. Claude gave Stockfish's answer and missed the joke. Answers must still be checked with the tools, but not come only from them.
- **Prompts are fine; searches aren't.** The table of causes in `COACH.md` stays.
  *Why:* it doesn't claim to have looked for anything. It makes Claude show evidence before saying why the user made a mistake.

`motifs.py`, `strategy.md` and `eval_position.py --character` were removed on 2026-12-23 (`f65ba2e`) for these reasons. Don't bring them back under another name.

## Where things go

- How a tool works and its limits: the docstring at the top of its script, which `--help` prints whole. `SKILL.md` only has the index: what each tool is for, and what must be known before running it (a limit that could mislead, "ask before downloading").
  *Why:* it used to be written in both, and Claude read both. In an A/B test (2026-12-23, 15 jobs, one run each) the index did as well: 15 of 15 right, and every `--help` was opened before use. It saves tokens only when few tools are needed; with 12 it cost slightly more, so keep the help texts short.
- How to coach anyone: `COACH.md`.
- Changing how the boards look: `THEMING.md`, and only there (the user's choice, 2026-12-29). Few sessions need it, and the others shouldn't pay for it.
- Setting up, for someone who wants everything ready on a computer where files stay: `SETUP.md`, and only there. Whoever asks a question about chess gets help with that, on any machine, with only what it takes: `SKILL.md`, "What this person needs now". There, the agent weighs how much of a good answer it can give now, whether a download is worth it to this person, and how long they would wait. Keep it as judgment, with reasons and examples: each time it became a rule ("answer first", "ask for the engine first"), it was wrong in some other case. The setup is only offered (the user's choices, 2026-12-28). `SKILL.md` says when to read it, and keeps the index of the setup tools and what holds on any machine ("never without asking"). It is written for the agent: what to find out, what to settle with the user and why, never commands or steps for the user (the user's choice, 2026-12-28).
  *Why:* most sessions don't need it, and when to offer each download was spread over `SKILL.md` and the tools' help. The agent can do all the work, so the user should only have to say what they want.
- Installing the skill: `README.md` for people, and `docs-llm/INSTALLING.md` for the agent they ask to do it. `docs-llm/` is for what an agent needs to know about the project from outside the skill, so it isn't packaged. The README has the exact steps, because people want them. The guide has goals and gotchas, and sends the agent to the current documentation.
  *Why:* the README's prompt used to send the agent to one section of a 16 KB page written for people, which couldn't say what an agent has to watch for: a second copy, an installer that waits for an answer, how to check the result (2026-12-29).
- How to change the skill: this file. `AGENTS.md` only has what is needed while using it.
  *Why:* `AGENTS.md` is loaded in every session here, coaching ones included, and an `@DEVELOPING.md` import in it would be too.
- `CLAUDE.md` only imports `AGENTS.md`: write the instructions there.
  *Why:* other agents read `AGENTS.md`, and two copies would drift apart. Claude Code reads `AGENTS.md` by itself only since 2.1.277, and not in every session, so the import stays.
- `data/knowledge/preferences.md`: only what this user wants from the coaching, and how they like it.
  *Why:* `data/knowledge/` isn't in git or in the packaged skill, so a general rule put there is lost to everyone else. It happened with "don't link lines with a skipped move" and "coach in the chat".
- What the user struggles with: `data/knowledge/lessons.md`, in their words, without adding "most" or "especially".
  *Why:* a struggle is something to learn, not a preference about how to be taught. The user rejected those words because they struggle in several ways: they were a guess written down as a fact.
- Game history: the PGN files are the source, and statistics are calculated from them each time. No database.
  *Why:* a copy can get out of step with the files, and it would save only seconds: replaying all 5,509 games takes about 5 s (2026-12-23). If that gets too slow, add a cache that can be deleted and rebuilds itself when the PGNs change. Engine analysis is the exception: at half a minute per game, its results are saved in the game's folder.
- `player_games.py moves` prints its rows and saves nothing, and only gives the facts: no "blunder" or "endgame" labels, and no ready-made questions (2026-12-28).
  *Why:* a file or a database (SQLite) would be one more copy that can get out of step, and all 6,319 games take 39 s; the user would accept SQLite if it became very slow. Where to draw a line depends on the question. The command exists because getting the rows right is the fiddly part (increments, whose side the evals are on, forced moves), and a mistake there wouldn't show.
- `toolkit.py` is for the questions that no tool answers: it takes care of what is fiddly or easy to get wrong (reading every game once, the same position by another order of moves, patterns moved or with the colors swapped), and the question itself is a few lines of Python (2026-12-28, the user's idea). It borrows CQL's way of writing pieces and squares, but not the rest of the language. It has no `fork()` or `sacrifice()`: those are the script's to define, for the reason in "Tools don't look for ideas".
  *Why:* python-chess already has the rules, and a search for libraries found none that does the rest without a database of its own. Python can say anything that CQL can, without another language to learn or a program to install. All 6,319 games take about 20 s. If that becomes too slow, with a database of millions of games, see `cqli.py`.
  In an A/B test (2026-12-28, 6 simple questions and 5 complex ones about the user's games, one run each) it was a tie: agents with and without it got everything right, with about the same tokens and time. So it stays for convenience, and for having one tested way to read the games, not because the answers are better (the user's choice). Both agents without it had to read the tools' code to find how to go through the games. Neither used `rays`, not even for discovered attacks: remove it if real sessions don't use it either.
- `toolkit.py` reads every game with python-chess, slow as it is. A faster reader of our own was written, tested and deleted (the user's choice, 2026-12-29). Look again only if real sessions keep waiting for searches on computers where CQLi isn't an option.
  *Why:* it was 1.9 times faster (the user's 6,320 games in 7 s instead of 14), and that saves too little to have two ways of reading a game that must always agree: a mistake in ours would give wrong answers without an error, and changing the toolkit would be harder, for people and for LLMs. It gave the same games as python-chess in 4,038 real ones and some 17,000 broken at random, but only after fixing a difference that the broken ones brought up. Large collections, where the time matters more, have CQLi.
  python-chess isn't slow by mistake: it prepares for anything (a tree to edit and save, side lines, variants, odd notation), and a search needs little of that. There was no cheap part to take: keeping the boards that it makes while it reads, and finding the moves ourselves in its `begin_parse_san`, gained about 5%; our reader, but always building python-chess's normal game, 1.2 times. The rest came from building the tree only when a script asked for it, which was also the hardest part to follow.
  A board of our own, on top of that reader, only got as far as a prototype: 2.4 to 3 times faster again, with the same 153,540 positions, but without castling rights, en passant, the 50-move count or the earlier moves. It has the same problem, and more code.
- CQLi is an option, and nothing may need it: `toolkit.py` stays the normal way to search (the user's choice, 2026-12-29). `cqli.py` installs one exact version, checked by its checksum, gives it the games and passes on what it says. It doesn't explain the language: that is for CQLi's own guide for LLMs, saved next to the program.
  *Why:* it finds what `toolkit.py` finds, but some questions are too slow there: missed mates in one, in 1,832 games, took 0.4 s against 45 s, with the same 83 positions. Against it: another language, where a mistake often just finds nothing. Of the first five searches Claude wrote, three were wrong, and two of those only said "0 matches". Hence the warning. The site gives no checksums, so ours only show that a file is the one we got on 2026-12-29. The Windows and Linux programs were tried, the macOS ones weren't, so installing ends with a search that must find a mate.
  Several files are joined in a temporary one because CQLi reads only one, and with two `-i` it searches the last without saying so. Joining takes 2 to 4% of the time (1.1 s of 27 for 1.1 GB), and one run for each file wasn't faster and would sort and limit each one by itself.
- `toolkit.py` is a module that scripts import. It only runs code itself with `-c`, for quick questions (the user's choices, 2026-12-29).
  *Why:* it used to run the scripts too, with every name already in them. That saved two lines, but they weren't normal Python: an editor couldn't follow them, and sharing the work among processes would have needed an option of our own (`--jobs`, tried and never released) that gave one partial total for each process. A normal script does it with Python's `Pool` and gets a single total, in the same time.
- The user's files go in the data folder, and what the tools can get again in the cache. The docs call them `data/` and `.cache/`, wherever they are. `.dist/` stays out of both: it belongs to the skill, not to the user. The tools take these paths from `paths.py`, never written by hand, and call its `need()` before they save anything.
  *Why:* `data/` can then be backed up, zipped or put in git whole, without several GB of engines or the Lichess token. It used to be six folders, among the skill's own.
- A settings file with a fixed place says where both are, and `folders.py` writes it (the user's choice, 2026-12-28). $CHESS_STUDY_DATA and $CHESS_STUDY_CACHE go before it, and `data/` in the current folder is only used without it.
  *Why:* they used to be in the folder where the agent was started, so starting in another one hid the user's lessons. A fixed folder couldn't be on another drive, and environment variables alone would have to be set for each agent and shell. The current folder stays for the people who already had their chess there, for sandboxes that can write nowhere else, and for temporary machines.
- If the current folder has another data folder with chess, the tools that use the user's chess stop (`check()` in `paths.py`), even to read, until the user chooses. The choice is saved, so it's asked once. With two caches they carry on (the user's choice, 2026-12-28).
  *Why:* whichever one won, starting in the wrong folder would hide lessons without a word, and an answer from half of them is wrong. In a cache there is nothing to lose. Our folders are known by our files, not by their names, because stopping in a project that happens to have a `data/knowledge/` would be a nuisance.
- `folders.py` only reports what changes a decision (2026-12-28). OneDrive is in the path already, and nothing followed from the current folder having the skill in it, so both were removed.
  *Why:* the user asked what each signal was for, and those two had no answer.
- Git is a good place for `data/`, and the agent only speaks up when it would go into a repository of something else or a public one (the user's idea, 2026-12-28).
  *Why:* the first version mentioned any repository that didn't ignore `data/`, as if it were a problem. What matters is whether it's there on purpose.
- The proposed folders are Documents for the data and the system's place for local application data for the cache (the user's choice, 2026-12-28).
  *Why:* people should be able to find, read and back up their notes, and AppData hides them. The cache isn't in Roaming, which is for small files that follow the user, nor in macOS's Caches, which the system may empty.
- `folders.py` reports facts and the agent decides, with no thresholds for the space or rules for what a temporary machine is.
  *Why:* it depends on what they want to install and on their other drives, and the signs aren't proof. A tool that decided would sometimes be wrong without anyone noticing, and the user's notes could be lost.
- On a temporary machine the agent asks whether the user wants a ZIP of their notes, and only makes it if they say yes. It doesn't ask for one from an earlier chat (the user's choices, 2026-12-28).
  *Why:* it's for the user to choose. Told to "offer" a ZIP, the agent handed one over in the middle of the lesson. Told to ask, it asked, but then took "remember this too" as a yes. Asking every new chat for an old one was tried and removed: whoever has a ZIP chose to make it and knows to bring it, and to everyone else the question makes no sense.
- The Lichess token goes next to the settings, and `machine.json` in the cache (2026-12-28).
  *Why:* the cache can be on a drive that other people use, and the benchmark is about the computer: in `data/` it would follow the user to another one.
- Scripts go in a folder by what they are used for: `setup/`, `platforms/` (Lichess and Chess.com), `engine/`, `position/`, `coaching/` (what the user sees, and the lessons), `scripting/` (for scripts that the agent writes), and `support/` for what isn't run by hand. None directly in `scripts/`, and no two with the same name (the user's choice, 2026-12-28).
  *Why:* 26 files in one folder didn't show what each is for, nor which ones aren't tools. They import each other across folders, by name, so each one puts all the folders in `sys.path`.
- What tools in several folders need goes in `support/`, not in one of them: connecting to sites is in `network.py`, and which engines there are and how to start them in `engines.py`. An installer or a downloader has only its own steps. The exceptions are `engine_server.py`, whose state `chesskit.py` and `engine_relay.py` read, and `eval_many.py`, which `benchmark_engine.py` measures.
  *Why:* both used to be in `fetch_game.py` and `install_engine.py`, so asking about a position loaded the installer, which loaded the game downloader.
- Only the list in `SKILL.md` gives a tool's folder. Everywhere else, its name is enough, except in a command to copy.
  *Why:* the folder would be repeated in hundreds of places, and would be wrong in all of them after a move.
- `support/maia3_uci.py` and `support/maia3_many.py` stay, although the tools are for any engine.
  *Why:* Stockfish and Leela are programs that already say all we ask of them. Maia-3 is a Python package, with an environment of its own, whose program gives the order of the likely moves but not their chances (`maia3_uci.py` adds them), and takes one position at a time (`maia3_many.py` takes hundreds). They are what lets the tools treat it like the others.
- One place per fact, and no file too small to stand alone.
  *Why:* copies drift apart, and a tiny file is one more thing to remember to open. That is how `themes.md` ended up inside `COACH.md`.

## Changing a rule or a tool

- **Fix the root cause, not the case that showed it.**
  *Why:* a narrow rule only prevents the same mistake in the same place. 15...Qxb5 went unexplained because the line was read as the engine reads it, not as the user would. The first fix, "check for captures at the end of a line", would have missed the same problem in the middle of one.
- **Say what you think, including when you disagree.** Argue the other side before agreeing.
  *Why:* the user is testing an idea, and an echo gives them nothing to test it against. The plan for `motifs.py` changed twice in two messages just by following their hints, until they pointed it out.
- **Measure before claiming a gain**, and drop the feature if there isn't one.
  *Why:* plausible ideas often fail. Showing Stockfish's win/draw/loss chances only repeated the eval, and keeping an engine running helped far less than the first, unfair test suggested. Every feature kept has to be read and maintained.
- **Look in python-chess before writing chess code by hand.** It already reads PGNs, plays the moves, draws boards, runs engines and reads endgame tables.
  *Why:* `player_games.py stats` got its own PGN reader, which was no faster than `chess.pgn` with a visitor and was one more thing to maintain. It was replaced the same day.
- **python-chess comes with the skill, in `scripts/vendor/`, unchanged** (2026-12-28), and the tools need no other package. Update it when a new version has something we need, not each time one comes out (`vendor/README.md` says how). For another library, do the same only if it's small, in pure Python, and with a license that the GPL accepts.
  *Why:* with `pip`, each computer had the version of the day (2.0, 2.1 and 1.11 at once), shared with the user's other programs, and each new chat had to install it. `uv` and a `venv` also fix the version, but need the network and one more step, which is too much for one library of 200 KB. Maia-3 has a `venv` because PyTorch is big and different on each system.
- **Libraries looked at and turned down** (2026-12-23). Look again only if the reason has changed:
  - `berserk` (Lichess) and `chess.com`, for downloads: they add dependencies to tools that need only the standard library, and the sync, the error messages and the files would still be ours.
  - `stockfish` on PyPI: it controls an engine that is already installed, but doesn't install one.
  - `psutil`, for CPUs and memory: in a container it reports the host's, which is the case `machine.py` was written for.
- **Offer an engine only if it helps to study in a way that the ones we have don't** (2026-12-27).
  *Why:* each one is more to maintain and one more choice for the coach. Being able to download one doesn't force anyone to use it, but it should add something. We started with 13 and cut back.
- **Engines chosen, and why** (2026-12-27):
  - Stockfish: the strongest, free, and the one Lichess analyzes with, so the evals can be compared.
  - Maia-3: the only one that says what people of a rating would play, with the chance of each move. That gives the user an opponent like the ones they meet, also where Lichess's database has no games, and tells which mistakes are normal at their level. Tried on 8 of the user's missed moves: some were slips that most players of their level avoid, and others are still common at 2100.
  - Leela (`lc0`): the least like Stockfish, because it learned by playing itself, and the only one that can use a graphics card for a strong search. It stays because some people will prefer it, it's optional, and little of the code is only for it: not because it finds plans that Stockfish misses. We looked for that (2026-12-28) on 37 balanced, quiet positions from the user's games, one per game, chosen by fixed rules. If its move had been sound and outside Stockfish's top five (10 million positions) in a quarter of them, that would have counted as helping. It never was: 21 times it was the first choice, 16 times another of the five, and at most 1.3 win% points worse. Its plan was clearly another one than in Stockfish's line for the same move in only 2, by Claude's reading. The NVIDIA build on a GTX 1060 saw 11 times more than the CPU, about 3,000 positions in 4 s, and changed the move in 7, with the same totals. Not tried: whether its lines help a person to understand. An earlier check on 6 of the user's clear mistakes said nothing, because there the engines were bound to agree.
- **Engines turned down, and why** (2026-12-27). Look again only if the reason has changed:
  - Patricia (attacks and sacrifices): it was in, as practice in defending, on the condition that it attacked more than Maia-3 does. It didn't: in 6 quick games with both set to 1600, it gave check on 7% of its moves against 12%, and put less pressure on the king. It won 4 of 14 games in all. Full strength and higher ratings weren't tried in games. It also ignores a limit in nodes, prints text that isn't UCI, and can list the same move twice.
  - Theoria (Stockfish's search with a network taught by Leela's games): it was in as Leela's alternative for computers without a graphics card. In a trial on 10 quiet positions (2026-12-27) it chose Stockfish's move in 9, so it hardly gives a second opinion, and Leela did well enough on a CPU. It was a small test, with Stockfish as the judge. It also has no download for macOS.
  - Reckless, PlentyChess, Viridithas, Berserk and Obsidian: strong, but Stockfish does the same and better. If one disagreed, we would give Stockfish more time and believe it.
  - Rodent III, IV and V, Velvet, ShashChess, OpenTal and Mischa: personalities and styles are for sparring, not for studying. The user plays people of their level, which is Maia's job, and "Petrosian" is one author's idea of Petrosian: to learn from him, study his games. If the user ever wants a sparring partner for fun: Rodent III has about 40 personalities, IV has Tal and a Mac program, and V has 7 with a rating to set. Velvet also works on a Mac.
  - Maia (the first one) and Maia-2: Maia-3, by the same team, replaces them.
  - Komodo Dragon: no longer sold, and its downloads are gone from its site.
  - LeelaQueenOdds: only for games where it starts without its queen, and it needs its own build of lc0. It can be played on Lichess.
- **Engines come from `install_engine.py`, not from a package manager** (the user's choice, 2026-12-28), even where GitHub refuses the download.
  *Why:* we want to control which version is used. In two Claude chats, the agent installed Stockfish with `apt` when GitHub refused, and that is whatever version the system has (16, when ours was 19). In one of them it didn't say so, and the user believed that our installer worked there.
- **`engines.py` knows one release of Stockfish, with the checksums of its files, for when GitHub refuses the list of releases** (2026-12-28). It's only for a first install, because it could be older than what there is. When a new Stockfish comes out, update `known` with the names and SHA-256 that GitHub shows in the release.
  *Why:* Claude's chats refuse GitHub's API for repositories that aren't attached to the chat, and nobody without write access can attach Stockfish's, but the files themselves download. The addresses aren't guessed from the version, because the names change (`stockfish-ubuntu-*.tar` until 18, `stockfish-linux-*.tar.gz` in 19), and without the list there would be no checksum. The user turned down a repository of ours and npm.
- **No engine is the default, and none is a special case** (2026-12-27). The tools that use one ask for it (`--engine`, or `--server` for one that is running), and `install_engine.py` installs them all in the same way. The docs can recommend one for a purpose (`stockfish` for the strongest moves), but they don't assume it, or call the rest "other engines".
  *Why:* wanting the strongest line is common, but it isn't every question, and with a default the agent would use Stockfish whatever it's asking. Which engine to ask is part of coaching, so the agent should choose it each time. Before, there was a separate tool for the "other" engines, which repeated what the engine tools already did and set apart what is only a choice. What really belongs to one engine stays with it: Lichess's cloud evals are Stockfish's, and only Maia-3 gives chances of moves.
- **Every tool that uses an engine takes every engine and every configuration of it that makes sense there** (`--engine`, `--build`, `--net`), with the same words as `install_engine.py` (2026-12-28). They are installed side by side and share the networks. The one exception is `analyze_game.py`, which doesn't take Maia-3 (next entry).
  *Why:* the user asked for it: being able to install something that the tools can't choose is half a feature. The first version of the `nvidia` build replaced the CPU one. Inside the tools a configuration is one string, `lc0:nvidia:small`, so compare engines with `base(kind)`, not `kind`. The `engine.json` from before, with one build and one network, is still read, because the skill is published.
- **Maia-3 also estimates the chances of winning, but the tools don't use them, and `analyze_game.py` doesn't take it** (2026-12-28; the user agreed). `maia3_uci.py` passes them on, so they are there if a use comes up.
  *Why:* it judges each position at a glance, so it isn't fit to mark mistakes. On 18 of the user's games (1,267 moves, the 5m network at the players' rating), a drop of 10 points marked only 54 of the 174 mistakes and blunders that Stockfish marks, and 41 other moves. After the one checkmate in them, it gave the winner 56%. As the practical chances at that rating, it didn't predict the results better than Stockfish's win% (squared error 0.194 against 0.174), though 18 results are few. The docs used to say that it gives no evals, which was wrong.
- **`benchmark_engine.py` measures every engine in the same ways, one position and many, and keeps one entry per configuration** (2026-12-28).
  *Why:* it only covered Stockfish, because Leela "chooses its own threads". It chooses badly: on 6 positions, 2 s each, the benchmarked threads saw 1.25 times more on a GTX 1060 and 2.9 times more on a 6-core CPU. So the card's advantage over the CPU is about 5 times, not the 11 measured with its own choice. Compare two settings side by side, on the same positions: a first estimate of 60% on the card came from two runs on different ones.
- **Leela's default network is still the small one** (2026-12-28).
  *Why:* given the same time on a GTX 1060, the larger ones did no better. On the 37 balanced positions above (4 s), the mean loss by Stockfish's judgment was 0.28, 0.27 and 0.19 win% points for small, medium and large. On 60 positions where a player had gone wrong (1 s), they found a good move in 57, 57 and 56, small on the CPU in 53, and Stockfish with only 100,000 positions in 57. A faster card or longer searches could change that.
- **The tools take their defaults from the benchmark by themselves, in the same way for every engine** (2026-12-28): threads, how many copies or how large a batch, and which build when `--build` doesn't say. Of the settings within 5% of the fastest, the benchmark keeps the smallest, because so little can be chance. Without a benchmark, the defaults are Stockfish's own advice, `nvidia` for Leela and `cpu` for Maia-3.
  *Why:* the user asked for both. A rule in `SKILL.md` to read the results first would cost context and could be forgotten. And what we measure on one computer isn't true on another: these settings were first written into the code from tests on a GTX 1060.
- **All the results stay in `.cache/machine.json`**, the chosen settings next to what was measured. `--show` is the version to read.
  *Why:* the user wondered whether to have a folder with the results and only the defaults in this file. The defaults come from the results, so it would be two files to keep in step.
- **Maia-3's `nvidia` build is an option, for thousands of positions at once** (2026-12-28; the user asked for it). For a single question it's slower to start and saves less than a second.
  *Why not more:* it is a download of 2.6 GB (4.4 GB on disk) for a GTX 10 card on Windows, against 180 MB. For other cards and for Linux, PyTorch comes in many packages, and the total isn't measured.
- **`eval_many.py` is for any engine, takes rows of data and gives them back with the answers** (2026-12-28). It doesn't pick the positions or count the answers.
  *Why:* the questions change each time, so those two are short scripts, as with `player_games.py moves`. We had written the part in between by hand several times, for the opening moves of a whole history and for the trials of engines. How each engine gets through many positions fastest, on a 6-core CPU and a GTX 1060:
  - Maia-3 takes many in one batch, which UCI can't do, so `maia3_many.py` calls the model directly. 10,000 positions took 44 s on the CPU and 17 s on the card, against 15 minutes one at a time. Without the 7 moves before each position, its chance for the move played changed by 6 points on average (500 positions), so the rows carry them.
  - Stockfish: 12 engines with one thread each got through 3 times more than one with 12 threads.
  - Leela on the CPU: 6 copies with one thread each took 468 ms per position, one with 6 threads 659 ms. In the benchmark, 603 against 758.
  - Leela on a card: one copy. It already fills the card with positions of its own search, so more copies only share it: 1, 2, 3 and 4 took 209, 183, 254 and 282 ms with the small network, and with the medium and large ones 2 were slower than 1. Warm each copy up before timing it: a first test, which didn't, made 4 copies look 8 times slower.
  - Mixed precision (`--use-amp`) hardly saved Maia-3 any time, and changed the likeliest move in 19 of 2,048 positions.
- **`game_databases.py` only downloads and filters: searching is for `toolkit.py`** (the user's idea, 2026-12-29). It has no ready-made searches, statistics or index, and the games stay as PGN files in the cache.
  *Why:* it's one more tool in the coach's belt, for whatever comes up. In a first trial it gave pairs of the same sacrifice where it worked and where it didn't, exercises from blunders that nobody noticed, and checks of common advice by rating ("rook endings are drawn" is much truer at 2400 than at 1800). Each one was a different short script.
- **Large collections are asked for first, `classics` isn't, and what is already here is searched freely** (2026-12-29).
  *Why:* the coach should reach for them whenever it helps, and the games of one player are no more than what `fetch_game.py` downloads without asking.
- **Which collections, and why** (2026-12-29). Look again only if the reason has changed:
  - Lichess's broadcasts: the best for most uses, with evals, clocks and links, from club players up. They include engine tournaments and Chess960, so the games need sorting (below).
  - Lichess's online games: broadcasts have hardly anyone under 1400 (some 120 rated games in a month). A whole month is 30 GB, so only its beginning is read.
  - Ajedrez Data's correspondence: what holds up in an opening with days per move. The update of 2024 is the default because it's small, and nearly all its games are from 2021 on, with today's engines.
  - PGN Mentor's players: the classics, which Lichess's masters database (from 1952) lacks.
  - Lumbra's Gigabase: only as a file that the user downloads, because its page asks to accept its terms. We haven't needed what it adds.
  - The Week in Chess and the Lichess Elite Database: they overlap with the broadcasts and with the explorer at 2500.
- **Everything is kept, sorted into groups, and the group is chosen in each search** (the user's correction, 2026-12-29). A tool shouldn't decide that nobody wants some games. With several groups, `toolkit.py` asks which instead of having a default.
  *Why:* the first version always dropped Chess960 and engine games, and someone may want to practice Chess960. But mixing them unnoticed is wrong too: 6,143 games "between players of 2400 or more" in a month were really 2,328. A default group would hide the others in the same way. Engines are known by their BOT title or a rating of 2900, which no person has reached; all those in the broadcasts are above it.
- **What a source lacks and is cheap to work out is added when it's imported**: for now, the ECO and the name of the opening (the user's idea, 2026-12-29). What the source says stays. Not engine evals, which take about half a minute a game.
  *Why:* the correspondence games came without opening codes, so a search by ECO found none of 68,448 games and looked like an answer. It takes some 0.5 ms a game. On 3,000 games it gave the same as `opening_name()`, and on 5,000 broadcasts the same as Lichess in 96%; the ones we looked at in the rest were neighboring names. Stopping early, when no named position could still come, saved only 15%, so it was left out. There is no separate tool to annotate a PGN: `add FILE` does it for any.
- **`.7z` files are read by hand, with the `lzma` of Python** (2026-12-29).
  *Why:* the correspondence games only come that way, Python doesn't read the container, and few people have 7-Zip. The `tar` of Windows 10 fails with them and leaves a file of the right size, full of zeros. For `.zst` there is nothing in Python before 3.14, so the online games need that or the `zstd` program.
- **Which PyTorch Maia-3 gets on a card depends on the card** (`torch_for_the_card`). The one for CUDA 12.6 is the last with cards before Turing, such as the GTX 10 series, and [ends with PyTorch 2.14](https://dev-discuss.pytorch.org/t/notice-cuda-12-6-wheels-will-no-longer-be-published-from-pytorch-2-15-drops-maxwell-pascal-volta/3432). Newer cards get the one for CUDA 13.2, not tried for real.
  *Why:* none has them all. PyTorch stops updating each of these after a while (the one for 13.0 also ended with 2.14), so check that they are still current when updating Maia.
- **Maia-3 needs a rating (`--elo`); the rest play at full strength without one** (2026-12-27).
  *Why:* full strength is what an engine is, so leaving `--elo` out assumes nothing about anybody. Maia-3 has no such thing: it answers for people of a rating, so a default would be a guess at who we mean, and the coach could take the answer for the user's level. Its highest rating isn't a neutral choice either: that is still a prediction of people, not strong play.
- **The live board should let Claude do what a teacher does sitting with a student at a board in a chess club**: move back and forth, set things up, point at them, pause, watch what the user does. Judge a feature for it by that: does a teacher at the board do this, or is it a digital extra that earns its place? (2026-12-27)
  *Why:* it's the user's purpose for it. The board could do each thing, but Claude used it like a screen to send results to, and three changes flashed past before the user saw any. The "Got it" button is an extra on trial: "ok, go on" is so common while teaching that it may deserve one, but the user isn't sure it beats writing it in the chat. Remove it if it goes unused.
- **The chat is a strength: whatever we build next to it, the conversation shouldn't be lost from it** (2026-12-26). This goes for the live board and for any page or widget with a board.
  *Why:* the chat is where the user can scroll back, follow up and argue. A board has no room for that: on the live board each position has one note, a new one replaces it, and a question disappears once it's sent. It came up with the idea of putting short answers next to the board, so that the user doesn't have to look away. That is fine for a comment on a position, but a discussion held there would be split in two.
- **The live board doesn't read the coach's comments aloud** (2026-12-28).
  *Why:* the user doesn't find it very important, and it has the same problem as a chat on the board (the rule above): what is said there isn't in the chat. The technology isn't what stopped it. The browser's own voices sounded too robotic to the user, but there are more natural ones that run on a CPU: Pocket TTS started speaking in about half a second.
- **On a board, point only with the marks Lichess uses: arrows, circles, signs and icons.** Words go in the note (2026-12-26).
  *Why:* we tried tags with words on the board. They cover pieces, there is no room for them at the edges, and hanging off the board they cover the move list and don't work in a picture. Marks of our own would have to be learned.
- **The user's theme is a folder of files that the agent writes, `data/theme/`, and both boards read it** (2026-12-29). There is no list of ready-made themes and no command to make one: the agent turns what the user says or shows into colors, and `support/theme.py` only reads and checks them. `theme.json` has what both boards share, and `style.css` is for anything else.
  *Why:* requests can be very exact or very vague (the user's words), which is what a language model handles well and a menu doesn't. With one file for both, the diagrams and the live board can't drift apart. A mistake in the theme mustn't stop the chess, so the tools say what it is and go on without it.
  Piece sets and board images are downloaded when somebody wants them, not shipped: Lichess has more than 40, and many have licenses that don't go with ours (no commercial use).
- **Without a theme, everything looks like Lichess by default** (the user's choice, 2026-12-29): squares, coordinates (color and place), last move, move list, and the page in light and dark mode. `LICHESS` in `support/theme.py` has the colors, for the diagrams, the sheets and the live board.
  *Why there, and not in Chessground's CSS:* Chessground's `brown` board isn't Lichess's: its dark squares are paler (about `#c0ae91` instead of `#b58863`). The live board had them while the diagrams didn't, because each had its own defaults.
- **The live board is our own page, not a chess program with an engine slot (UCI)** (2026-12-25).
  *Why:* in UCI the program leads and the engine only answers "what do you play here?". It can't set a position, step back, draw an arrow, or hear that the user did. The same goes for connecting to Lichess's analysis board as an external engine. Through its API, a study's moves and notes can be replaced and read back, but not which position the user is looking at, and Lichess's pages can't be shown inside ours. A browser extension could do it, but it would depend on the inside of a page that changes without notice.
- **The coach hears the user through `live_board.py watch`, not through a Claude Code channel** (2026-12-28). Look again if a channel of our own works without a special start option, in the VS Code panel too.
  *Why:* a channel would only save restarting `watch` every 29 minutes, and what the user does in between isn't lost anyway. In return, everyone would have to start Claude Code with `--dangerously-load-development-channels`, and the user doesn't want it if it doesn't work out of the box. The docs say that the Agent SDK, which the VS Code panel uses, ignores that option. In one try that started Claude as the panel does, a test channel connected but Claude reacted to none of its events. The same channel wasn't tried in a terminal, so that alone proves little.
- **Its board is Chessground, so the skill is under the GPL** (2026-12-25). Any library shipped inside the skill must have a license that the GPL accepts.
  *Why:* Chessground is GPL, and the user preferred Lichess's board to `cm-chessboard` (MIT) and keeping the MIT license.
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

## A/B testing a change

To find out whether a tool or a piece of documentation earns its place, give two subagents the same task, one with it and one without. If the one without it does as well, remove it.
*Why:* this tests whether it's **needed**; checking its output only tests whether it's correct. It settled `motifs.py` after arguing had gone back and forth: both agents found 14 of 14 moves, and their explanations were as good.

- Same prompt, positions and engine limits; also bar other tools that give the same information. *Why:* otherwise the result can't be put down to the thing under test.
- Use tasks with an answer key, such as Lichess puzzles (they come with solutions and themes), plus a few positions from real games. *Why:* the key keeps the grading honest; the real positions show whether it matters in actual use.
- Hide the key, and forbid saved reviews, the web and other files. *Why:* the reviews in `data/games/` contain the answers.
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
- Don't run engine measurements next to other engine work.
  *Why:* they share the CPU, so both results are wrong. This goes for Leela's `nvidia` build too: next to Stockfish on all 12 threads, both ran 11 to 16% slower (3 positions, 3 s each, 2026-12-28). That is fine for studying, not for measuring. A limit in nodes avoids the problem when the time doesn't matter.
- Compare searches by nodes or time, not by depth, between one thread and many or a cold and a warm hash.
  *Why:* the same depth isn't the same amount of search. Comparing depth made `--verify` throw away 30 of 33 good results in one test.
- On Windows, start background programs with no console window.
  *Why:* the engine server once opened a window on the user's screen.
- `.claude-plugin/marketplace.json` lets Claude Code and Claude's apps install the skill from the repo as a plugin. Its `version` is the only one, and changing it is how the skill is published (the user's idea, 2026-12-28). What people see about the plugin (name, author, icon) is in the skill's `.claude-plugin/plugin.json`, without a version, because that one would win. `claude plugin validate` warns that it's missing; Anthropic's directory may want it there, if we ever submit the plugin.
  *Why:* it had none, so each push to `main` was an update in Claude Code, finished or not, and nobody could tell which version they had. We had left it out in case someone forgot to change it, but if that is how we publish, forgetting only means "not yet".
- The version says what an update means for the people who have the skill: the last number for fixes, the middle one for something new, the first one if they have to do something, such as installing a newer Python. While it starts with 0, the middle one covers that too.
- With that `plugin.json`, Claude Code loads the skill in this repo as a plugin, and then not the one from the user's Claude account (tried on 2026-12-28). That's what we want here: the copy being changed is the one in use.
- `agents/openai.yaml` has the name and the icon for ChatGPT. It comes from OpenAI's docs, and hasn't been tried. Claude shows no icon of ours yet: the one in `plugin.json` is only for Anthropic's directory. The skill's icon is in `assets/`, and `web/` has only what the live board uses. `assets/icon.png` is `assets/icon.svg` at 512 × 512, and it's also in `docs/social-preview.png`, so change them together. The live board has its own, `web/live.svg`: a red dot says "live", which the skill as a whole isn't. Its `!!` is blue, although Lichess's sign, on our boards, is green. Under 32 pixels, where it can't be read, the SVG leaves only the blue circle (the user's choices, 2026-12-29).
- `SKILL.md`'s description is there to get the skill loaded: say what the user may want or send, not how the tools work, and don't add to it for each new tool. Before changing it, try it on messages that should load the skill and on some that only sound like it.
  *Why:* every session pays for it, chess or not, and nothing else in the skill can help if it isn't loaded. It had grown to 878 characters by listing the tools. In a test with Sonnet (2026-12-28, 10 messages that should load it and 6 that shouldn't), that version missed 4 of the 10, all questions that Claude thought it could answer by itself, such as whether an endgame is a draw. The one of 556 characters got all 16 right, twice. What made the difference was "use it instead of answering from memory"; "even for quick chess questions" also loaded it for trivia.
- `scripts/package_skill.py` (top level, not part of the skill) builds the `.skill` file into `.dist/` and checks `SKILL.md`'s front matter.
- To publish: push the changes to `main` as always, then open a pull request that only changes the version, and say in its description what is new, for the people who use the skill. When it's merged, `.github/workflows/release.yml` runs all the tests, and publishes the release with that description, its `.skill` file and its tag (`v0.2.0`). Offer it when there is something worth publishing, and never merge it without the user's yes.
  *Why:* a pull request, because in Claude's apps "Sync automatically" only notices those. With it on, the user's account missed seven direct pushes (2026-12-28), and people report that a new version doesn't help, nor a pull request with a failed check. It's [a bug in Claude](https://github.com/anthropics/claude-code/issues/95456). With 0.1.0, the first one published this way, the account had it 9 seconds after the merge. "Check for updates" always works.

  ```sh
  git push origin main                 # what is going to be published
  git switch -c release-0.2.0
  # change "version" in .claude-plugin/marketplace.json
  git commit -m "Release 0.2.0" .claude-plugin/marketplace.json
  git push -u origin release-0.2.0
  gh pr create --title "Release 0.2.0" --body "What's new, for the people who use the skill"
  gh pr checks --watch                 # all of them have to pass
  gh pr merge --merge --delete-branch  # this publishes it: only with the user's yes
  gh run list --workflow release.yml   # wait until it's done
  gh release view v0.2.0
  ```

  If publishing fails halfway, fix the cause and start it again: `gh workflow run release.yml`.
- Every pull request to `main` needs a new version, so merging one always publishes it (the user's idea, 2026-12-28). `version.yml` fails without it. In someone else's, set the version yourself before merging: `gh pr checkout <number>`, change it, commit and push.
  *Why:* Claude's apps bring what is on `main` after any merged pull request, with a new version or not, so people would get changes under the number of the version before.
- `main` always has to work, published or not.
  *Why:* the version only holds back Claude Code. Claude's apps, the skills installer and a copy by hand get whatever is on `main`.
