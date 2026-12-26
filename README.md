# chess-study

A skill for AI agents that helps you learn from your chess games. Give your agent a Lichess or Chess.com link, and it goes through the game with you: where it turned, why a move was bad, and how you could have found a better one.

Stockfish says *what* went wrong. The skill makes the agent work out *why*, check it with the engine before telling you, and explain it at your level.

It follows the open [Agent Skills](https://agentskills.io/) format, so it isn't tied to one AI: any agent that supports the format, can run Python and has network access should be able to use it. You can use it in a chat app, with nothing to install on your computer, or with an agent that runs on your computer. Claude is supported both ways, in its chats and in Claude Code; other agents haven't been tested yet.

## Example

From Morphy's famous "Opera Game" (Paris, 1858). **Why was 9...b5 bad?**

<img src="docs/example.svg" width="360" alt="The position after 12. O-O-O. White's bishops pin the d7-knight to the king and the f6-knight to the queen, and the d1-rook attacks the d7-knight.">

> It attacks the bishop, but it also gives White a way to open lines against a king that is still in the centre: **10. Nxb5!** If Black takes, 10...cxb5 11. Bxb5+ Nbd7 12. O-O-O leads to this position. White has only two pawns for the knight, but both black knights are pinned, the queen shuts in the f8-bishop, and White's rook already attacks d7. Black can't hold it.
>
> **How to find it:** before you attack a piece with a pawn, look at what your opponent can capture, even at a cost, and which checks come next. Here that's Nxb5 and then Bxb5+. After 9...Na6 Black is still worse, but in the game.

## What you can ask

- "Review my last game: `<link>`"
- "Why is 15...Qxb5 bad here?"
- "Show me where I went wrong, but let me find the moves myself."
- "What do I keep getting wrong in my games?"
- "Which openings and endgames do I do worst in?"
- "Let's go over this game on a board." (only with an agent on your computer: it gives you a link to a board where you can both move the pieces, draw arrows and add notes)
- "What do people at my level play in this position?" (needs your [Lichess account](#optional-extras))
- "Show me the position after move 23."

It works with games, Lichess studies and broadcasts, PGN files and single positions (FEN).

It also remembers: the lessons from each game are written down, with how often you've missed them, so later reviews can build on them.

## Installing it

### In a chat app (Claude, ChatGPT)

Download the `.skill` file from the [latest release](https://github.com/alvaro-cuesta/chess-study-skill/releases/latest) and upload it as a skill. It's a ZIP file: if the app doesn't accept it, change its extension to `.zip`.

- **Claude:** first turn on code execution and network access in the settings. Then upload the file where you manage your skills ([instructions](https://support.claude.com/en/articles/12512180-use-skills-in-claude)).
- **ChatGPT** (not tested yet): Plugins > Skills > Add > Upload from your computer. OpenAI lists skills for Business, Enterprise, Healthcare and Edu plans ([instructions](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)).

The skill then runs on the app's servers, on a temporary machine:
- **Your files don't carry over to other chats.** Before you leave one, ask for a ZIP file of your `games/`, `knowledge/` and `players/` folders, and upload it at the start of the next. Without it, the skill still works, but it doesn't remember you or your lessons.
- **Stockfish is installed again in each chat**, and may be slower than on your computer.
- **It can only reach the sites that the app allows**, which can depend on your plan. Ask it to check the network access, and it will tell you what is blocked and what won't work.

### On your computer (Claude Code, Codex, Gemini CLI, Cursor...)

You need [Python](https://www.python.org/) 3.10 or later and python-chess:

```sh
python -m pip install --user chess
```

The agent can install Stockfish for you the first time it's needed.

Then get the skill, with git or as a [ZIP file](https://github.com/alvaro-cuesta/chess-study-skill/archive/HEAD.zip):

```sh
git clone https://github.com/alvaro-cuesta/chess-study-skill.git
```

Copy its `.claude/skills/chess-study/` folder to where your agent looks for skills:

| Agent | Copy it to |
|---|---|
| Claude Code | `~/.claude/skills/chess-study/` |
| Codex, Gemini CLI | `~/.agents/skills/chess-study/` |
| Cursor | `~/.claude/skills/chess-study/` |
| Others | See your agent's documentation on skills |

To try it without copying anything, start Claude Code or Cursor in the folder you cloned: the skill is already in place.

If your agent runs commands in a sandbox, you may have to allow the sites that the skill uses. Ask it to check the network access, and it will tell you which ones.

**To update it:** run `git pull` in the folder you cloned, or download the ZIP file again, and replace the copied folder with the new one. Your games and notes aren't in it.

### Optional extras

- **Access to Lichess with your account**, to see what players at your level play in an opening. The masters' database works without it. There are two ways, and in a chat app you have to repeat either one in each chat:
  - **Log in:** ask the agent to log in to Lichess. It gives you a link, and you press "Authorize". It never sees your password, and it asks for no permissions unless you want it to read your private studies.
  - **Use your own token:** [create one](https://lichess.org/account/oauth/token) with no permissions, and give it to the agent or save it in `.secrets/lichess_token` in the folder you study in.
- **Chrome, Edge or cairosvg**, for diagrams as PNG images. SVG and HTML work without them.
- **Endgame tables** (about 400 MB), for more exact engine analysis of endgames. The agent asks before downloading them.

## Your files

On your computer, everything is saved in the folder where you start the agent, so use the same one each time. In a chat app, the same folders are on the temporary machine.

| Folder | What's in it |
|---|---|
| `games/` | One folder per game: the PGN, engine analysis, diagrams and review |
| `knowledge/` | What the agent has learnt about you: your accounts, lessons, strengths and preferences |
| `players/` | Profiles and game histories, yours and other players' |
| `.engines/` | Stockfish, and the endgame tables if you downloaded them |
| `.board/` | The live board's address and log |
| `.secrets/` | Your Lichess token, if you use one |

You can read and edit the notes: they are Markdown files. This repository's `.gitignore` leaves all these folders out. If you keep your own folder in git, do the same there, above all for `.secrets/`.

## Reporting problems and contributing

Something wrong, bad coaching included, or missing? [Open an issue](https://github.com/alvaro-cuesta/chess-study-skill/issues). [CONTRIBUTING.md](CONTRIBUTING.md) says what to include, what to leave out for your privacy, and how to send changes.

## License

Copyright © 2026 Álvaro Cuesta. [GPL 3.0](LICENSE) or later: you can use, change and share it, and if you share it, changed or not, it must be under the same license and with its source code. Versions published before the live board was added were under the MIT license, and still are.

The live board uses [Chessground](https://github.com/lichess-org/chessground), the board of lichess.org (GPL 3.0 or later). The opening names come from Lichess's [chess-openings](https://github.com/lichess-org/chess-openings) (CC0). The chess pieces, on the board and in the example, are by [Colin M.L. Burnett](https://en.wikipedia.org/wiki/User:Cburnett) (GFDL, BSD and GPL).

[python-chess](https://github.com/niklasf/python-chess) and [Stockfish](https://stockfishchess.org/) are installed separately, under their own licenses (GPL). This project isn't affiliated with Lichess, Chess.com or any AI company.
