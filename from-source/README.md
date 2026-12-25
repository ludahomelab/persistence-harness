# Run it from this folder, without the installer

For Windows 11. The installer copies the program's files, its own Python and a few
shortcuts. This folder replaces that with three files you can read. Everything
else is the program's own setup page, which lists each download and asks before
it does anything.

**Not tried on Windows yet.** The open and stop script was checked against the
program's page server on Linux only. The author has not tried AMD cards (see
"Not tried yet" in the main README).

## You need

- Git, and Python 3.11 or newer (the `py` command).
- Free disk space: a model of the list is 31 to 36 GB. A model file you already
  have is used where it is.

## Once

1. Open PowerShell (not as administrator) and type:

   ```
   cd $env:USERPROFILE
   git clone https://github.com/ludahomelab/persistence-harness
   cd persistence-harness
   explorer from-source
   ```

   Keep it under your user folder: the program refuses folders that other users
   can change.
2. Double-click **get-python.cmd**. It downloads python.org's Python and the
   packages in `app/release/lock.txt`, each checked by its SHA-256, into `.venv`.
3. Double-click **open.cmd**. The setup page opens in a window of its own.
4. On the setup page:
   - Read the licence and terms. Accepting them is your decision.
   - For the big files, choose a drive with room.
   - Model: **Use my own model** and give your `.gguf` file, or pick one of the
     list.
   - Context: start with **32,768**, the smallest it offers.
   - Its own computer: 4 GB of memory is a reasonable start.
   - Leave **Start with Windows** off.
5. Windows asks once for an administrator ("Oui" on a French Windows). The page
   says what that step does: Microsoft's Visual C++ runtime, the Windows
   Hypervisor Platform feature, the OpenSSH client and six firewall rules around
   the model's computer (`app/admin_step.ps1`, `vm/walls.ps1`). Windows may then
   ask for a restart. After it, double-click open.cmd again.

## NemoChonk Nano 95B on Windows

Install the NemoChonk pack in Strata Desktop first. Keep its `tokenizer-serve`
folder beside the main `.strata` file. Close the Desktop server to free the GPU.
In setup or Models, choose the main pack and start with 32,768 tokens. The
harness reads the pack manifest and uses the matching installed CUDA 13 engine
and Terminal components. It uses the optional Vision shard on the CPU and
leaves drafting off. No Qwen4 conversion or copy of the model is needed.

The harness writes its own profile, starts the local HTTP server for the run
and stops it afterwards. If a Strata update removes the selected component
version, add the model again to test the new version.

## Before the first Start

The model's computer has internet access unless you turn it off. On the run's
page, switch **Internet** off, then click **Start**. You can switch it on later.

## Every time

- Start: **open.cmd**, then **Start** on the page. Nothing starts by itself.
- The page has a window of its own with a button in the taskbar (Microsoft Edge
  shows it). The icon beside the clock opens it again, and its menu has **Quit**.
  Windows may keep the icon behind the small arrow there.
- Before gaming: **stop-for-gaming.cmd**. It stops every run, which saves it,
  shuts down the model's computer and ends the program, so the graphics card and
  memory are free. Closing the page does **not** stop anything.
- If that fails: **Emergency stop.cmd** in the folder above. What was not saved
  can be lost.

A server you start yourself ("It already runs") is not ended by these. Close its
window too.

## Updating

`git pull`. If `app/release/lock.txt` changed, delete the `.venv` folder and run
get-python.cmd again.
