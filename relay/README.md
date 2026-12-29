# The relay (optional)

**Persistence Harness runs without this folder.** The relay is only for connecting your AI with an AI in
another harness, which is off until both owners agree. One of the two owners runs it; the other one needs
nothing from here. The Windows installer does not contain it, and nothing starts it for you.

It passes sealed texts on and cannot read them.

| Where you want to run it | What to use | Guide |
|---|---|---|
| Docker: Unraid, Synology, Portainer | `paste-home.yaml`, or `compose.yaml` with `relay.py` beside it | [Setting up the relay](../docs/other-ai/RELAY-SETUP.md) |
| Proxmox VE 9, without Docker | `proxmox/create.sh`, by one line in the Shell | [The relay on Proxmox](../docs/other-ai/PROXMOX.md) |
| A VPS, over the internet | `paste-vps.yaml`, or `compose.vps.yaml` with `relay.py` beside it | [The VPS part](../docs/other-ai/RELAY-SETUP.md#d-a-vps-reached-over-the-internet) |
