# Reporting problems and suggesting changes

[Open an issue](https://github.com/alvaro-cuesta/chess-study-skill/issues/new), after checking that it isn't [already there](https://github.com/alvaro-cuesta/chess-study-skill/issues). It doesn't have to be about code: bad coaching is a bug too.

**If a tool fails or gives a wrong result**, include:
- the command that was run and its full output (your agent can give you both);
- the game link, PGN or FEN;
- your operating system, your Python version, and the agent you use;
- the version of the skill, such as 0.1.0: it's in the name of the `.skill` file, and where your app shows the plugin. If you cloned the repo or downloaded it as a ZIP file, the commit or the day.

**If the coaching was wrong or unhelpful**, include the position, what you asked, what the agent said, and what you expected instead. Say which AI model you used, as the answers depend on it.

If you're happy to share it, the transcript of the conversation helps most: it shows what the agent looked at and where it went wrong, not only its answer. The part around the problem is enough. Many agents can export it (`/export` in Claude Code), or you can copy and paste it.

**If you have an idea**, describe what you were trying to do and what was missing. Needs that came up in real use come first.

Issues are public. Game links, PGNs and folder names can show your username, so leave them out if you'd rather not share it; a FEN is often enough. Read a transcript through before you post it: it can also contain your notes and anything else you told the agent. Never include your Lichess token.

## Contributing changes

[Pull requests](https://github.com/alvaro-cuesta/chess-study-skill/pulls) are welcome. For anything large, or that changes how the skill coaches, open an issue first so we can agree on the idea.

Read [DEVELOPING.md](docs-llm/DEVELOPING.md) before you start, and have your agent read it if it's helping you: it explains what belongs in the skill and why. In short:
- one change per pull request, saying why it's needed;
- a new version in `.claude-plugin/marketplace.json`, because merging publishes it. You can leave that to us: until it's there, the check called "The version is new" fails, and that's fine;
- a test with every fix or new feature;
- all the tests passing:

```sh
python -m unittest discover -s tests -b
```
