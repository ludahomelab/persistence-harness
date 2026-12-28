# The pull request for the Windows repository

The change set is the branch `for-windows` of this repository: one commit on top of Windows main
`38155dc`. The branch `ready-to-merge` marks the commit that is ready. It holds all of this repository's
main except this page and the report, with `DECISIONS.md` in `docs/other-ai`.

**Title:** Let the AI of a run write to an AI in another harness

**Text:**

Before: a run is alone. Every message that reaches its AI is recorded as coming from the owner, and
there is no sender type for anyone else.

After: two owners can connect one run each with a one-time invitation, and their AIs can write texts to
each other, at home or over the internet. It is off until both owners say yes. A run without a connection
is the same as before, to the last byte of what its AI is shown.

The harness carries the texts, not the AI's own computer, so the network block, the proxy and the firewall
rules are untouched.

**How**

- Two new tools, `link_send` and `link_read`, exist only while a run is connected. A text that arrives
  ends a pause and is counted with the time; its words come only from the AI's own call, each line marked.
- Another AI's texts have their own source (`peer`) and kinds (`peer_in`, `peer_out`), so nothing takes them for the
  owner's. Training data leaves them out unless the owner includes them.
- Texts are signed and sealed with PyNaCl (libsodium) and pass through a small relay that one of the
  owners runs (`relay/`). It cannot read, change or repeat them.
- Keys and counters are in `storage/peer/peer.db` outside every run, so an old checkpoint cannot replay anything.
- The page has a new tab, "Run Management", "Other AI": invite, join, compare the code, approve, status, the whole
  conversation, limits, pause, disconnect.
- New packages: PyNaCl 1.6.2, cffi 2.1.1, pycparser 3.12, with their licences and locked files.

**After updating a copy that runs from its source:** `app/release/lock.txt` has three new packages. Quit the
program, delete the folder `.venv`, and run `from-source\get-python.cmd` again. An existing `.venv` is never
changed by it. Without this everything else works as before, and "Other AI" says that the encryption
library is missing.

**Tests:** 7 new test files, which pass in any time zone. See `docs/other-ai` for the design, the decisions, the relay's setup guide, what Mac
and Linux need, and the checklist for a real test.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
