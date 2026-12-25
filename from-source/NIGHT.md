# Night mode (off until you turn it on)

Between **1 AM and 6 AM**, when the graphics card is idle, night mode starts the
run. When a game starts, or at 6 AM, it stops it (saved). It runs with no window.
Nothing changes in the steps of [README.md](README.md) until you run `night-on.cmd`.

**Tried on one Windows PC**, with stand-ins for the games. See
[What was tried](#what-was-tried).

## First, by hand

1. Do the steps in README.md and start a run yourself, with **Internet** off.
2. **night-check.cmd** shows what night mode sees. Run it once with nothing going
   on, then once with a game running: it waits 30 seconds, so go back into the
   game. The game should show.
3. **night-try.cmd** runs night mode in a window at any hour, waiting 1 minute of
   idle instead of 10. Stop your run first. Watch it start the run, then open a
   game and watch it stop. End it with Ctrl+C. Closing the window with the X
   leaves the run going: use stop-for-gaming.cmd then.

## Then

- **night-on.cmd** turns it on. It comes back at every sign-in.
- **night-off.cmd** turns it off and stops a run that night mode started.

## What it will and will not do

- It starts only a run that you have started by hand before, that was last
  stopped normally, with the internet switch **off**. It never touches that
  switch. It starts nothing after an emergency stop or while the program shows a
  warning.
- It stops only a run that it started.
- If you stop its run yourself, it does not start it again until the next night.
- For a game it first unloads the model, then saves and shuts down. With NemoChonk
  the card was free about 5 seconds after the stop began and everything had ended
  after about 10. A reply that takes long can make it a few minutes.
- After a game it starts the run again when the card was idle for the 10 minutes
  and it is still night.
- It sees a game by the folder it runs from (Steam, Epic, Xbox, Riot, GOG,
  Ubisoft, EA, Roblox, Minecraft), or by another program using 30 % of the card
  or more. A game outside those folders that barely uses the card is missed.
  Another program that works the card hard counts as a game, also a model in
  Strata Desktop or another server beside the run.
- It looks every 15 seconds. A game in one of those folders is seen at the next
  look. One that is told only by its use of the card has to show in two looks in
  a row.
- A program that only holds memory of the card and does nothing with it is not
  seen. Close Strata Desktop's server before the night: the run may not fit beside
  it.
- The PC must be **on, in Windows, signed in to your account and awake**. It
  cannot wake a sleeping PC or start a shut down one, and there is none of this
  in Ubuntu. Once a run is going, the program itself keeps Windows awake.
- If someone else games in their own Windows account, night mode runs only while
  yours stays signed in, and it may see their games only by how much they use the
  card.
- The model must be run by the program. A model server that you started
  yourself keeps the card however the run is stopped.

## Changing it

Make `%LOCALAPPDATA%\Persistence Harness\night.json` with only what you want
different, then run night-off.cmd and night-on.cmd (night mode reads it only when it begins):

```json
{
  "start": "01:00",
  "stop": "06:00",
  "idle_minutes": 10,
  "games": ["mygame.exe", "\\My Games\\"],
  "not_games": ["some-tool.exe"]
}
```

What it did is written in `%LOCALAPPDATA%\Persistence Harness\night\night.log`.

## What was tried

On 25 December 2026, on Windows 11 with an i5-12600H and an RTX 5060 Ti 16 GB, over
Remote Desktop. The run used NemoChonk through the installed Strata, its own computer
and no internet. The idle time was shortened to 1 minute.

| Tried | What happened |
|---|---|
| night-check.cmd, with a run going, and with a game | Showed the hours, the card, the run and the game |
| night-try.cmd, card idle | Started the run after 1 minute |
| The model itself works the card at 70 to 80 % | The run goes on |
| Another program (OpenCL) works the card | Stopped after two looks, 44 seconds |
| A program in a `steamapps\common` folder | Stopped at the next look, 3 seconds |
| That program still open afterwards | Waits, starts again 1 minute after its end |
| Ctrl+C in night-try.cmd with its run going | Stopped the run, then ended |
| night-on.cmd, its window closed after | Watches with no window, started the run |
| The night ends (moved to a few minutes ahead) | Stopped the run |
| The sign-in entry, run by hand | Watches again |
| night-off.cmd with its run going | Stopped the run, the sign-in entry is gone |

After every stop no engine and no virtual machine was left, and the card's memory was
free. The program itself stays open, without the card.

This found one fault, now mended: night mode took the run's own NemoChonk engine for a
game and stopped the run as soon as the model worked, again and again.

**Not tried:** a real game, a real sign-in to Windows (its entry was run by hand), a PC
that sleeps, a second Windows account, a whole night with the usual times, and AMD cards.
