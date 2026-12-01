"""Guard release launcher structure against accidental batch label corruption."""
import json
import os
from pathlib import Path
import re
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


PROJECT = Path(__file__).resolve().parents[1]


class LauncherTests(unittest.TestCase):
    def test_launcher_has_single_entry_points(self):
        source = (PROJECT / "start.bat").read_text(encoding="utf-8")
        labels = re.findall(r"(?m)^:([A-Za-z][A-Za-z0-9]*)\s*$", source)
        self.assertEqual(len(labels), len(set(labels)))
        for required in ("ConsoleTools", "Usage", "LaunchApp", "LaunchClassic", "CheckConsoleUpdates"):
            self.assertIn(required, labels)
        self.assertNotIn("xcopy", source.lower())
        self.assertNotIn("tsr_update.zip", source.lower())

    def test_console_option_forwarding_does_not_shift(self):
        source = (PROJECT / "start.bat").read_text(encoding="utf-8")
        body = source.split("\n:ConsoleTools\n", 1)[1].split("\n:Usage\n", 1)[0]
        self.assertNotIn("\nshift\n", body.lower())
        self.assertIn(r"src\console_tools.py %TOOL% %2 %3", body)

    def test_separate_console_requirements_and_launcher(self):
        source = (PROJECT / "start.bat").read_text(encoding="utf-8")
        self.assertIn('set "REQUIREMENTS_FILE=requirements-console.txt"', source)
        self.assertIn('goto :ConsoleTools', source)
        console = (PROJECT / "Run Console.bat").read_text(encoding="utf-8")
        self.assertIn("--console", console)
        self.assertIn("start.bat", console)

    @unittest.skipUnless(os.name == "nt", "Windows batch launcher")
    def test_launcher_runs_from_an_installation_folder_with_an_exclamation_mark(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = root / "CreatorStudios! Suite"
            project.mkdir()
            copyfile(PROJECT / "start.bat", project / "start.bat")
            (project / "src").mkdir()
            (project / "src" / "console_tools.py").write_text(
                "import json, pathlib, sys\n"
                "print(json.dumps([str(pathlib.Path.cwd()), *sys.argv[1:]]))\n",
                encoding="utf-8",
            )
            environment = project / "venv"
            subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(environment)],
                           check=True, capture_output=True, timeout=20)
            env = dict(os.environ, PATH=str(environment / "Scripts") + os.pathsep + os.environ["PATH"])
            game = str(root / "My Sims game")
            result = subprocess.run(
                ["cmd.exe", "/d", "/c", "call", str(project / "start.bat"), "--doctor", "--game", game],
                cwd=root, env=env, capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout), [str(project), "doctor", "--game", game])


if __name__ == "__main__":
    unittest.main()
