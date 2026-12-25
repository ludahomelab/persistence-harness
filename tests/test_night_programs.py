"""What night mode takes for the harness's own programs, and what for a game."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "from-source"))
import night  # noqa: E402

HOME = r"C:\Users\someone"
ROOT = HOME + r"\persistence-harness"
FOLDERS = [ROOT, HOME + r"\AppData\Local\Persistence Harness"]
STRATA = HOME + r"\AppData\Local\Strata\components"
NEMO = STRATA + r"\shapes\nemochonk\engine\0.1.94-windows-x86_64-cuda-cuda13\strata-nemochonk.exe"
SETTINGS = night.DEFAULTS


def program(pid, path, parent=0, born=None):
    return night.Process(pid, path.rsplit("\\", 1)[1], path, parent, pid if born is None else born)


RUN = [program(10, ROOT + r"\.venv\Scripts\python.exe"),
       program(20, STRATA + r"\control\0.1.94\python\python.exe", 10),
       program(30, NEMO, 20)]
GAME = program(50, r"D:\Somewhere\shooter.exe")


class OwnPrograms(unittest.TestCase):
    def use(self, use, running, going=True):
        return night.card_use(use, running, SETTINGS, FOLDERS, going)

    def test_the_runs_own_nemochonk_is_no_game(self):
        self.assertEqual(self.use({30: 90.0}, RUN), (0.0, ("", 0.0)))

    def test_a_game_beside_it_is_seen(self):
        self.assertEqual(self.use({30: 60.0, 50: 35.0}, [*RUN, GAME]), (35.0, ("shooter.exe", 35.0)))

    def test_nemochonk_of_strata_desktop_is_another_program(self):
        desktop = [program(5, HOME + r"\AppData\Local\Programs\Strata\Strata.exe"),
                   program(6, NEMO, 5)]
        self.assertEqual(self.use({6: 80.0}, desktop, going=False)[1], ("strata-nemochonk.exe", 80.0))
        both = self.use({30: 50.0, 6: 40.0}, [*RUN, *desktop])
        self.assertEqual(both, (40.0, ("strata-nemochonk.exe", 40.0)))

    def test_a_server_the_run_only_talks_to(self):
        server = program(7, r"D:\llama\llama-server.exe")
        self.assertEqual(self.use({7: 90.0}, [server]), (0.0, ("", 0.0)))
        # It works for somebody else as long as no run of night mode is going.
        self.assertEqual(self.use({7: 90.0}, [server], going=False)[0], 90.0)

    def test_a_reused_number_is_no_parent(self):
        orphan = program(8, r"D:\Somewhere\shooter.exe", parent=10, born=3)
        self.assertEqual(self.use({8: 70.0}, [*RUN, orphan])[1], ("shooter.exe", 70.0))

    def test_parents_in_a_circle_end(self):
        circle = [program(1, r"D:\a.exe", 2, 0), program(2, r"D:\b.exe", 1, 0)]
        self.assertEqual(self.use({1: 40.0}, circle)[0], 40.0)

    def test_a_folder_of_nearly_the_same_name_is_not_ours(self):
        other = program(9, ROOT + r"-old\game.exe")
        self.assertEqual(self.use({9: 40.0}, [other])[1], ("game.exe", 40.0))

    def test_the_card_cannot_be_read(self):
        self.assertIsNone(self.use(None, RUN))


@unittest.skipUnless(sys.platform == "win32", "asks Windows")
class ThisPc(unittest.TestCase):
    def test_the_list_of_programs_tells_parents_and_births(self):
        import os
        names = {one.pid: one for one in night.processes()}
        me = names[os.getpid()]
        self.assertTrue(me.path.lower().endswith(".exe"))
        self.assertEqual(me.parent, os.getppid())
        self.assertGreater(me.born, 0)


if __name__ == "__main__":
    unittest.main()
