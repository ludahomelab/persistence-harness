# Night mode (off until you turn it on)

Between **1 AM and 6 AM**, when the graphics card is idle, night mode starts the
run. When a game starts, or at 6 AM, it stops it (saved). It runs with no window.
Nothing changes in the steps of [README.md](README.md) until you run `night-on.cmd`.

**Not tried on Windows.** The starting, stopping and waiting rules were tested on
Linux, and the requests against the program's real page server there. Reading
the graphics card and the list of programs, the sign-in entry and the four
`.cmd` files have never run.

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
- For a game it first unloads the model, which frees the card in about 15 to 30
  seconds, then saves and shuts down, which can take a few minutes more.
- It sees a game by the folder it runs from (Steam, Epic, Xbox, Riot, GOG,
  Ubisoft, EA, Roblox, Minecraft), or by another program using 30 % of the card
  or more. A game outside those folders that barely uses the card is missed.
  Another program that works the card hard counts as a game.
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
different, then run night-off.cmd and night-on.cmd:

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
