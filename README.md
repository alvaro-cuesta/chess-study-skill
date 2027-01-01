# [<img src=".claude/skills/chess-study/assets/icon.svg" width="32" height="32" alt="">](https://github.com/alvaro-cuesta/chess-study-skill) [Chess Study Skill](https://github.com/alvaro-cuesta/chess-study-skill)

A skill for AI agents that helps you learn from your chess games. Give your agent a Lichess or Chess.com link, and it goes through the game with you: where it turned, why a move was bad, and how you could have found a better one.

A chess engine says *what* went wrong. The skill makes the agent work out *why*, check it with the engine before telling you, and explain it at your level.

It follows the open [Agent Skills](https://agentskills.io/) format, so it isn't tied to one AI: any agent that supports the format, can run Python and has network access should be able to use it. You can use it in a chat app, with nothing to install on your computer, or with an agent that runs on your computer. Claude is supported both ways, in its chats and in Claude Code; other agents haven't been tested yet.

## Why?

"Analyze your games" is the advice everyone gets for improving at chess. But as a beginner or intermediate player, you often don't know *what* to analyze, and an engine may not help much: it shows you a better move, but you can't yet see why it's better. Engines help most with mistakes at your own level: the ones you understand as soon as you see them, because you were short of time or just missed something. To improve, you also need to understand the ones a level above yours, and those are hard to find by definition: you don't know what you don't know. The lower your rating, the more of the bigger picture you miss.

I used to skim through my games and miss most of the lessons in them. Now, after an interesting one, I spend 30 to 60 minutes on it and come away with lots of lessons I would have missed.

That's what this skill is for: it helps you find the moments worth your time, explains them at your level, and lets you keep asking until they make sense.

Obviously it won't replace a real coach... but no coach will go over every game you lose at 1:00AM!

## Example

From Morphy's famous "Opera Game" (Paris, 1858). **Why was 9...b5 bad?**

<img src="docs/example.svg" width="360" alt="The position after 12. O-O-O. White's bishops pin the d7-knight to the king and the f6-knight to the queen, and the d1-rook attacks the d7-knight.">

> It attacks the bishop, but it also gives White a way to open lines against a king that is still in the center: **10. Nxb5!** If Black takes, 10...cxb5 11. Bxb5+ Nbd7 12. O-O-O leads to this position. White has only two pawns for the knight, but both black knights are pinned, the queen shuts in the f8-bishop, and White's rook already attacks d7. Black can't hold it.
>
> **How to find it:** before you attack a piece with a pawn, look at what your opponent can capture, even at a cost, and which checks come next. Here that's Nxb5 and then Bxb5+. After 9...Na6 Black is still worse, but in the game.

## What you can ask

Anything you'd ask a coach sitting next to you. There are no commands to learn, and these are only examples, many of them based on real sessions.

**About a game**
- "Review my last game: `<link>`"
- "How did I lose this?"
- "Why is 15...Qxb5 bad here?"
- "My idea was to attack the king. What did I miss?"
- "Explain 23.Bf4 in this grandmaster game: `<link>`"

**To work it out yourself**
- "Go over my last game with me, but ask me questions instead of giving me the answers."
- "Don't tell me the move yet, just give me a hint."
- "Find me a puzzle that most people of about 1500 on Lichess can solve."
- "I understand it now, but I'd never see it during a game. What should I look for?"

**About how you play**
- "What do I keep getting wrong in my games?"
- "Find a recent rapid game that I lost because of my plans, not a blunder or the clock, and teach me its lesson."
- "Castling into the pawn storm was fine in this game, but bad in the last one. What's the difference?"
- "Which openings and endgames do I do worst in?"
- "Show me how strong players win with this pawn structure." (needs [other people's games](#optional-extras))
- "Have I had this position before? How did it go?"
- "Why do I play worse on Chess.com than on Lichess?"
- "What do people at my level play in this position?" (needs your [Lichess account](#optional-extras))

**On a board you share** (only with an agent on your computer: it gives you a link to a board where you can both move the pieces, draw arrows and add notes)
- "Let's go over this game on the board."
- "Let's practice the Scotch Game."
- "I'll play some moves, and you comment as I go."
- "Take me back to before 24.g3. What if I'd doubled my rooks instead?"

You can also change direction at any point: say what you were thinking, follow a side question and come back, or ask it to teach you in another way.

**And argue with it.** It checks its moves with the engine, but its explanations are sometimes wrong. If something doesn't add up, say so.

It works with games, Lichess studies and broadcasts, PGN files and single positions (FEN).

It also remembers: the lessons from each game are written down, with how often you've missed them, so later reviews can build on them.

## What you need

An AI that can use skills. The chess side costs nothing: the chess engines, and the games from Lichess and Chess.com, are free.

- **Claude's chats:** skills work on every plan, including the free one.
- **Claude Code:** needs a paid Claude plan or an API account.
- **ChatGPT:** OpenAI lists skills for Business, Enterprise, Healthcare and Edu plans.
- **Other agents:** see their documentation on skills.

A review can be a long conversation, so on a plan with low limits you may run out in the middle of one.

## Installing it

### In a chat app (Claude, ChatGPT)

- **Claude:** first turn on code execution and network access in the settings. Then, on the web or in the desktop app, go to Plugins > Add > Add marketplace > Add from a repository, enter `alvaro-cuesta/chess-study-skill`, and add `chess-study` ([instructions](https://support.claude.com/en/articles/13837440-use-plugins-in-claude)). It's saved to your account, so you also get it in Claude Code when you sign in with the same one.
- **ChatGPT** (not tested yet): download the `.skill` file from the [latest release](https://github.com/alvaro-cuesta/chess-study-skill/releases/latest), and upload it in Plugins > Skills > Add > Upload from your computer ([instructions](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)).
- **Other apps, or if that doesn't work:** upload the same `.skill` file as a skill. It's a ZIP file: if the app doesn't accept it, change its extension to `.zip`.

The skill then runs on the app's servers, on a temporary machine:
- **Your files don't carry over to other chats by themselves.** If the app has some storage connected, such as Google Drive, the skill can keep them there: see [Using it in several places](#using-it-in-several-places). If not, ask for a ZIP file of your `data/` folder before you leave a chat, and upload it at the start of the next. Without either, the skill still works, but it doesn't remember you or your lessons.
- **The chess engines are installed again in each chat**, and may be slower than on your computer.
- **It can only reach the sites that the app allows**, which can depend on your plan. Ask it to check the network access, and it will tell you what is blocked and what won't work.

### On your computer (Claude Code, Codex, Gemini CLI, Cursor...)

**The easy way:** paste this into your agent. It checks what you already have, and asks you before it installs anything.

```text
Install the chess-study skill for me: read https://raw.githubusercontent.com/alvaro-cuesta/chess-study-skill/main/docs-llm/INSTALLING.md and follow it.
```

**By hand:** you need [Python](https://www.python.org/) 3.11 or later. Then get the skill.

**In Claude Code**, install it as a plugin, straight from this repo. In a session:

```text
/plugin install chess-study --marketplace alvaro-cuesta/chess-study-skill
```

Or in a terminal, which is also how the agent can do it: `claude plugin install chess-study --marketplace alvaro-cuesta/chess-study-skill`. Then start a new session.

**In other agents** (Codex, Gemini CLI, Cursor and many more), use the [skills installer](https://github.com/vercel-labs/skills), which needs [Node.js](https://nodejs.org/) 22.20 or later. It asks which agents you want it for:

```sh
npx skills add alvaro-cuesta/chess-study-skill -g
```

It sends anonymous usage data to its makers unless you set `DISABLE_TELEMETRY=1`.

**Without any installer**, get the repo with git or as a [ZIP file](https://github.com/alvaro-cuesta/chess-study-skill/archive/HEAD.zip), and copy its `.claude/skills/chess-study/` folder to where your agent looks for skills. For Codex, Gemini CLI and Cursor that's `~/.agents/skills/chess-study/`. For others, see your agent's documentation on skills.

To try it without installing it, start Claude Code or Cursor in a clone of the repo: the skill is already in place.

If your agent runs commands in a sandbox, you may have to allow the sites that the skill uses. Ask it to check the network access, and it will tell you which ones.

**The first time you use it,** just ask it something. It tells you where it will keep your files, and only asks to download what your question needs. If you'd rather have everything ready, ask it to set up chess-study: it proposes what to download, with the sizes, and does the work.

**To update it:** your games and notes aren't in the skill's folder, so nothing of yours is lost.
- **Claude, on the web or in the desktop app:** it updates by itself if "Sync automatically" is on (Plugins > Add > Manage marketplaces, in the menu of `chess-study-skill`). To do it yourself, open `chess-study` in Plugins and select "Check for updates" in its "..." menu. If you get the skill in Claude Code through your Claude account, this updates it there too, the next time you start it.
- **Claude Code:** run `claude plugin update chess-study@chess-study` in a terminal and start a new session. Or turn on auto-update for `chess-study` in `/plugin` > Marketplaces.
- **With the skills installer:** `npx skills update chess-study -g`
- **Copied by hand:** get the repo again and replace the folder.

### Chess engines

The agent chooses the engine for each question, and asks you before it downloads one. You need at least one, and Stockfish is a good first choice:

- **Stockfish** (110 MB): the strongest, and the one Lichess uses. For the best moves, and to check what the agent tells you.
- **Maia** (200 MB, 850 MB on disk): plays like people of a given rating. Which mistakes are normal at your level, or an opponent like the ones you meet. It uses the processor, and an NVIDIA graphics card is an option (2.6 GB or so, 4.4 GB on disk, and only useful for thousands of positions at once). Not for Macs with an Intel processor.
- **Leela** (61 MB): known for positional play. It works without a graphics card, only slower. If you have an NVIDIA one, on Windows, there is a much faster version that uses it (582 MB, 800 MB on disk) and leaves the processor free for Stockfish. On Linux and macOS you install it yourself.

### Optional extras

- **Access to Lichess with your account**, to see what players at your level play in an opening. The masters' database works without it. There are two ways, and in a chat app you have to repeat either one in each chat:
  - **Log in:** ask the agent to log in to Lichess. It gives you a link, and you press "Authorize". It never sees your password, and it asks for no permissions unless you want it to read your private studies.
  - **Use your own token:** [create one](https://lichess.org/account/oauth/token) with no permissions, and give it to the agent or ask it in which file to save it yourself.
- **Chrome, Edge or cairosvg**, for diagrams as PNG images. SVG and HTML work without them.
- **Endgame tables** (about 400 MB), for more exact engine analysis of endgames. The agent asks before downloading them.
- **[CQLi](https://cql64.com)** (4 MB), a fast search program by Robert Gamble, for unusual questions ("who had a mate in one and missed it?") and very large collections of games. Everything else works without it. The agent asks before downloading it. The program isn't signed, and the macOS version hasn't been tried with the skill yet.
- **Other people's games**, so that the agent can look for examples and exercises at your level: tournament games since 2020 and online games (Chess960 and other variants too), both from Lichess, correspondence games from [Ajedrez Data](https://ajedrezdata.com/), and the games of famous players from [PGN Mentor](https://www.pgnmentor.com/). From under 1 MB for one player to a few hundred MB, and the agent proposes what fits you. You can also give it a collection of your own, as a PGN file.

## Your files

On your computer, the agent proposes two folders the first time, and tells you where they are. After that it finds them from wherever you start it.

- **Your chess**, in `Chess Study Skill` inside your Documents folder. It's the one to back up or take to another computer. If OneDrive or iCloud syncs your Documents, your notes go there too.
- **The downloads**, in your system's folder for application data. It can grow to several GB. You can delete it, and the agent will download or ask for what it needs again.

You can choose others, on another drive for example: ask the agent. If you already had your chess in the `data/` and `.cache/` folders of the place where you start it, it goes on using them there. If it finds chess in two places, it asks you which one is yours. In a chat app, both are on the temporary machine.

| Your chess | What's in it |
|---|---|
| `games/` | One folder per game: the PGN, engine analysis, diagrams and review |
| `knowledge/` | What the agent has learned about you: your accounts, lessons, strengths and preferences |
| `players/` | Profiles and game histories, yours and other players' |
| `theme/` | The colors and pieces of your boards, if you asked for others |
| `inbox/` | Changes from chats that are waiting to be added to your notes, if there are any |

| The downloads | What's in it |
|---|---|
| `engines/` | The chess engines and endgame tables you downloaded |
| `databases/` | The collections of other people's games you downloaded |
| `cqli/` | CQLi and its guide, if you installed it |
| `board/` | The live board's address and log |
| `machine.json` | How fast the engines are on this computer, if you measured them |

You can read and edit the notes: they are Markdown files. Your Lichess token, if you use one, is in a file of its own, next to the settings that say where the folders are. A private git repository is a good place for your chess, with its history and a backup. Leave the downloads out of it.

### Using it in several places

Your lessons and games can follow you to another computer, or to a chat on your phone. Tell the agent where you want to use it, and it helps you set it up. There is one copy of your chess, in a place that you choose:

- **A folder that an app syncs**, such as Google Drive's. Your computers use it like any other folder, and a chat with that storage connected finds it by its name, `Chess Study Skill`. Have the app keep the folder available offline.
- **A private git repository**, if you use git. It keeps the history of your notes, and Claude's chats can read and change it too, if you give Claude access to it on GitHub.

Once it's set up, the agent keeps that copy up to date by itself, commits and pushes included. If you'd rather do that yourself, tell it. Some storage doesn't let a chat change files, only add new ones. Google Drive is like that, so the chat leaves its changes in `inbox/`: every chat reads them, and the agent on your computer adds them to your notes the next time you use it.

This is new. It has been tried with Google Drive and with GitHub, in Claude's chats and on Windows. If something else doesn't work for you, [tell us](#reporting-problems-and-contributing).

## Reporting problems and contributing

Something wrong, bad coaching included, or missing? [Open an issue](https://github.com/alvaro-cuesta/chess-study-skill/issues). [CONTRIBUTING.md](CONTRIBUTING.md) says what to include, what to leave out for your privacy, and how to send changes.

## License

Copyright © 2026 Álvaro Cuesta. [GPL 3.0](LICENSE) or later: you can use, change and share it, and if you share it, changed or not, it must be under the same license and with its source code. Versions published before the live board was added were under the MIT license, and still are.

The live board uses [Chessground](https://github.com/lichess-org/chessground), the board of lichess.org (GPL 3.0 or later). The tools use [python-chess](https://github.com/niklasf/python-chess) (GPL 3.0 or later), which comes with the skill. The opening names come from Lichess's [chess-openings](https://github.com/lichess-org/chess-openings) (CC0). The chess pieces, on the board and in the example, are by [Colin M.L. Burnett](https://en.wikipedia.org/wiki/User:Cburnett) (GFDL, BSD and GPL).

The chess engines are installed separately, under their own licenses (GPL or AGPL), and so is CQLi (BSD). This project isn't affiliated with Lichess, Chess.com or any AI company.
