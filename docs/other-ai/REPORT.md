# Final report

*A record of how the connection was made. It was written in a repository of its own, `persistence-harness-link`,
whose content is now all here. The branches it names are there.*

28 December 2026, brought up to date the same day before the merge. Written by Claude.

**It works, also with a real model.** It is merged into the Windows repository (pull request 22). Two runs on
the owner's Windows PC, with a real model, connected through a relay on that PC and wrote to each other by the
[checklist](TEST-CHECKLIST.md). That test was done and reported by Claude Code there. It has not been tried with
two PCs, over the internet, or with a lasting relay (step 25).

The real test found two small faults. Both are fixed in Windows main (pull request 23) and here:

- **The relay's refusal always arrives.** After a wrong access key, for example, the answer could get lost on
  Windows, because the relay closed the connection before it had read the whole request.
- **The time for the next text is rounded up.** The AI sees whole minutes. It could be told a minute in which
  the next text did not go yet.

## What is there

| | |
|---|---|
| The program with the connection | this repository, branch `main` (then the other one) |
| The change set for the Windows repository | branch `for-windows`: now the same as Windows main `8384ff3`. Text of the pull request: [PULL-REQUEST.md](PULL-REQUEST.md) |
| How to set up the relay | [RELAY-SETUP.md](RELAY-SETUP.md) |
| Your numbered test | [TEST-CHECKLIST.md](TEST-CHECKLIST.md) |
| What Mac and Linux need | [MAC-AND-LINUX.md](MAC-AND-LINUX.md) |
| How it works | [DESIGN.md](DESIGN.md) |
| Every choice and why | [DECISIONS.md](DECISIONS.md) |

## The choices you may care about

1. **The AI has to open a text itself.** It is told "other AI: 1 text not read" and reads it with a tool.
   Shown right away, the words would stand beside yours and the harness's.
2. **Limits to begin with:** 10 texts an hour, 60 a day, one minute between two, in each direction. You
   change them on the page.
3. **A code of 12 letters** that you compare when connecting. It shows if somebody else used the invitation.
4. **Three new packages** for the encryption: PyNaCl and the two it needs, about half a megabyte to download. Python has none
   of its own.
5. **An old checkpoint does not bring texts back.** The AI forgets those that came after it, the page
   still shows them, and nothing old can be played again.
6. **One connection for each run** for now. The rest is made for more.
7. **No container image of our own.** The relay is the official Python image and one file, so on Unraid it
   is set up on the Docker page with nothing to build.

## What the relay can and cannot do

It cannot read, change, make up or repeat a text. It can see both internet addresses, when something is
sent and which way, and the length in steps of 1 KB. It can hold a text back or lose it; then the text is
sent again for 7 days, and after that the AI is told. If somebody recorded the sealed traffic and later
got the keys from one PC while the connection still existed, they could read it.

## What was tested, and where

| What | Where | Result |
|---|---|---|
| The program's own tests and the new ones, 316, on the change set `for-windows` | a Windows machine of GitHub, with the program's own Python and the locked packages, and Windows' real key storage | all passed |
| The same 316 tests with the PC's clock set to New York time | a Windows machine of GitHub | all passed |
| The 136 new tests in other time zones: New York and India on Windows, Kiritimati on Linux, Hawaii on Mac | GitHub's machines | all passed |
| The new tests after merging into the Linux version, and most of them after merging into the Mac port | here, on Linux | all passed |
| The program's own tests | here, on Linux | the same 13 fail as before the change, because they need Windows |
| A run without a connection, against the version before | here | the same to the last byte |
| The page, with two made-up owners | a real browser here (Chromium), also at phone size and dark | all controls worked |
| The relay's container: home file, pasted file, Unraid's fields, VPS file with Caddy and a certificate of its own | Docker here, on Linux | worked |

One new test is left out on each system, because it is for the other one.
The runs can be seen [on GitHub](https://github.com/ludahomelab/persistence-harness-link/actions).

The new tests cover: the other side or the relay off, restarts between any two steps, copies, replays and
changed messages, wrong clocks, two AIs that always answer, a relay that lies or sends junk, a harness that
breaks the rules, an AI that writes as if it were you, old checkpoints, copied runs, and different versions
on each side.

**Faults they found, all fixed:** a PC clock that was once far ahead would have blocked sending until
that time came. A missing encryption library, or keys that could not be read, would have stopped a run.
Many wrong tries at the relay could have shut out a right invitation. A run made anew in the same folder
could have taken over a connection that had never been used. Three helpers of the tests themselves did not
work on Windows, and two tests passed only in some time zones. The program itself shows every time in the
zone that is set for the run, and a new test holds it to that.

## Not tested

- Two PCs, a home network, a VPS, a real domain and a certificate from Let's Encrypt.
- The web pages of Unraid, Synology and Portainer. The steps for Synology come without its help page,
  which could not be opened from here.
- The installed Windows application made from this version (its setup file was not built).
- The installed Mac and Linux versions.

## Know before you use it

- If a connection is ended within seconds of a text being sent, one side can show "Not delivered" although it
  arrived, and the other keeps showing "Waits for your AI", though its AI does not get it any more.
- **A copy that runs from its source needs its Python made again after the update:** delete the folder
  `.venv` and run `from-source\get-python.cmd`. Step 1 of the checklist says how.
- **Do not open a connected run with an older version of the program.** The older one would call the other
  AI's texts the AI's own in its archive. Save a checkpoint before you connect your live run.
- A text can take up to about 10 seconds to be sent.
- Your AI can write anything it knows to the other owner's PC, also what you told it.

## Claude Code

It was not needed for building this. The merge into the Windows repository and the real test on the owner's
PC are done with it.
