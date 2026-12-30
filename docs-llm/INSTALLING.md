# Installing chess-study

For you, the AI agent that was asked to install this skill, or to update it. You do the work: the person only says yes or no, and hears at the end how to use it.

These are goals and things that are easy to miss, not steps. **Look up how to do each thing in the current documentation of the agent you are, and of any installer you use**, because apps change faster than this file. The [README](https://github.com/alvaro-cuesta/chess-study-skill#installing-it) has steps for people that worked when they were written: they can help, but the documentation wins.

## Which one you are

Settle this first, because the rest depends on it. The same name, and even the same model, can be several products that keep skills in different places: Claude's chats aren't Claude Code, and ChatGPT isn't Codex, even inside one app. Go by where your commands run, not by your name:

- **On the person's own computer**, such as Claude Code or Codex in a terminal or an editor: you can install the skill yourself.
- **On a temporary machine**, such as Claude's or ChatGPT's chats, or a coding agent's session in the cloud: you can't, because what you install there is lost. The last section is for you.

Then read the documentation of that product, not of its sibling, and tell the person which one you're installing it in. Having it in one doesn't mean having it in the other, so ask whether they use both **before** you choose where to put it. One may bring it to the other, but maybe only in one direction: a skill in someone's Claude account also reaches Claude Code where they sign in with that account, while one installed in Claude Code stays there. For someone who uses both, the account is the better place, and then there is no second copy. If neither brings it to the other, each needs its own.

## What there is to install

- `chess-study` turns an agent into a chess coach. It follows the open [Agent Skills](https://agentskills.io/) format: one folder, `.claude/skills/chess-study/` in the repository `alvaro-cuesta/chess-study-skill`. The whole folder is needed, and nothing else from the repository.
- The repository is also a plugin marketplace for Claude, called `chess-study`, with one plugin of the same name. For both Claude's chats and Claude Code that's the best way, though each has its own way to add it, because they then get each new version, and not whatever was on `main` that day. For other agents, use their own way to add a skill, or an installer of skills.
- It needs Python 3.11 or later and network access. No chess engine yet: the skill gets one, with their permission, when a question needs it.

## What to achieve

1. **Know what is there** before you propose anything: their Python, and whether they already have the skill.
2. **Have their yes.** Say in one message what you will install or change, and how. Propose it for all their projects, not only the current one.
3. **One copy of the skill, up to date, that loads.** Find the folder where it ended up, and run the `scripts/setup/folders.py` inside, to check that it's complete and that Python can use it: it only shows where their files are or could be, and changes nothing. Leave choosing those folders to the skill, which does it with them the first time.
4. **They know how to go on:** they only have to ask about chess, for example "Review my last game" with its link, and can ask to set up chess-study if they'd rather have everything ready. Tell them also how it gets updated.

## Easy to miss

- **A second copy.** With two, the old one may be the one that loads. So if they have one, update it, in the way it was installed. In Claude Code it can also come from their Claude account, and then it's updated in Claude's app, not by you.
- **Updating a copy made by hand** means replacing the whole folder. Move the old one out of the folder for skills instead of deleting it: they may have changed something, and left there it would load too. Their games and notes aren't normally in it, but look.
- **Updates that never come.** What comes from third parties, like this, often doesn't update by itself unless that is turned on. See how it is in theirs, and offer to turn it on, or they'll stay on today's version without knowing. If it can't update by itself, say so, and that they can ask you for it now and then.
- **Python that isn't.** On Windows, `python` can be only a link to the Microsoft Store. A version that is too old may have a newer one next to it, under another name.
- **Where an installer puts it.** Some install for the current project only, or for other agents too. Find out how to choose the agent that you are, and all their projects.
- **Installers that ask questions** wait for an answer that you may not be able to give: look for the option that skips them. Some send usage data to their makers, so tell the person, or turn it off. Don't install Node.js only to use one: copying the folder is enough.
- **Your sandbox**, if you have one, may block the network or writing outside the current folder. Ask for permission instead of giving up. The skill will also need the network later, for Lichess and Chess.com, so see whether that has to be allowed too.
- **A new session** is usually needed before the skill loads. If they want to go on in this one, read the installed `SKILL.md` and follow it.

## On a temporary machine

The person has to add the skill to their account in the app itself, once. Find out how it's done today in theirs, and guide them. Of the goals above, theirs are one copy, knowing how to go on and how it gets updated. You can't check their Python or the installed folder. Besides that:

- In Claude, they add the repository as a marketplace, as above, and cloud sessions of Claude Code get it from the account too. Where an app only takes a file, it's the `.skill` file of the [latest release](https://github.com/alvaro-cuesta/chess-study-skill/releases/latest). It's a ZIP file with another extension, so change that if the app doesn't accept it. A file doesn't update by itself.
- The skill has to run code and reach the network, and both can be turned off: in the app, in the settings of the cloud machine, or by whoever manages their account. Some only let some sites through. You don't have to find out which: in the new chat, they can ask the skill to check the network, and it says what is blocked and what won't work.
- They need a new chat afterwards. Their files don't carry over from one to the next by themselves. If the app lets them connect some storage, such as Google Drive, the skill can keep their notes there, and asks before it does. If not, before leaving a chat they can ask for a ZIP file of their `data/` folder, and bring it to the next.
