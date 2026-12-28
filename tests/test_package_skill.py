import json
import sys
import unittest
import zipfile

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
        self.assertFalse([n for n in names if "__pycache__" in n or "test" in n])
        front = skill_md.split("\n---\n")[0]
        self.assertRegex(front, r'\nmetadata:\n  version: "\d{4}-\d\d-\d\d_\d{4}')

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
        self.assertNotIn("version", plugin)  # so that each commit is an update
        readme = (root / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"claude plugin install {plugin['name']} --marketplace alvaro-cuesta/", readme)
        self.assertIn(f"claude plugin update {plugin['name']}@{catalog['name']}", readme)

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
