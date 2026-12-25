"""How the page is shown when the program is run from its folder. Nothing is opened: what would be
started is only written down."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "from-source"))
import harness_window as hw  # noqa: E402

PAGE = "http://127.0.0.1:1/host/enter?ticket=a"


class Window(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        places = {"ProgramFiles(x86)": str(self.root), "ProgramFiles": str(self.root / "none")}
        for one in (patch.dict("os.environ", places), patch.object(hw.webbrowser, "open")):
            self.addCleanup(one.stop)
            self.browser = one.start()

    def put_edge(self):
        program = self.root / "Microsoft/Edge/Application/msedge.exe"
        program.parent.mkdir(parents=True)
        program.touch()
        return program

    def test_edge_gives_it_a_window_of_its_own(self):
        program = self.put_edge()
        with patch.object(hw.subprocess, "Popen") as started:
            self.assertEqual(hw.show(PAGE), "in its own window")
        self.assertEqual(started.call_args.args[0], [str(program), f"--app={PAGE}"])
        self.browser.assert_not_called()

    def test_the_browser_without_edge_or_when_it_does_not_start(self):
        self.assertEqual(hw.show(PAGE), "in your browser")
        self.put_edge()
        with patch.object(hw.subprocess, "Popen", side_effect=OSError):
            self.assertEqual(hw.show(PAGE), "in your browser")
        self.assertEqual(self.browser.call_count, 2)

    def test_only_the_pages_own_window_is_brought_back(self):
        name, edge = "Persistence Harness", "Chrome_WidgetWin_1"
        for title in (name, f"ALERT (2) {name}", f"Ready - {name}"):
            self.assertTrue(hw.is_ours(title, edge, name), title)
        self.assertFalse(hw.is_ours(f"{name} - Microsoft Edge", edge, name))
        self.assertFalse(hw.is_ours(name, "MozillaWindowClass", name))

    def test_an_open_page_is_not_opened_twice(self):
        data = self.root / "Persistence Harness"
        with (patch.object(hw, "answers", return_value=True), patch.object(hw, "show_icon"),
              patch.object(hw, "bring_back", return_value=True) as back,
              patch.object(hw, "show") as shown, patch("builtins.print")):
            hw.open_page(data)
        back.assert_called_once_with("Persistence Harness")
        shown.assert_not_called()

    def test_the_page_opens_also_without_the_icon(self):
        with patch.object(hw.subprocess, "Popen", side_effect=OSError(2, "gone")), \
                patch("builtins.print"):
            hw.show_icon(self.root)


if __name__ == "__main__":
    unittest.main()
