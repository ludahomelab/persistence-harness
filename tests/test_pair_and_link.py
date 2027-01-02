"""The original's pair (two models in one run, harness/peer_messages.py) and this version's Link to an AI in another
harness (harness/peer.py), in the same run. The first must stay as the original made it, and what came from outside must
never pass for a message of the other model. The loops, the relay and both stores are real; the replies are written here."""
import json
import unittest
from unittest import mock

from made_up_peers import Loop, MadeUpRelay, Side, connect, folder, plain_keys
from made_up_run import MESSAGE, Run
from test_training_data import Case as TrainingCase

from harness import archive as A
from harness import cloud_messages, link_before, local_client, peer, peer_messages, peers, wake
from harness.model import say, text

FROM_THERE = "Seven grey herons stand by the old mill pond waiting for the morning boat to leave the quay"


class Three(unittest.TestCase):
    """`A` and `B` are the two of a pair, on one PC. `A` also has a Link to `F`, in a harness elsewhere."""

    def setUp(self):
        plain_keys(self)
        self.channels = folder(self)
        patch = mock.patch.object(peers, "home", lambda: self.channels)
        patch.start()
        self.addCleanup(patch.stop)
        self.relay = MadeUpRelay(self)
        self.a, self.b, self.f = (Side(self, name) for name in ("one", "two", "far"))
        connect(self.relay, self.a, self.f)
        peers.Peers().connect(self.a.run, self.b.run)
        self.A, self.B, self.F = (Loop(self, side) for side in (self.a, self.b, self.f))
        for side, loop in ((self.a, self.A), (self.b, self.B), (self.f, self.F)):
            loop.step(say(text("I begin.")))
            side.started(loop)

    def carry(self):
        for side in (self.a, self.f, self.a):
            side.work()
        for loop in (self.A, self.F):
            loop.h.link._arrived()

    def now(self, loop, minutes=5):
        """All that the model was shown from its beginning to the end of a pause: a message that waits is shown before
        it is asked next, so it can also stand before the pause."""
        loop.call("pause", minutes=minutes)
        rows = loop.h.db.execute("SELECT content FROM messages WHERE role='user' ORDER BY id")
        return "\n\n".join(b.get("text") or b.get("content") for row in rows for b in json.loads(row["content"]))

    def both(self):
        self.F.call("link_send", text=FROM_THERE)
        self.B.call("send_message", text="a word from beside")
        self.carry()

    def meanwhile(self, loop, act, minutes=30):
        """What a pause gives back in which `act` happens."""

        class Slept(list):
            def append(self, seconds):
                super().append(seconds)
                if len(self) == 1:
                    act()

        loop.slept = Slept()
        return loop.call("pause", minutes=minutes)

    def opening(self, loop):
        """What the newest context was opened with."""
        no = loop.h.store.get("context_no")
        row = loop.h.db.execute("SELECT content FROM messages WHERE context_no=? ORDER BY seq LIMIT 1", (no,)).fetchone()
        return json.loads(row["content"])


class BothInOneRun(Three):
    def test_each_has_the_tools_of_what_it_is_connected_to(self):
        both = {"send_message", "link_send", "link_read"}
        for loop, has in ((self.A, both), (self.B, {"send_message"}), (self.F, {"link_send", "link_read"})):
            self.assertEqual(both & set(loop.tools), has)
        for loop, told in ((self.A, True), (self.B, False), (self.F, True)):
            self.assertEqual("# Another AI" in loop.h.description, told)

    def test_the_two_of_the_pair_take_turns(self):
        for k in range(4):
            sender, other = (self.A, self.B) if k % 2 == 0 else (self.B, self.A)
            got = self.meanwhile(other, lambda: self.assertEqual(sender.call("send_message", text=f"turn {k}"), "sent"))
            self.assertRegex(got, rf"\n\n\[message on the channel, item \d+, [^]]+\]\nturn {k}$")
            # The one with a Link is told that no text of the other kind waits, above the message and not as one.
            line = f"\n{wake.NO_LINK_TEXT}"
            self.assertEqual(got.count("other AI"), int(other is self.A))
            self.assertEqual(line in wake.split_mail(got)[0], other is self.A)
            self.assertLess(sum(other.slept), 60)

    def test_both_write_at_the_same_time(self):
        self.A.call("send_message", text="from the first")
        self.B.call("send_message", text="from the second")
        self.assertIn("]\nfrom the second", self.now(self.A))
        self.assertIn("]\nfrom the first", self.now(self.B))
        for loop in (self.A, self.B):
            self.assertEqual(len(loop.items(A.PEER_IN)), 1)
            self.assertFalse(loop.h.peer.waits(loop.h.store))

    def test_one_of_each_at_once(self):
        got = self.meanwhile(self.A, self.both)
        line, messages = wake.split_mail(got)
        self.assertIn("other AI: 1 text not read", line)
        self.assertRegex(messages, r"\A\[message on the channel, item \d+, [^]]+\]\na word from beside\Z")
        self.assertNotIn("herons", got)
        self.assertIn(f"\n> {FROM_THERE}\n[end of the text from the other AI]", self.A.call("link_read"))
        # Each in kinds and sources of its own, and the other one of the pair has nothing of the Link.
        kinds = [(r["kind"], r["source"]) for r in self.A.h.db.execute("SELECT kind, source FROM items WHERE kind LIKE 'peer%' OR kind LIKE 'link%' ORDER BY id")]
        self.assertEqual(sorted(kinds), [(A.LINK_IN, A.LINK), (A.PEER_IN, A.PEER)])
        self.assertNotIn("herons", str([r["text"] for r in self.B.h.db.execute("SELECT text FROM items")]))

    def test_an_answer_goes_where_it_was_sent(self):
        self.A.call("send_message", text="for the one beside")
        self.A.call("link_send", text="for the one elsewhere")
        self.carry()
        self.assertIn("for the one beside", self.now(self.B))
        self.assertIn("other AI: 1 text not read", self.now(self.F))
        self.assertIn("> for the one elsewhere", self.F.call("link_read"))
        for loop, other in ((self.B, "for the one elsewhere"), (self.F, "for the one beside")):
            self.assertNotIn(other, str([r["text"] for r in loop.h.db.execute("SELECT text FROM items")]))

    def test_the_marks_of_one_are_not_those_of_the_other(self):
        names = {getattr(at, name) for at in (peer, peer_messages) for name in ("UNSENT", "TAKEN")}
        self.assertEqual(len(names), 4)
        # A dead relay, and the store of the pair broken: each only stops its own.
        self.relay.stop()
        self.A.call("link_send", text="later")
        self.assertEqual(self.A.call("send_message", text="now"), "sent")
        self.assertIn("]\nnow", self.now(self.B))
        (self.channels / peers.FILE).write_bytes(b"no database" * 100)
        self.assertIn("was not sent", self.A.call("send_message", text="into nothing"))
        self.relay.start()
        self.carry()
        self.assertIn("other AI: 1 text not read", self.now(self.F))

    def test_a_restart_with_something_of_each_under_way(self):
        self.B.call("send_message", text="while it was off")
        self.F.call("link_send", text=FROM_THERE)
        self.A.close()
        self.a.work(), self.f.work(), self.a.work()
        self.A = Loop(self, self.a)
        peer_messages.at_start(self.a.run, self.A.h.archive, self.fail)
        got = self.now(self.A)
        self.assertIn("other AI: 1 text not read", got)
        self.assertEqual(got.count("while it was off"), 1)
        self.assertEqual(self.now(self.A).count("while it was off"), 1)

    def test_only_the_pairs_messages_are_carried_into_the_next_context(self):
        self.F.call("link_send", text=FROM_THERE)
        self.carry()
        self.B.call("send_message", text="a word from beside")
        self.now(self.A)
        self.A.call("link_read")
        self.A.call("link_send", text="an answer for elsewhere")
        self.A.next_context()
        opening = json.dumps(self.opening(self.A))
        self.assertIn("[arrived on the channel: item", opening)
        self.assertIn("a word from beside", opening)
        block = opening[opening.index("messages from its final"):opening.index("[end of the messages on the channel carried over]")]
        for words in ("herons", "an answer for elsewhere"):
            self.assertNotIn(words, block)

    def test_the_time_line_is_cut_where_its_messages_begin(self):
        """`line_role` "events": only the clock is the system's, and the count of the Link is not."""
        self.meanwhile(self.A, self.both)
        rows = self.A.h.db.execute("SELECT role, content FROM messages ORDER BY id").fetchall()
        messages = [{"role": r["role"], "content": json.loads(r["content"])} for r in rows]
        *_, result, message = local_client.to_openai_messages([{"type": "text", "text": "x"}], messages, line_role="events")
        self.assertEqual((result["role"], message["role"]), ("tool", "user"))
        self.assertIn("other AI: 1 text not read", result["content"])
        self.assertTrue(message["content"].endswith("a word from beside"))

    def test_how_an_item_is_labelled(self):
        self.F.call("link_send", text=FROM_THERE)
        self.carry()
        self.B.call("send_message", text="a word from beside")
        self.now(self.A)
        self.A.call("link_read")
        self.A.call("link_send", text="x")
        self.A.call("send_message", text="y")
        label = lambda kind: wake.describe_source(self.A.h.archive.get(self.A.items(kind)[-1]["id"]))  # noqa: E731
        outside = "a text from another AI, in another harness"
        self.assertEqual(label(A.LINK_IN), outside)
        self.assertEqual(label(A.PEER_IN), peer_messages.ARRIVED_LABEL)
        self.assertEqual(label(A.LINK_OUT), "you sent this to another AI")
        self.assertEqual(label(A.PEER_OUT), peer_messages.SENT_LABEL)
        read = self.A.h.db.execute("SELECT id FROM items WHERE kind=? AND source=?", (A.OBSERVATION, A.LINK)).fetchone()
        self.assertEqual(wake.describe_source(self.A.h.archive.get(read["id"])), outside)


class TheTimeAfterResults(unittest.TestCase):
    """This version's own short line of the time is a clock field like the original's."""

    LINE = "[time: 2027-01-15 08:00 UTC-5]"

    def test_it_is_the_clocks(self):
        for line in (self.LINE, f"{self.LINE[:-1]}; {wake.NO_LINK_TEXT}]"):
            self.assertEqual(wake.clock_parts(line), ("", line, ""))
            self.assertEqual(wake.mark_event(line), f"[automatic event]\n{line}")
        for text_ in (f"{self.LINE} and more", f"more\n{self.LINE}", "[time: soon]", f"{self.LINE}\n"):
            self.assertEqual(wake.clock_parts(text_), (text_, "", ""))
            self.assertEqual(wake.mark_event(text_), text_)

    def test_that_no_text_waits_is_the_clocks_in_the_whole_line_too(self):
        """Otherwise it would reach the model as a message of its own, in the place of a person's."""
        whole = lambda *said: wake.now_block(123, 60, [], [], [], "UTC", watches=said)  # noqa: E731
        self.assertEqual(wake.clock_parts(whole(wake.NO_LINK_TEXT)), ("", whole(wake.NO_LINK_TEXT), ""))
        for said in ("other AI: 1 text not read", f"{wake.NO_LINK_TEXT} or so"):
            self.assertEqual(wake.clock_parts(whole(said)), ("", whole(), said))

    def test_on_each_kind_of_connection(self):
        turn = [{"role": "assistant", "content": [{"type": "tool_use", "id": "s", "name": "shell", "input": {"command": "ls"}}]},
                {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "s", "content": "a.txt"}, {"type": "text", "text": self.LINE}]}]
        sent = local_client.to_openai_messages([{"type": "text", "text": "x"}], turn, line_role="events")
        self.assertEqual(sent[-1], {"role": "system", "content": self.LINE})
        self.assertIn("[automatic event]", str(cloud_messages._turns(turn, True)))


class ARunFromBefore(unittest.TestCase):
    """One of this version's runs with a Link from before 1.3.0: its items stand under the names that the original
    uses for a pair now."""

    def setUp(self):
        self.run_ = run = Run(self)
        run.context()
        self.came = run.item(A.PEER_IN, A.PEER, FROM_THERE, message="m1", said=1.0, came=1.0)
        self.sent = run.item(A.PEER_OUT, A.SELF, "an answer", message="m2")
        self.read = run.item(A.OBSERVATION, A.PEER, f"> {FROM_THERE}", tool="link_read")
        run.store.set("peer_offered", "c1")
        run.store.set("peer_unread", [])

    def test_its_marks_go_on_under_links_names_and_no_others(self):
        run, left = self.run_, [{"to": "c1", "mid": "m2", "item": self.sent}]
        run.store.set("peer_taken", None)
        run.store.set("peer_unsent", left)
        run.store.set("peer_unread", [self.came])
        link_before.rename_marks(run.store)
        peer_messages.at_start(run.folder, run.archive, self.fail)
        now = {key: run.store.get(key) for key in (peer.UNSENT, peer.TAKEN, peer.UNREAD, peer.OFFERED, "peer_unsent", "peer_unread")}
        self.assertEqual(now, {peer.UNSENT: left, peer.TAKEN: None, peer.UNREAD: [self.came], peer.OFFERED: "c1",
                               "peer_unsent": None, "peer_unread": None})
        mark = [{"item": 1, "ts": 1.0, "connection": "c", "message": "m"}]
        run.store.set("peer_unsent", mark)
        link_before.rename_marks(run.store)
        self.assertEqual((run.store.get("peer_unsent"), run.store.get(peer.UNSENT)), (mark, left))

    def test_what_came_from_outside_still_says_so(self):
        label = lambda item: wake.describe_source(self.run_.archive.get(item))  # noqa: E731
        self.assertEqual({label(self.came), label(self.read)}, {"a text from another AI, in another harness"})
        self.assertEqual(label(self.sent), "you sent this to another AI")

    def test_it_is_not_carried_over_as_the_other_models(self):
        from harness import carry
        from harness.config import Settings

        run = self.run_
        run.store.set("peer_unsent", None)
        s = Settings(data_dir=run.folder / "data", world_dir=run.folder / "world", door="none")
        prev = {"no": run.no, "ended_ts": run.ts}
        self.assertEqual(carry._carried_peers(run.db, s, prev, 6000, False), (None, []))
        pair = run.item(A.PEER_IN, A.PEER, "a word from beside", connection="c", message="m3")
        self.assertEqual(carry._carried_peers(run.db, s, prev, 6000, False)[1], [pair])

    def test_the_page_shows_it(self):
        from ui.life import Life

        self.run_.store.set("peer_unsent", None)
        life = Life(life_folder=self.run_.folder, allow_first_start=True)
        self.addCleanup(life.close)
        rows = life.db.rows("SELECT * FROM items ORDER BY id")
        self.assertIn("an answer", str(life._items_out(rows)))


class InTrainingData(TrainingCase):
    SHORT = "Good evening"

    def setUp(self):
        super().setUp()
        run = self.run_
        run.context()
        run.message(MESSAGE)
        run.reply(say="I answer nobody.")
        run.ts += 1
        own = run.archive.get(run.item(A.MAIL_IN, A.OWNER, MESSAGE))
        channel = [run.archive.get(run.item(A.PEER_IN, A.PEER, words, connection="c", message=words[:3]))
                   for words in (FROM_THERE, self.SHORT)]
        run.shown(wake.now_block(run.ts, None, [own], [], [], "UTC", peers=channel))
        (use,) = run.reply(("send_message", {"text": "A reply of my own."}), say="I write back.")
        run.results((use, "sent"))

    def test_what_the_other_model_wrote_is_left_out_like_another_ais(self):
        from harness.details import training

        self.assertIs(training.overview(self.run_.db)["peer"], True)
        said = self.export()
        for words in ("herons", self.SHORT, "lighthouse"):
            self.assertNotIn(words, said)
        self.assertEqual(said.count("[a text from another AI was left out]"), 2)
        self.assertIn("A reply of my own.", said)

    def test_each_with_its_own_choice(self):
        said = self.export(peer=True)
        self.assertIn("herons", said)
        self.assertIn(self.SHORT, said)
        self.assertNotIn("lighthouse", said)
        said = self.export(messages=True)
        self.assertNotIn("herons", said)
        self.assertNotIn(self.SHORT, said)
        self.assertIn("lighthouse", said)


del TrainingCase

if __name__ == "__main__":
    unittest.main()
