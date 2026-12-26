"""How the page is shown when the program is run from its folder. Nothing is opened: what would be
started is only written down."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "from-source"))
import harness_window as hw  # noqa: E402

DATA = Path("Persistence Harness")


class Page(unittest.TestCase):
    def test_it_opens_in_the_usual_browser_with_the_icon(self):
        with (patch.object(hw, "ensure_host") as host,
              patch.object(hw, "ask", return_value={"ticket": "a b"}),
              patch.object(hw, "said", return_value={"address": "http://127.0.0.1:1/"}),
              patch.object(hw.webbrowser, "open") as browser,
              patch.object(hw.subprocess, "Popen") as started, patch("builtins.print")):
            hw.open_page(DATA)
        host.assert_called_once_with(DATA)
        browser.assert_called_once_with("http://127.0.0.1:1/host/enter?ticket=a%20b")
        # the icon is the only program started: no browser window of its own
        started.assert_called_once()
        self.assertIn(str(hw.ROOT / "from-source" / "icon.ps1"), started.call_args.args[0])

    def test_the_page_opens_also_without_the_icon(self):
        with patch.object(hw.subprocess, "Popen", side_effect=OSError(2, "gone")), \
                patch("builtins.print"):
            hw.show_icon(DATA)


if __name__ == "__main__":
    unittest.main()
