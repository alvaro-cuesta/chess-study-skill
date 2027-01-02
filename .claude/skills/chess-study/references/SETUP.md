# Setting up

For someone who wants everything ready, on a computer they will come back to, where what you install and save stays. **You do the work: look, install, configure, check. The user only says what they want, and yes or no to each download.** So don't hand them commands to run or steps to follow. "What only they can do" below has the exceptions.

This is a playbook, not a script: goals and things worth knowing. When something here depends on the person, ask them instead of choosing for them. How much to ask depends on them too: some want to decide everything, and some want to play chess in five minutes.

## How much they want

Nothing here is needed to try the skill out: that takes one engine, when a question needs it, and no other questions. So go by what they said. "Set it all up" is clear, and so is "I just want to try it". If you can't tell, ask only that, before anything else: set it up properly now, with a few questions and some downloads, or try it and leave the rest for another day. If they want to try it, go straight to their chess, and leave this guide for when they ask.

## Look first

Find out what you can by yourself, before you ask or propose anything:

- **What is there already:** where their files are or could be, and free disk space (`folders.py`), Python 3.11 or later, engines, an NVIDIA graphics card, a browser for diagrams as images, and whether the sites the tools need can be reached.
- **Whether they have done this before, in another folder.** If `folders.py` says that nothing is settled, ask, together with the proposal: their chess may be in another folder, from before there were settings, or on another computer. If they have one, carry on with it (`--save --data`) and only set up what it lacks. On a new computer that can be a lot: a copy of `data/` brings no engines.

## What to settle with them

Someone who asks for the setup would usually rather answer a few questions now, go and do something else, and come back to find it all done. So settle everything in one go, before you start: what they want, a yes or no to each download, and whatever only they can do. Anything you leave open will stop you while they are away.

Make one short proposal, in terms of their chess rather than of programs: what you would set up, what each thing gives them, its size, and what you would leave for later. Give times only where a tool's `--help` has them: how long a download takes depends on their connection. Have a recommendation for everything, so that they can just say yes, or change only what they care about. Ask what changes what you'd set up, such as their usernames and what they want from this, and recommend the rest.

- **Who they are:** their usernames on Lichess and Chess.com. Their level comes from there, so ask for it only if that says little: they have no account, hardly play online, or also play over the board, where a FIDE or club rating is another scale.
- **What they want from this:** going over their games, openings, someone to play against... It decides most of what follows. Keep it in `data/knowledge/preferences.md`, in their words. Leave how they like to be coached for the first review, where it means something (`coach/COACH.md`).
- **Where their chess lives:** two folders, one for their games and notes and one for the downloads. Settle them before anything else is saved, and Maia above all, which has to be installed again if its folder moves. How to weigh it is in `FILES.md`, "Choosing the folders". Also:
  - The proposed one for their chess is in Documents, where they can find it, read it and back it up. If a program such as OneDrive or iCloud syncs it, that is a good backup, but tell them: it has notes about them and the people they play.
  - The downloads don't need a backup, so they can go to whichever drive has space. Count everything they may want, not only the first engine.
  - Once settled, the tools find both from any folder. This skill may not be there, though: if it's installed inside a project (its path tells you), other folders don't see it, so offer to install it for all of them.
  - Ask whether they will also use this on other computers or in chats. If so, their chess should go where it can follow them, such as a folder that an app syncs or a private git repository. Ask them which, with a recommendation from what they have and use: `SYNC.md`, "Choosing the place with them". If an app syncs it, they should also have the app keep that folder available offline.
- **Engines:** Stockfish is enough to start. Add Maia if they want to know which mistakes are normal at their level, or to play against someone like the people they meet. If this computer is theirs to keep, propose one of its larger networks, which copy people better for little more space (`install_engine.py --help`). Leave Leela for later unless they ask for it or are curious.
  - If they want Leela and have an NVIDIA card, on Windows, propose its `nvidia` build: it sees much more, and leaves the CPU to Stockfish. Without a card, Leela works but is slow. Maia also has a much smaller build, `onnx`, with the same answers: propose it if the download or the disk matters. Its `nvidia` build is several GB and only pays off for thousands of positions at once: on the CPU, one answer takes 0.1 s or less.
- **Endgame tables:** the engines judge the simplest endgames exactly with them. Useful, not necessary, and larger than Stockfish.
- **Their past games:** with their history here, you can look for what they keep getting wrong, not only at one game. Propose all of it: a first download that starts from a date can't add the older games later. With tens of thousands of games it takes a while (`player_games.py --help`), so say how long. It doesn't have to hold them up: you can start with their latest games while the rest downloads in the background.
- **Other people's games:** collections that you search for examples and exercises (`game_databases.py --help` has the sizes). From what they want and their level, think whether one would really help, and propose only that, or none: going over their own games doesn't need them, and they can be added any day. For example:
  - to learn plans, structures or endings: some recent months of tournament games between strong players;
  - a club player, or one who plays over the board: tournament games around their rating and a bit above;
  - under 1400 or so: online games around their rating, with evals, for exercises and for the mistakes that people like them make;
  - opening questions that go deep: correspondence games;
  - Chess960 or another variant: Lichess's games of that one;
  - a player they admire: that one's games. They are tiny, so there is nothing to settle.
- **How the boards look:** as on Lichess, unless they want something else. Ask it with the rest, as the small thing it is: a few words or a screenshot of the board they are used to is enough, and so is "leave it". How to do it is in `THEMING.md`.
- **Access to Lichess with their account:** what players at their level play in an opening, and faster downloads of their games. Propose logging in, unless they'd rather give you a token of their own. Ask about private studies only if they use them.
- **When to start:** with everything ready first, large downloads included, while they do something else, or as soon as the least is there, with the rest downloading in the background while you go over a game or talk.
- **Measuring the engines on this computer:** optional, and it takes some minutes in which the computer should do nothing else. With it they get more done in the same time; without it they work fine. If they are going to leave you to it, that's the best moment for it.

Record a no, so that nobody asks again: the endgame tables and the measuring have a `--decline` for it, and the rest goes in `data/knowledge/preferences.md`. "Later" isn't a no.

## Doing it

- **While they are still here,** get done what only they can do (below). Then tell them that they can go, about how long the rest will take if you know, and whether the computer has to stay on and awake.
- **Then do the rest without them,** in one sitting. If something fails, carry on with what doesn't depend on it, and tell them at the end what they can't do without it. If something you didn't settle comes up, take the choice that is easy to undo and tell them. Never take silence as a yes to a download.
- The least to begin with is the folders, Stockfish and their accounts.
- Log in to Lichess before downloading their history, and measure the engines last, with nothing else running.
- Try each thing on something of theirs, such as a position from their last game. That an installer ended without errors isn't enough.

## What only they can do

- press "Authorize" on the Lichess page that you give them a link to;
- allow the sites that are blocked, if your sandbox doesn't let you do it, and whatever else asks for their permission on this computer, such as access to the folders;
- in a folder that an app syncs, make it available offline;
- start you in the same folder from now on (at the end), only if their files had to go in the current one.

## When it's done

Tell them in a few lines what they have now, where their chess and the downloads are, and what they left out and can still ask for. Then go on to chess: propose something with their own games.

## Adding something later

It goes the same way: what it would give them, its size, and their yes. A new engine, build or network can be measured too (`SKILL.md`, "What this person needs now").
