# [<img src=".claude/skills/chess-study/assets/icon.svg" width="32" height="32" alt="">](https://github.com/alvaro-cuesta/chess-study-skill) [Chess Study Skill](https://github.com/alvaro-cuesta/chess-study-skill)

A skill that turns your AI agent into a chess coach. Give it a Lichess or Chess.com link, and it goes through the game with you: where it turned, why a move was bad, and how you could have found a better one. It can also look for patterns across all your games, practice with you, play against you, and answer your questions about chess.

A chess engine says *what* went wrong. The skill makes the agent work out *why*, check it with the engine before telling you, and explain it at your level.

You can use it in a chat app, with nothing to install on your computer, or with an agent that runs on your computer, which can do more. It works with Claude both ways, in its chats and in Claude Code. It isn't tied to Claude, because it follows the open [Agent Skills](https://agentskills.io/) format, but other agents haven't been tested yet.

**[Install it](#installing-it)**, or see first [what you can ask](#what-you-can-ask).

## Why?

"Analyze your games" is the advice everyone gets for improving at chess. But as a beginner or intermediate player, you often don't know *what* to analyze, and an engine may not help much: it shows you a better move, but you can't yet see why it's better. Engines help most with mistakes at your own level: the ones you understand as soon as you see them, because you were short of time or just missed something. To improve, you also need to understand the ones a level above yours, and those are hard to find by definition: **you don't know what you don't know**.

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

Anything you'd ask a coach sitting next to you. There are no commands to learn, and these are only examples.

**About a game**
- "Review my last game: `<link>`"
- "How did I lose this?"
- "Why is 15...Qxb5 bad here?"
- "My idea was to attack the king. What did I miss?"
- "Explain 23.Bf4 in this grandmaster game: `<link>`"

**To work it out yourself**
- "Go over my last game with me, but ask me questions instead of giving me the answers."
- "Don't tell me the move yet, just give me a hint."
- "I understand it now, but I'd never see it during a game. What should I look for?"

**About how you play**
- "What do I keep getting wrong in my games?"
- "What should I work on this week?"
- "Which openings and endgames do I do worst in?"
- "Castling into the pawn storm was fine in this game, but bad in the last one. What's the difference?"
- "Have I had this position before? How did it go?"
- "I'm 1200 in Chess.com blitz. What would I be on Lichess?"

**To learn and practice**
- "Quiz me on something I keep getting wrong."
- "Find me a puzzle that most people of about 1500 on Lichess can solve."
- "I keep ending up with an isolated queen's pawn, and I never know what to do with it. Teach me."
- "Let's play it out from here. Play like someone of my level." (best with [Maia](#optional-downloads))
- "What do people at my level play in this position?" (needs your [Lichess account](#your-lichess-account))
- "Show me how strong players win with this pawn structure." (needs [other people's games](#optional-downloads))

**On a board you share:** a page in your browser where you can both move the pieces, draw arrows and add notes. Only with an agent on your computer.
- "Let's go over this game on the board."
- "Let's practice the Scotch Game."
- "Take me back to before 24.g3. What if I'd doubled my rooks instead?"

You can change direction at any point: say what you were thinking, follow a side question and come back, or ask it to teach you in another way. You can also ask for boards in other colors or with other pieces, for example with a screenshot of the ones you're used to.

**And argue with it.** It checks its moves with the engine, but its explanations are sometimes wrong. If something doesn't add up, say so.

It also remembers: it writes down the lessons from each game, and how often you've missed them, so later reviews can build on them. In a chat app, that needs [a place to keep them](#in-a-chat-app-claude-chatgpt).

## What you need

An AI that can use skills. The chess side costs nothing: the chess engines, and the games from Lichess and Chess.com, are free.

- **Claude's chats:** skills work on every plan, including the free one.
- **Claude Code:** needs a paid Claude plan or an API account.
- **ChatGPT:** OpenAI lists skills for Business, Enterprise, Healthcare and Edu plans.
- **Other agents:** see their documentation on skills.

A review can be a long conversation, so on a plan with low limits you may run out in the middle of one. The coaching is also only as good as the AI model behind it, so use the best one you have.

## Installing it

### In a chat app (Claude, ChatGPT)

- **Claude:** first turn on code execution and network access in the settings. Then, on the web or in the desktop app, go to Customize > Plugins > Add > Add marketplace > Add from a repository, enter `alvaro-cuesta/chess-study-skill`, and add `chess-study` ([instructions](https://support.claude.com/en/articles/13837440-use-plugins-in-claude)). It's saved to your account, so you also get it in Claude Code when you sign in with the same one.
- **ChatGPT** (not tested yet): download the `.skill` file from the [latest release](https://github.com/alvaro-cuesta/chess-study-skill/releases/latest), and upload it in Plugins > Skills > Add > Upload from your computer ([instructions](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)).
- **Other apps, or if that doesn't work:** upload the same `.skill` file as a skill. It's a ZIP file: if the app doesn't accept it, change its extension to `.zip`.

Then open a new chat and ask it something about chess. Some things are different in a chat app, because the skill runs on a temporary machine of theirs:
- **Your notes and games are lost with the chat, unless you keep them somewhere.** If the app has some storage connected, such as Google Drive, the skill can keep them there: see [Using it in several places](#using-it-in-several-places). If not, ask for a ZIP file of your chess before you leave a chat, and upload it at the start of the next.
- **Chess engines have to be installed again in each chat**, and may be slower than on your computer. The agent installs Stockfish by itself when it needs it.
- **It can only reach the sites that the app allows**, which can depend on your plan. If something fails, ask it to check the network access, and it will tell you what is blocked and what won't work.

### On your computer (Claude Code, Codex, Gemini CLI, Cursor...)

**The easy way:** paste this into your agent. It checks what you already have, and asks you before it installs anything.

```text
Install the chess-study skill for me: read https://raw.githubusercontent.com/alvaro-cuesta/chess-study-skill/main/docs-llm/INSTALLING.md and follow it.
```

<details>
<summary><b>By hand</b></summary>

You need [Python](https://www.python.org/) 3.11 or later. Then get the skill.

**In Claude Code**, install it as a plugin. In a session:

```text
/plugin install chess-study --marketplace alvaro-cuesta/chess-study-skill
```

Or in a terminal:

```sh
claude plugin install chess-study --marketplace alvaro-cuesta/chess-study-skill
```

**In other agents** (Codex, Gemini CLI, Cursor and many more), use the [skills installer](https://github.com/vercel-labs/skills), which needs [Node.js](https://nodejs.org/) 22.20 or later. It asks which agents you want it for:

```sh
npx skills add alvaro-cuesta/chess-study-skill -g
```

It sends anonymous usage data to its makers unless you set `DISABLE_TELEMETRY=1`.

**Without any installer**, get the repo with git or as a [ZIP file](https://github.com/alvaro-cuesta/chess-study-skill/archive/HEAD.zip), and copy its `.claude/skills/chess-study/` folder to where your agent looks for skills. For Codex, Gemini CLI and Cursor that's `~/.agents/skills/chess-study/`. For others, see your agent's documentation on skills.

</details>

Then start a new session and **just ask it something**. It only asks to download what your question needs. If you'd rather have everything ready, say "Set up chess-study for me": it proposes what would help you, with the sizes, and does the work.

If your agent runs commands in a sandbox, you may have to allow the sites that the skill uses. Ask it to check the network access, and it will tell you which ones.

### Updating it

Your games and notes aren't in the skill's folder, so you won't lose them.
- **Claude, on the web or in the desktop app:** it updates by itself if "Sync automatically" is on (Plugins > Add > Manage marketplaces, in the menu of `chess-study-skill`). To do it yourself, open `chess-study` in Plugins and select "Check for updates" in its "..." menu. If you get the skill in Claude Code through your Claude account, this updates it there too, the next time you start it.
- **Claude Code:** run `claude plugin update chess-study@chess-study` in a terminal and start a new session. Or turn on auto-update for `chess-study` in `/plugin` > Marketplaces.
- **With the skills installer:** `npx skills update chess-study -g`
- **With a file, or copied by hand:** get the new one and replace the old one.

## Optional downloads

You don't have to choose any of this now. When something would help with your question, the agent tells you what it adds and how big it is, and asks you first. The only exception is Stockfish in a chat app, where nothing is installed on your computer.

| | What it's for | Download |
|---|---|---|
| **Stockfish** | The strongest chess engine, and the one Lichess uses: finding the best moves, and checking what the agent tells you. The first one to get | 110 MB |
| **Maia** | An engine that plays like people of the rating you choose: which mistakes are normal at your level, or an opponent like the ones you meet | From 60 MB (170 MB on disk) |
| **Leela** | An engine known for its positional play, as a second opinion. It's much faster with an NVIDIA graphics card. On Linux and macOS you install it yourself | From 61 MB |
| **Endgame tables** | More exact engine analysis of endgames | 400 MB |
| **Other people's games** | Examples and exercises from real games: tournaments and online games from Lichess, Chess960 and other variants included, correspondence games from [Ajedrez Data](https://ajedrezdata.com/), and famous players from [PGN Mentor](https://www.pgnmentor.com/). You can also give it a PGN collection of your own | From under 1 MB for one player to a few hundred MB |
| **[CQLi](https://cql64.com)** | A fast search program, for unusual questions ("who had a mate in one and missed it?") and very large collections | 4 MB |

To get diagrams as PNG images, you also need Chrome, Edge or the cairosvg package for Python. Without them, you get them in other formats.

### Your Lichess account

Connecting it is optional too. It lets the agent see what players at your level play in an opening, and download your games faster. Ask it to log in to Lichess: it gives you a link, and you press "Authorize". It never sees your password, and it asks for no permissions unless you want it to read your private studies. If you prefer, you can [create a token](https://lichess.org/account/oauth/token) yourself, with no permissions, and give it that.

In a chat app, you have to do it again in each chat.

## Your files

On your computer, the agent keeps two folders, and tells you where they are:

- **Your chess**, in `Chess Study Skill` inside your Documents folder. It's the one to back up. If OneDrive or iCloud syncs your Documents, your notes go there too.
- **The downloads**, in your system's folder for application data. They can grow to several GB. If you delete them, the agent can get them again.

If you'd rather have them somewhere else, such as on another drive, tell the agent.

In the folder with your chess, you'll find:

| | |
|---|---|
| `games/` | One folder per game you've worked on: the PGN, engine analysis, diagrams and review |
| `knowledge/` | What the agent has learned about you: your accounts, lessons, strengths and preferences |
| `players/` | Profiles and game histories, yours and other players' |

The notes are Markdown files, so you can read them and correct them yourself.

### Using it in several places

Your lessons and games can follow you to another computer, or to a chat on your phone. Tell the agent where you want to use it, and it helps you set it up. There is one copy of your chess, in a place that you choose:

- **A folder that an app syncs**, such as Google Drive's. Your computers use it like any other folder, and a chat with that storage connected finds it by its name, `Chess Study Skill`. Have the app keep the folder available offline.
- **A private git repository**, if you use git. It keeps the history of your notes, and Claude's chats can read and change it too, if you give Claude access to it on GitHub.

Once it's set up, the agent keeps that copy up to date by itself, commits and pushes included. If you'd rather do that yourself, tell it. With Google Drive, a chat can add files but not change the ones there, so your lessons get its changes the next time you use the agent on your computer. Other chats see them right away.

This is new. It has been tried with Google Drive and with GitHub, in Claude's chats and on Windows. If something else doesn't work for you, [tell us](#reporting-problems-and-contributing).

## Reporting problems and contributing

Something wrong, bad coaching included, or missing? [Open an issue](https://github.com/alvaro-cuesta/chess-study-skill/issues). [CONTRIBUTING.md](CONTRIBUTING.md) says what to include, what to leave out for your privacy, and how to send changes.

## License

Copyright © 2026 Álvaro Cuesta. [GPL 3.0](LICENSE) or later: you can use, change and share it, and if you share it, changed or not, it must be under the same license and with its source code. Versions published before the live board was added were under the MIT license, and still are.

The live board uses [Chessground](https://github.com/lichess-org/chessground), the board of lichess.org (GPL 3.0 or later). The tools use [python-chess](https://github.com/niklasf/python-chess) (GPL 3.0 or later), which comes with the skill. The opening names come from Lichess's [chess-openings](https://github.com/lichess-org/chess-openings) (CC0). The chess pieces, on the board and in the example, are by [Colin M.L. Burnett](https://en.wikipedia.org/wiki/User:Cburnett) (GFDL, BSD and GPL).

The chess engines are installed separately, under their own licenses (GPL or AGPL), and so is CQLi (BSD). Maia-3's authors haven't said whether the AGPL of its code also covers its networks. This project isn't affiliated with Lichess, Chess.com or any AI company.
