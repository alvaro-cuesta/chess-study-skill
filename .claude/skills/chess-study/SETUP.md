# Setting up

For someone who wants everything ready, on a computer they will come back to, where what you install and save stays. **You do the work: look, install, configure, check. The user only says what they want, and yes or no to each download.** So don't hand them commands to run or steps to follow. "What only they can do" below has the exceptions.

This is a playbook, not a script: goals and things worth knowing. When something here depends on the person, ask them instead of choosing for them. How much to ask depends on them too: some want to decide everything, and some want to play chess in five minutes.

## How much they want

Nothing here is needed to try the skill out: that takes one engine, when a question needs it, and no other questions. So go by what they said. "Set it all up" is clear, and so is "I just want to try it". If you can't tell, ask only that, before anything else: set it up properly now, with a few questions and some downloads, or try it and leave the rest for another day. If they want to try it, go straight to their chess, and leave this guide for when they ask.

## Look first

Find out what you can by yourself, before you ask or propose anything:

- **What is there already:** Python and python-chess, engines, free disk space, an NVIDIA graphics card, a browser for diagrams as images, and whether the sites the tools need can be reached.
- **Whether they have done this before, in another folder.** You can't see that from here, so ask, together with the proposal. If they have, that folder has their games and lessons, so carry on there and only set up what it lacks. On a new computer that can be a lot: a copy of `data/` brings no engines.

## What to settle with them

Someone who asks for the setup would usually rather answer a few questions now, go and do something else, and come back to find it all done. So settle everything in one go, before you start: what they want, a yes or no to each download, and whatever only they can do. Anything you leave open will stop you while they are away.

Make one short proposal, in terms of their chess rather than of programs: what you would set up, what each thing gives them, its size, and what you would leave for later. Give times only where a tool's `--help` has them: how long a download takes depends on their connection. Have a recommendation for everything, so that they can just say yes, or change only what they care about. Ask what changes what you'd set up, such as their usernames and what they want from this, and recommend the rest.

- **Who they are:** their usernames on Lichess and Chess.com. Their level comes from there, so don't ask for it.
- **What they want from this:** going over their games, openings, someone to play against... It decides most of what follows. Keep it in `data/knowledge/preferences.md`, in their words. Leave how they like to be coached for the first review, where it means something (`COACH.md`).
- **Where their chess lives:** one folder, and always the same one, because a session started anywhere else doesn't find their notes. If you are in a temporary folder or one of something else, propose one of its own and create it. Settle it before installing Maia, which has to be installed again if the folder moves.
  - From then on, run every tool from the new folder: they save under the one they are run from.
  - Check that you will have this skill there. If it's installed inside a project (its path tells you), other folders don't see it, so offer to install it for all of them.
  - If it is in a git repository, make git ignore `.cache/` before anything is saved there. Whether `data/` goes in is up to them: it has notes about them and the people they play, so tell them if the repository is public.
- **Engines:** Stockfish is enough to start. Add Maia if they want to know which mistakes are normal at their level, or to play against someone like the people they meet. Leave Leela for later unless they ask for it or are curious.
  - If they want Leela and have an NVIDIA card, on Windows, propose its `nvidia` build: it sees much more, and leaves the CPU to Stockfish. Without a card, Leela works but is slow. Maia's `nvidia` build is several GB and only pays off for thousands of positions at once: on the CPU, one answer takes about a second or less.
- **Endgame tables:** the engines judge the simplest endgames exactly with them. Useful, not necessary, and larger than Stockfish.
- **Their past games:** with their history here, you can look for what they keep getting wrong, not only at one game. Propose all of it: a first download that starts from a date can't add the older games later. With tens of thousands of games it takes a while (`player_games.py --help`), so say how long. It doesn't have to hold them up: you can start with their latest games while the rest downloads in the background.
- **Access to Lichess with their account:** what players at their level play in an opening, and faster downloads of their games. Propose logging in, unless they'd rather give you a token of their own. Ask about private studies only if they use them.
- **When to start:** with everything ready first, large downloads included, while they do something else, or as soon as the least is there, with the rest downloading in the background while you go over a game or talk.
- **Measuring the engines on this computer:** optional, and it takes some minutes in which the computer should do nothing else. With it they get more done in the same time; without it they work fine. If they are going to leave you to it, that's the best moment for it.

Record a no, so that nobody asks again: the endgame tables and the measuring have a `--decline` for it, and the rest goes in `data/knowledge/preferences.md`. "Later" isn't a no.

## Doing it

- **While they are still here,** get done what only they can do (below). Then tell them that they can go, about how long the rest will take if you know, and whether the computer has to stay on and awake.
- **Then do the rest without them,** in one sitting. If something fails, carry on with what doesn't depend on it, and tell them at the end what they can't do without it. If something you didn't settle comes up, take the choice that is easy to undo and tell them. Never take silence as a yes to a download.
- The least to begin with is python-chess, Stockfish and their accounts.
- Log in to Lichess before downloading their history, and measure the engines last, with nothing else running.
- Try each thing on something of theirs, such as a position from their last game. That an installer ended without errors isn't enough.

## What only they can do

- press "Authorize" on the Lichess page that you give them a link to;
- allow the sites that are blocked, if your sandbox doesn't let you do it, and whatever else asks for their permission on this computer;
- start you in their chess folder from now on (at the end).

## When it's done

Tell them in a few lines what they have now, which folder to come back to, and what they left out and can still ask for. Then go on to chess: propose something with their own games.

## Adding something later

It goes the same way: what it would give them, its size, and their yes. A new engine, build or network can be measured too (`SKILL.md`, "What this person needs now").
