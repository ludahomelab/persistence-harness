# The relay in a container on Proxmox

**Optional.** You need a relay only to connect your AI with one in another harness, and only one of the two
owners runs it.

One line in the Shell of your Proxmox makes a small container (LXC) with the relay in it. It is for the
relay in your home, with both PCs in the same network or in one private network such as Tailscale. For two
homes over the internet, see [the VPS part of the other guide](RELAY-SETUP.md#d-a-vps-reached-over-the-internet).

You need Proxmox VE 9 on an Intel or AMD processor.

## Making it

1. On Proxmox's page click the name of the **server** on the left (not a VM or a container), then **Shell**.
2. Paste this line and press Enter:

   ```
   bash -c "$(curl -fsSL https://raw.githubusercontent.com/ludahomelab/persistence-harness/main/relay/proxmox/create.sh)"
   ```

3. Choose **Default**. **Advanced** asks for each setting: container ID, hostname, bridge, VLAN tag,
   address, port, disk, memory and cores. What you leave as it is stays usual. If more than one storage can hold the container, it asks which.
4. Look at the list and choose **Yes**. It takes one or two minutes.
5. At the end it shows the **address** and the **access key**. Type both on the page of the harness that
   sends the invitation.
6. The address has to stay the same. Give the container a fixed address in your router (the script shows the
   number of its network card), or choose **Advanced** and type a fixed one such as `192.168.1.20/24`.

To see the address and the key again: click the container, **Console**, and type `relay-info`.

What it makes: an unprivileged container with Debian 13, a disk of 2 GB (about 0.6 GB of it used), up to
512 MB of memory (about 30 MB used) and one core. It starts by itself with Proxmox. The Debian template is
downloaded for it and removed again, unless you have one already.

On Proxmox itself nothing else changes: no scheduled job, no service, no file. The script sends no statistics.

## Updating

**The relay:** click the container, **Console**, type `update`. Or paste the same line in the Shell again;
it finds the relay that is there and offers to update it. The access key, the connections, the waiting
messages and your settings stay. The new relay is tried before the old one is thrown away: if it does not
answer, the old one is put back with all it had.

**A relay made with the script of `persistence-harness-link`,** where this script was before: its `update` still
looks there. Paste the line above once in the Shell of the Proxmox host and choose the relay that is there. From
then on `update` looks here, and the address, the access key, the connections, the waiting messages and your
settings are the same as before. Do not use the earlier line again: it would point the relay back.

**Debian in the container:** like any other container. After an update of Python the relay starts again by
itself, so that it does not go on with the old one. Downloaded packages are not kept.

**If you use the tools of community-scripts.org:**

| Their tool | What it does here |
|---|---|
| LXC updater (Debian's packages), by hand or scheduled | Works. Nothing to set. |
| Updater for apps, for all containers | Leaves this container alone, because it is not one of theirs. The relay is updated with `update`. |
| The same, told to do this container by its number | Skips it with "Could not detect a valid service name". Nothing breaks. |

## Backup, snapshot, removal

Everything lies on the container's one disk, so Proxmox's own backup, snapshots, restore and **Remove** do
all of it. Nothing has to be set.

**What a backup or snapshot that is put back means for the texts.** The relay then stands where it stood
at that time, with the same access key:

- **Texts that came after it and still waited** are gone from the relay but not lost. The harness that sent
  them hands over again what was not confirmed, every 6 hours for up to 7 days.
- **Texts that waited then and were fetched since** come a second time. The other harness knows them and
  drops them.
- **Connections made after it** are not known any more. End them on both pages and make new ones.
- **Connections ended after it** are there again without use. They go by themselves after 90 days.

Do not let the restored container and the old one run at the same time: both would have the same address.

## Settings

They are in the file `/etc/harness-relay.env` in the container; what each one means is in
[RELAY-SETUP.md](RELAY-SETUP.md#settings). After a change, restart the container.

On Proxmox's page you can change these later: the hostname under **DNS**, the VLAN tag and the address under
**Network**, memory and cores under **Resources**. The container ID stays for good.

**On a VLAN:** both PCs with a harness must be allowed to reach the relay's address and port through your
router's firewall. The container itself needs the internet only to be made and updated. With a fixed address
the installer also asks for a DNS server, because the one of the Proxmox host may not be reachable from there.

## If something goes wrong

| What you see | What it means |
|---|---|
| "This is not the Shell of a Proxmox host" | You are in the Console of a VM or container. Click the name of the server, then Shell. |
| "The container got no address" | No DHCP on that network, or the wrong bridge or VLAN. Use **Advanced**. |
| "does not reach the internet" | The router or the name server that is named there. Look at DNS under the server's **System** on Proxmox's page. |
| "It did not work", and an offer to remove it | The reason stands in the Shell. Only the container that this run made is removed. |

The Console opens without a password. Who may open it is decided by Proxmox. Nobody can sign in to the
container over the network: its SSH server is switched off.

## Your first test

1. Make it as above. Does the page of the relay open at the address on your PC?
2. In the container's **Console** type `relay-info`. Are the address and the key the same as before?
3. Restart the container on Proxmox's page. Is the relay there again after half a minute?
4. In the Console type `update`. It should say "up to date".
5. Let one backup run, as your other containers have it.
6. Connect two harnesses through it, and send a text each way ([checklist](TEST-CHECKLIST.md)).

## What was checked, and what not

`tests/proxmox` puts Proxmox VE 9 on a virtual machine at GitHub, as Proxmox describes it, and tries all of
the above there. On 29 December 2026 that was Proxmox VE 9.3.1: installing with and without questions, a
container and a host started again, updates (also a broken one, a full disk and no internet), both tools
of community-scripts.org, snapshots, backups of all three kinds, restore and removal.

**On a real Proxmox:** on 29 December 2026 its owner installed the relay with the script and ran `update` in the
container. Both worked. Nothing more was reported from there.

Not checked on a real one: starting container and host again, snapshots, backup and restore, and a VLAN through a
real switch. Checked nowhere yet: ZFS and other storages than LVM-thin and a folder, a cluster, Proxmox Backup
Server, and two harnesses connected through this container.

Sources: Proxmox's [container manual](https://pve.proxmox.com/pve-docs/pct.1.html) of version 9.3.1, and its
guide for [Proxmox VE on Debian 13](https://pve.proxmox.com/wiki/Install_Proxmox_VE_on_Debian_13_Trixie).
