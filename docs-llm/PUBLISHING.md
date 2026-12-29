# Publishing the skill

How a new version reaches people, and what they see of it. The rules for changing the skill are in `DEVELOPING.md`.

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
- The version says what an update means for the people who have the skill: the last number for fixes, the middle one for something new, the first one if they have to do something, such as installing a newer Python. While it starts with 0, the middle one covers that too.
- `.claude-plugin/marketplace.json` lets Claude Code and Claude's apps install the skill from the repo as a plugin. Its `version` is the only one, and changing it is how the skill is published (the user's idea, 2026-12-28). What people see about the plugin (name, author, icon) is in the skill's `.claude-plugin/plugin.json`, without a version, because that one would win. `claude plugin validate` warns that it's missing; Anthropic's directory may want it there, if we ever submit the plugin.
  *Why:* it had none, so each push to `main` was an update in Claude Code, finished or not, and nobody could tell which version they had. We had left it out in case someone forgot to change it, but if that is how we publish, forgetting only means "not yet".
- With that `plugin.json`, Claude Code loads the skill in this repo as a plugin, and then not the one from the user's Claude account (tried on 2026-12-28). That's what we want here: the copy being changed is the one in use.
- `agents/openai.yaml` has the name and the icon for ChatGPT. It comes from OpenAI's docs, and hasn't been tried. Claude shows no icon of ours yet: the one in `plugin.json` is only for Anthropic's directory. The skill's icon is in `assets/`, and `web/` has only what the live board uses. `assets/icon.png` is `assets/icon.svg` at 512 × 512, and it's also in `docs/social-preview.png`, so change them together. The live board has its own, `web/live.svg`: a red dot says "live", which the skill as a whole isn't. Its `!!` is blue, although Lichess's sign, on our boards, is green. Under 32 pixels, where it can't be read, the SVG leaves only the blue circle (the user's choices, 2026-12-29).
- `scripts/package_skill.py` (top level, not part of the skill) builds the `.skill` file into `.dist/` and checks `SKILL.md`'s front matter.
