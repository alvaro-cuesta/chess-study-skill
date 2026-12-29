# chess-study

This repo is the `chess-study` skill (`.claude/skills/chess-study/`), and also where it is used.

- **Using it** (studying games, coaching): follow `SKILL.md`. You don't need `docs-llm/`.
- **Changing it** (its docs, tools or tests, however small the change): read `docs-llm/DEVELOPING.md` first. It says when to read the other files there.

**When the skill lets you down while you use it, fix the skill, not only the answer**, without waiting to be asked: a tool crashes or misleads, the docs are wrong or leave something out, you do by hand what the skill should do, or the user corrects you on something that could happen again. Answer the user first, unless the problem blocks the answer or makes it wrong. Then read `docs-llm/DEVELOPING.md`, "Self-healing", and make the repair.
*Why:* the next session starts without this conversation, so a problem you only work around comes back.
