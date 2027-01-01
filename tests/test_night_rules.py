"""When night mode starts a run and when it stops it. No program, no card and no clock is asked:
the harness is a stand-in and every look is given its time."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "from-source"))
import night  # noqa: E402

IDLE = (0.0, ("", 0.0))
BUSY = (60.0, ("render.exe", 60.0))
NIGHT, DAY = dt.datetime(2026, 1, 5, 2, 0), dt.datetime(2026, 1, 5, 12, 0)


class Harness:
    """Stands in for night.Program: a run, and what it was asked."""

    def __init__(self):
        self.asked, self.warning, self.refuses, self.broken = [], False, False, False
        self.seen = {"run": "r1", "state": "stopped_by_hand", "words": "stopped by hand",
                     "running": False, "pc": False, "internet": "off"}

    def ensure(self):
        pass

    def attention(self):
        return self.warning

    def look(self):
        if self.broken:
            raise OSError("no answer")
        return dict(self.seen)

    def start(self, run):
        self.asked.append(("start", run))
        if self.refuses:
            raise night.Refused("no")
        self.seen.update(state="running", words="running", running=True)

    def unload(self, run):
        self.asked.append(("unload", run))
        self.seen.update(pc=True)

    def stop_all(self):
        self.asked.append(("stop_all",))

    def release(self, run):
        self.asked.append(("release", run))
        self.seen.update(pc=False)

    def ended(self, state="stopped_by_hand", words="stopped by hand"):
        self.seen.update(state=state, words=words, running=False)


class Rules(unittest.TestCase):
    def setUp(self):
        self.harness, self.memory, self.saved = Harness(), {}, []
        self.clock = 1000.0
        self.night = self.made()

    def made(self, any_hour=False, **settings):
        return night.Night(self.harness, night.DEFAULTS | settings, self.memory,
                           lambda: self.saved.append(dict(self.memory)), any_hour)

    def tick(self, now=NIGHT, game="", use=IDLE, off=False, after=night.TICK):
        self.clock += after
        return self.night.tick(self.clock, now, game, use, off)

    def idle(self, seconds, **more):
        said = ""
        for _ in range(int(seconds // night.TICK)):
            said = self.tick(**more)
        return said

    def started(self):
        self.idle(11 * 60)
        self.assertEqual(self.harness.asked, [("start", "r1")])
        self.harness.asked.clear()

    # ---- starting

    def test_starts_after_the_idle_minutes_and_not_before(self):
        self.idle(10 * 60)
        self.assertEqual(self.harness.asked, [])
        self.assertEqual(self.tick(), "STARTED the run")
        self.assertEqual(self.harness.asked, [("start", "r1")])

    def test_remembers_the_start_before_it_asks_for_it(self):
        self.harness.start = lambda run: self.assertTrue(self.saved[-1]["ours"])
        self.idle(11 * 60)
        self.assertTrue(self.saved)

    def test_not_by_day(self):
        self.assertEqual(self.idle(20 * 60, now=DAY), "not night")
        self.assertEqual(self.harness.asked, [])

    def test_by_day_when_it_is_tried(self):
        self.night = self.made(any_hour=True, idle_minutes=1)
        self.idle(90, now=DAY)
        self.assertEqual(self.harness.asked, [("start", "r1")])

    def test_not_while_the_card_works_or_cannot_be_read(self):
        self.idle(20 * 60, use=(15.0, ("video.exe", 15.0)))
        self.assertIn("cannot be read", self.idle(20 * 60, use=None))
        self.assertIn("waiting: game.exe", self.idle(20 * 60, game="game.exe"))
        self.assertEqual(self.harness.asked, [])

    def test_use_begins_the_wait_again(self):
        self.idle(9 * 60)
        self.tick(use=BUSY)
        self.idle(9 * 60)
        self.assertEqual(self.harness.asked, [])

    def test_sleep_begins_the_wait_again(self):
        self.idle(9 * 60)
        self.tick(after=3600)
        self.assertEqual(self.harness.asked, [])

    def test_not_while_the_program_warns(self):
        self.harness.warning = True
        self.assertIn("shows a warning", self.idle(11 * 60))
        self.assertEqual(self.harness.asked, [])

    def test_a_refused_start_is_not_tried_again_that_night(self):
        self.harness.refuses = True
        self.idle(30 * 60)
        self.assertEqual(len(self.harness.asked), 1)
        self.harness.refuses = False
        self.idle(11 * 60, now=NIGHT + dt.timedelta(days=1))
        self.assertEqual(len(self.harness.asked), 2)

    def test_which_runs_may_be_started(self):
        good = self.harness.seen
        self.assertEqual(night.why_not(good), "")
        for words in ("stopped", "stopped at once"):
            self.assertEqual(night.why_not(good | {"state": "stopped", "words": words}), "")
        for change in (
            {"running": True}, {"state": "starting"}, {"state": "never_started"},
            {"state": "crashed", "words": "stopped: it ended without stopping cleanly"},
            {"state": "emergency_stopped", "words": "emergency stop in force"},
            {"state": "stopped", "words": "stopped: a checkpoint was loaded"},
            {"state": "stopped_by_harness"}, {"state": "ended_by_him"},
            {"pc": True}, {"internet": "on"}, {"internet": None}, {"internet": "unknown"},
        ):
            self.assertTrue(night.why_not(good | change), change)

    # ---- stopping

    def test_a_game_frees_the_card_first_and_then_stops(self):
        self.started()
        self.assertIn("stopping: a game (game.exe)", self.tick(game="game.exe"))
        self.assertEqual(self.harness.asked, [("unload", "r1"), ("stop_all",)])
        self.harness.ended()
        self.assertEqual(self.tick(game="game.exe"), "STOPPED the run")
        self.assertEqual(self.harness.asked[-1], ("release", "r1"))
        self.assertFalse(self.memory["ours"] or self.memory["held"])

    def test_a_program_on_the_card_counts_when_seen_twice(self):
        self.started()
        self.assertEqual(self.tick(use=BUSY), "the run is going")
        self.assertEqual(self.tick(), "the run is going")
        self.tick(use=BUSY)
        self.assertIn("render.exe is using the graphics card", self.tick(use=BUSY))
        self.assertIn(("stop_all",), self.harness.asked)

    def test_the_card_that_cannot_be_read_stops_nothing(self):
        self.started()
        self.assertEqual(self.idle(300, use=None), "the run is going")
        self.assertEqual(self.harness.asked, [])

    def test_the_end_of_the_night_and_off_need_no_unloading(self):
        for given, why in (({"now": DAY}, "the night is over"), ({"off": True}, "turned off")):
            self.setUp()
            self.started()
            self.assertIn(why, self.tick(**given))
            self.assertEqual(self.harness.asked, [("stop_all",)])

    def test_a_stop_that_does_not_end_is_asked_again(self):
        self.started()
        self.idle(night.STOP_AGAIN, now=DAY)
        self.assertEqual(self.harness.asked, [("stop_all",)])
        self.tick(now=DAY)
        self.assertEqual(self.harness.asked, [("stop_all",)] * 2)

    def test_stops_though_the_page_does_not_answer(self):
        self.started()
        self.harness.broken = True
        with self.assertRaises(OSError):
            self.tick(now=DAY)
        self.assertEqual(self.harness.asked, [("stop_all",)])

    def test_it_can_start_again_after_the_game(self):
        self.started()
        self.tick(game="game.exe")
        self.harness.ended()
        self.tick(game="game.exe")
        self.harness.asked.clear()
        self.idle(11 * 60)
        self.assertEqual(self.harness.asked, [("start", "r1")])

    # ---- what is not its own

    def test_a_run_started_by_hand_is_left_alone(self):
        self.harness.seen.update(state="running", words="running", running=True)
        self.idle(11 * 60)
        self.tick(game="game.exe")
        self.tick(now=DAY)
        self.assertEqual(self.harness.asked, [])

    def test_a_run_the_owner_stopped_stays_stopped_that_night(self):
        self.started()
        self.tick(after=night.TICK)
        self.idle(night.START_GRACE)
        self.harness.ended()
        self.assertIn("not again tonight", self.tick())
        self.assertEqual(self.idle(11 * 60), "not again tonight")
        self.assertEqual(self.harness.asked, [])

    def test_another_run_is_not_stopped(self):
        self.started()
        self.idle(night.START_GRACE)
        self.harness.seen.update(run="r2")
        self.tick(game="game.exe")
        self.assertEqual(self.harness.asked, [])

    # ---- the clock

    def test_the_hours(self):
        at = dt.datetime(2026, 1, 5)
        self.assertFalse(night.in_night(at.replace(hour=0, minute=59), night.DEFAULTS))
        self.assertTrue(night.in_night(at.replace(hour=1), night.DEFAULTS))
        self.assertFalse(night.in_night(at.replace(hour=6), night.DEFAULTS))
        late = night.DEFAULTS | {"start": "23:00"}
        self.assertTrue(night.in_night(at.replace(hour=23), late))
        self.assertTrue(night.in_night(at.replace(hour=5), late))
        self.assertFalse(night.in_night(at.replace(hour=12), late))
        # One night over midnight has one name.
        self.assertEqual(night.night_of(at.replace(hour=23), late),
                         night.night_of(at.replace(day=6, hour=5), late))


class TwoModels(unittest.TestCase):
    """A run with two models is started and stopped as one."""

    setUp, made, tick, idle, started = (getattr(Rules, name) for name in ("setUp", "made", "tick", "idle", "started"))

    def other(self, **change):
        self.harness.seen["beside"] = [{**{k: v for k, v in Harness().seen.items()}, "run": "r1b", **change}]

    def test_both_or_none(self):
        self.other()
        self.started()
        for change in ({"internet": "on"}, {"state": "never_started"}, {"running": True}, {"pc": True}):
            self.setUp()
            self.other(**change)
            self.assertIn("not started: ", self.idle(11 * 60))
            self.assertEqual(self.harness.asked, [])

    def test_it_goes_as_long_as_one_of_them_does(self):
        self.other()
        self.started()
        self.other(running=True, state="running")
        self.idle(night.START_GRACE)
        self.harness.ended()
        self.assertEqual(self.tick(), "the run is going")
        self.assertIn("the night is over", self.tick(now=DAY))
        self.other()
        self.assertEqual(self.tick(now=DAY), "STOPPED the run")

    def test_the_other_one_that_is_refused_is_said_and_stopped_with_the_first(self):
        self.other()
        self.harness.start = lambda run: self.harness.seen.update(running=True, state="running") or "no room"
        self.assertEqual(self.idle(10 * 60 + night.TICK), "STARTED the run, but not its other model: no room")
        self.assertIn("the night is over", self.tick(now=DAY))

    def test_what_is_asked_of_the_program(self):
        asked, one, two = [], "a" * 32, "b" * 32
        program = night.Program(Path())

        def page(method, path, body=None):
            asked.append((method, path, body))
            name = "First" if two not in path and (body or {}).get("run") != two else "Second"
            status = {"state": "stopped", "state_words": "stopped", "running": False, "pc": {"on": False}}
            answers = {"/api/runs": {"runs": [{"open": False}, {"open": True, "pair": {"members": [{"run": one}, {"run": two}]}}]},
                       "/api/internet": {"has": True, "state": "off"}, "/api/poll": {"status": status}}
            return {"X-Window-Run": name}, answers.get(path.split("?")[0], {})

        program._page = page
        seen = program.look()
        self.assertEqual((seen["run"], [x["run"] for x in seen["beside"]]), ("First", ["Second"]))
        self.assertEqual(night.why_not(seen), "")
        asked.clear()
        self.assertEqual(program.start("First"), "")
        program.unload("First")
        program.release("First")
        self.assertEqual(asked, [("POST", path, {**more, **of}) for path, more in (
            ("/api/power/start", {}), ("/api/power/stop-model", {}), ("/api/pc", {"on": False}))
            for of in ({"for_run": "First"}, {"run": two, "for_run": "Second"})])


class Games(unittest.TestCase):
    def found(self, path, **settings):
        one = night.Process(1, path.rsplit("\\", 1)[1], path)
        return night.game_program([one], night.DEFAULTS | settings)

    def test_by_folder(self):
        for path in (r"D:\SteamLibrary\steamapps\common\Some Game\game.exe",
                     r"C:\Program Files\Epic Games\Some\game.exe", r"C:\XboxGames\Some\game.exe"):
            self.assertEqual(self.found(path), "game.exe", path)
        for path in (r"C:\Windows\explorer.exe",
                     r"C:\Program Files\Epic Games\Launcher\Portal\EpicGamesLauncher.exe",
                     r"D:\steamapps\common\wallpaper_engine\wallpaper64.exe"):
            self.assertEqual(self.found(path), "", path)

    def test_by_the_settings(self):
        path = r"D:\Mine\mygame.exe"
        self.assertEqual(self.found(path, games=["MyGame.exe"]), "mygame.exe")
        self.assertEqual(self.found(path, games=["\\Mine\\"]), "mygame.exe")
        self.assertEqual(self.found(path, games=["\\Mine\\"], not_games=["mygame.exe"]), "")

    def test_only_drawing_and_computing_count(self):
        counters = [("pid_7_luid_0x0_0x1_phys_0_eng_0_engtype_3D", 20.0),
                    ("pid_7_luid_0x0_0x1_phys_0_eng_5_engtype_Compute_0", 5.0),
                    ("pid_7_luid_0x0_0x1_phys_0_eng_3_engtype_Copy", 50.0),
                    ("pid_8_luid_0x0_0x1_phys_0_eng_4_engtype_VideoDecode", 50.0), ("", 9.0)]
        self.assertEqual(night.per_program(counters), {7: 25.0})

    def test_the_desktop_is_no_game_but_keeps_the_card_from_idle(self):
        running = [night.Process(1, "dwm.exe"), night.Process(2, "game.exe", r"D:\g\game.exe")]
        self.assertEqual(night.card_use({1: 40.0, 2: 5.0}, running, night.DEFAULTS, []),
                         (45.0, ("game.exe", 5.0)))


if __name__ == "__main__":
    unittest.main()
