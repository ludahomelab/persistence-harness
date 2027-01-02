"""Remote access: which Tailscale accounts may ask to connect. Tailscale is a stand-in here; the
entry is the real one, on a free port of this PC."""
import http.client
import socket
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from app import remote
from app.devices import Devices
from app.entry import OTHER_ACCOUNT, Entry, Login
from app.front import Front

HOST = "pc.example.ts.net"
OWN, OTHER, THIRD = "own@example.com", "other@example.com", "third@example.com"
OPENED = {"Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "navigate"}


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name).resolve()  # (the short form, RUNNER~1, is refused as a link is)
        self.remote = self.made()

    def made(self):
        made = remote.Remote(self.data, object(), tool=SimpleNamespace(stop=mock.Mock()))
        made.look = lambda: {"also": made.also}
        return made

    def name(self, login, asker=None):
        return self.remote.answer("POST", "/api/remote/account", {"login": login}, asker)


class TheSetting(Case):
    def test_nobody_else_at_first(self):
        self.assertEqual(self.remote.also, "")

    def test_kept_for_the_next_start_and_removed(self):
        self.assertEqual(self.name(" Other@Example.com "), (200, {"also": OTHER}))
        self.assertEqual(self.made().also, OTHER)
        self.assertEqual(self.name("")[0], 200)
        self.assertEqual((self.remote.also, self.made().also), ("", ""))

    def test_an_added_device_cannot_change_it(self):
        self.assertEqual(self.name(OTHER, asker=object())[0], 403)
        self.assertEqual(self.remote.also, "")

    def test_what_is_no_account_is_refused(self):
        self.name(OTHER)
        for login in (None, 5, "name", "a@b c", "*@", "@example.com", "a@b@c", "x" * 254 + "@y"):
            with self.subTest(login):
                self.assertEqual(self.name(login)[0], 400)
        self.assertEqual(self.remote.also, OTHER)

    def test_a_file_that_cannot_be_read_lets_nobody_in(self):
        file = self.data / "host" / "remote-account.json"
        file.parent.mkdir()
        for text in ("", "[]", "{}", '{"login": 5}', '{"login": "*"}'):
            with self.subTest(text):
                file.write_text(text, "utf-8")
                self.assertEqual(self.made().also, "")

    def test_not_saved_is_nobody(self):
        self.name(OTHER)
        with mock.patch.object(Path, "replace", side_effect=OSError):
            self.assertEqual(self.name(THIRD)[0], 500)
        self.assertEqual(self.remote.also, "")


class TheEntry(Case):
    def setUp(self):
        super().setUp()
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.port = free.getsockname()[1]
        local = Front(0, lambda: None, {}, lambda: "")
        self.addCleanup(local.server_close)
        now = remote.SignedIn(OWN, HOST, frozenset({"100.64.0.1"}))
        devices = Devices(lambda: self.data)
        self.addCleanup(devices.close)
        self.entry = Entry(local, devices, Login(lambda: now), port=self.port,
                           service=SimpleNamespace(made=lambda *_: True))
        self.entry.mark = "mark"
        self.entry.also = lambda: self.remote.also
        self.remote.also_changed = self.entry.cut_others
        self.assertTrue(self.entry.open(HOST, 443))
        self.addCleanup(self.entry.close)

    def get(self, login, path="/", **more):
        headers = {"Host": HOST, "X-Forwarded-For": "100.64.0.9", **OPENED, **more}
        if login is not None:
            headers["Tailscale-User-Login"] = login
        line = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            line.request("GET", path, headers=headers)
            answer = line.getresponse()
            return answer.status, answer.read().decode()
        finally:
            line.close()

    def asks(self, login, **more):
        status, page = self.get(login, **more)
        return status == 200 and "Add this device" in page

    def test_only_the_own_account_at_first(self):
        self.assertTrue(self.asks(OWN))
        status, page = self.get(OTHER)
        self.assertEqual(status, 403)
        self.assertIn(OTHER_ACCOUNT[0], page)
        self.assertNotIn(OWN, page)

    def test_the_named_account_may_ask_and_no_other(self):
        self.name(OTHER)
        self.assertTrue(self.asks(OWN))
        self.assertTrue(self.asks(OTHER))
        self.assertEqual(self.get(THIRD)[0], 403)
        self.assertEqual(self.get("")[0], 403)
        self.assertEqual(self.get(None), (403, ""))

    def test_it_still_has_to_be_allowed(self):
        self.name(OTHER)
        status, said = self.get(OTHER, "/api/state")
        self.assertEqual(status, 403)
        self.assertIn("not added", said)

    def test_the_other_checks_hold_for_it_too(self):
        self.name(OTHER)
        for more in ({"Tailscale-Funnel-Request": "?1"}, {"Host": "else.example.ts.net"},
                     {"Sec-Fetch-Site": "cross-site"}, {"Origin": "https://example.com"}):
            with self.subTest(more):
                self.assertEqual(self.get(OTHER, **more)[0], 403)

    def test_removed_is_shut_out_at_once(self):
        self.name(OTHER)
        self.assertTrue(self.asks(OTHER))
        self.name("")
        self.assertEqual(self.get(OTHER)[0], 403)
        self.assertTrue(self.asks(OWN))

    def test_removing_ends_its_open_connections_only(self):
        self.name(OTHER)
        ends = {}
        for login in (OWN, OTHER):
            here, there = socket.socketpair()
            self.addCleanup(here.close)
            self.addCleanup(there.close)
            here.settimeout(0.3)
            self.assertTrue(self.entry._front.lets_in(login, OWN, there))
            ends[login] = here
        self.name("")
        self.assertEqual(ends[OTHER].recv(1), b"")
        with self.assertRaises(TimeoutError):
            ends[OWN].recv(1)


if __name__ == "__main__":
    unittest.main()
