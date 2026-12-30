import datetime as dt
import json
import re
import sys
import unittest
import zipfile
from unittest import mock

from helpers import SCRIPTS, TempDirTest, run

sys.path.insert(0, str(SCRIPTS.parents[3] / "scripts"))
import package_skill  # noqa: E402


class Package(TempDirTest):
    def test_the_archive_has_the_skill_and_nothing_else(self):
        self.assertEqual(run(package_skill.main, "--out", self.dir)[0], 0)
        (archive,) = self.dir.glob("chess-study-*.skill")
        with zipfile.ZipFile(archive) as z:
            names = z.namelist()
            skill_md = z.read("chess-study/SKILL.md").decode()
        self.assertTrue(all(n.startswith("chess-study/") for n in names))
        self.assertIn("chess-study/data/openings.tsv", names)
        self.assertFalse([n for n in names if "__pycache__" in n or "test" in n or ".claude-plugin" in n])
        self.assertIn("chess-study/agents/openai.yaml", names)
        front = skill_md.split("\n---\n")[0]
        self.assertRegex(front, r'\nmetadata:\n  version: "\d+\.\d+\.\d+\+[\w-]+"$')
        self.assertIn(front.split('"')[-2], archive.name)

    def test_only_a_release_has_the_bare_version(self):
        """Two different files must never have the same name."""
        skill, version = SCRIPTS.parent, package_skill.plugin_version()
        clock = mock.Mock(**{"datetime.now.return_value": dt.datetime(2026, 12, 30, 11, 46, 33)})
        for changed, release, expected in (("", True, version), ("", False, f"{version}+abc1234"),
                                           (" M SKILL.md", False, f"{version}+abc1234-dirty-2026-12-30-114633")):
            answers = {"log": "abc1234", "status": changed}
            with (self.subTest(expected), mock.patch.object(package_skill, "dt", clock),
                  mock.patch.object(package_skill, "git", lambda *a: answers[a[0]])):
                self.assertEqual(package_skill.build_version(skill, release), expected)
        with mock.patch.object(package_skill, "git", lambda *a: " M SKILL.md"), self.assertRaises(SystemExit):
            package_skill.build_version(skill, True)

    def test_the_two_licenses_are_the_same(self):
        """GitHub looks for it in the root; the skill is shipped with its own."""
        root = SCRIPTS.parents[3]
        self.assertEqual((root / "LICENSE").read_text(encoding="utf-8"),
                         (SCRIPTS.parent / "LICENSE").read_text(encoding="utf-8"))

    def test_the_repo_installs_the_same_skill_as_a_plugin(self):
        root = SCRIPTS.parents[3]
        catalog = json.loads((root / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        (plugin,) = catalog["plugins"]
        self.assertEqual((root / plugin["source"]).resolve(), SCRIPTS.parent.resolve())
        self.assertEqual(package_skill.validate(root / plugin["source"]), plugin["name"])
        self.assertRegex(plugin["version"], r"^\d+\.\d+\.\d+$")  # changing it publishes a release
        manifest = json.loads((SCRIPTS.parent / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], plugin["name"])
        self.assertNotIn("version", manifest)  # it would win over the one that publishes
        self.assertEqual(set(plugin), {"name", "source", "version"})  # the rest is only in plugin.json
        readme = (root / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"claude plugin install {plugin['name']} --marketplace alvaro-cuesta/", readme)
        self.assertIn(f"claude plugin update {plugin['name']}@{catalog['name']}", readme)

    def test_the_icons_are_there(self):
        skill = SCRIPTS.parent
        manifest = json.loads((skill / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        chatgpt = (skill / "agents" / "openai.yaml").read_text(encoding="utf-8")
        icons = [manifest["icon"], *re.findall(r'icon_\w+: "(.+)"', chatgpt)]
        self.assertEqual(len(icons), 3)
        for icon in icons:
            self.assertTrue((skill / icon).is_file(), icon)

    def skill(self, front):
        folder = self.dir / "my-skill"
        folder.mkdir(exist_ok=True)
        (folder / "SKILL.md").write_text(f"---\n{front}\n---\ntext\n")
        return folder

    def test_bad_front_matter_is_refused(self):
        self.assertEqual(package_skill.validate(self.skill("name: my-skill\ndescription: x")), "my-skill")
        for front in ("name: other\ndescription: x", "name: my-skill", "description: x",
                      "name: my-skill\ndescription: x: y", "name: my-skill\ndescription: x #y",
                      f"name: my-skill\ndescription: {'x' * 1025}"):
            with self.subTest(front[:40]), self.assertRaises(SystemExit):
                package_skill.validate(self.skill(front))


if __name__ == "__main__":
    unittest.main()
