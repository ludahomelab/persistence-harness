#!/usr/bin/env bash
# Sets the relay up inside its container, or updates it there. Both go the same way, so that an update
# also brings what changed around the relay. create.sh calls it, and so does the command `update`.
#
#   inside.sh install <relay.py>
#   inside.sh update <relay.py>
#
# Kept by an update: the access key, the connections, the messages that wait, and the settings in
# /etc/harness-relay.env. If the new relay does not answer, the old one and its data are put back.

set -Eeuo pipefail

SERVICE=harness-relay
PROGRAM=/opt/harness-relay
DATA=/var/lib/harness-relay
SETTINGS=/etc/harness-relay.env
UNIT=/etc/systemd/system/harness-relay.service
LOG=/var/log/harness-relay-setup.log
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8
# pct exec hands the umask of the host's shell on; with a strict one the relay could not read its program.
umask 022

say() { printf '  %s\n' "$*"; }
good() { printf '  \033[32m✓\033[0m %s\n' "$*"; }
stop() {
  printf '\n  \033[31m✗\033[0m %s\n' "$*" >&2
  exit 1
}
logged() {
  "$@" >>"$LOG" 2>&1 || {
    tail -n 20 "$LOG" >&2
    stop "This did not work: $*"
  }
}

[[ $# == 2 && "$1" =~ ^(install|update)$ && -f "$2" ]] || stop "Use: inside.sh install|update <relay.py>"
mode="$1" new="$2"
[[ "$(id -u)" == 0 ]] || stop "This needs the root user."
! command -v pct >/dev/null || stop "This belongs inside the container, not on the Proxmox host."
grep -q '^ID=debian$' /etc/os-release || stop "This was made for Debian."
[[ "$mode" == install || -f "$PROGRAM/relay.py" ]] || stop "There is no relay here to update."
: >"$LOG"

# --- What is needed from Debian. The daily or weekly updates of Debian itself are not done here.

if [[ "$mode" == install ]]; then
  say "Bringing Debian up to date ..."
  logged apt-get update
  logged apt-get -y -o Dpkg::Options::=--force-confold dist-upgrade
fi
if ! command -v python3 >/dev/null || ! command -v curl >/dev/null; then
  [[ "$mode" == install ]] || logged apt-get update
  logged apt-get -y install --no-install-recommends python3 curl ca-certificates
fi
python3 -I -c 'import sys; compile(open(sys.argv[1], encoding="utf-8").read(), "relay.py", "exec")' "$new" 2>>"$LOG" ||
  stop "The downloaded relay is damaged. Nothing was changed."
[[ "$mode" == update ]] || good "Debian is ready"

# --- The parts around the relay. A file is only written when it differs.

changed=""
# put <file> <mode>: the text comes from the standard input.
put() {
  local next
  mkdir -p "$(dirname "$1")"
  next="$(mktemp "$(dirname "$1")/.new.XXXXXX")"
  cat >"$next"
  if [[ -f "$1" ]] && cmp -s "$next" "$1"; then
    rm -f "$next"
    return
  fi
  chmod "$2" "$next"
  mv -f "$next" "$1"
  changed+=" $1"
}

id "$SERVICE" >/dev/null 2>&1 ||
  logged useradd --system --user-group --no-create-home --home-dir "$DATA" --shell /usr/sbin/nologin "$SERVICE"

if [[ ! -f "$SETTINGS" ]]; then
  put "$SETTINGS" 600 <<END
# Settings of the relay. What each one means: docs/other-ai/RELAY-SETUP.md, "Settings".
# An update never changes this file. After a change:  systemctl restart harness-relay
RELAY_PORT=${RELAY_PORT:-8787}
#RELAY_KEEP_DAYS=7
#RELAY_MAX_STORAGE_MB=200
#RELAY_MAX_WAITING=500
#RELAY_MAX_ROOMS=50
#RELAY_MAX_MESSAGE_KB=64
END
fi

old_unit="$(cat "$UNIT" 2>/dev/null || true)"
put "$UNIT" 644 <<END
[Unit]
Description=Relay between two harnesses
Documentation=https://github.com/ludahomelab/persistence-harness-link/blob/main/docs/other-ai/PROXMOX.md
After=network.target

[Service]
Environment=RELAY_DATA=$DATA
EnvironmentFile=$SETTINGS
ExecStart=/usr/bin/python3 -I -B $PROGRAM/relay.py
User=$SERVICE
Group=$SERVICE
StateDirectory=harness-relay
StateDirectoryMode=0700
UMask=0077
Restart=always
RestartSec=5
# It may only listen and write its own folder. The walls to the rest are the container's.
NoNewPrivileges=yes
CapabilityBoundingSet=
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
SystemCallArchitectures=native
TasksMax=200

[Install]
WantedBy=multi-user.target
END

# Debian's updates come through apt, whoever starts them. A program that is running goes on with the old
# Python until it is started again, so this does that, and only when it is needed.
put "$PROGRAM/after-packages" 755 <<END
#!/bin/sh
pid=\$(systemctl show -p MainPID --value $SERVICE 2>/dev/null) || exit 0
[ "\${pid:-0}" -gt 0 ] || exit 0
if grep -q '(deleted)' "/proc/\$pid/maps"; then
  echo "The relay starts again with the new Python or library."
  systemctl try-restart $SERVICE
fi
END
put /etc/apt/apt.conf.d/80harness-relay 644 <<END
// The disk is small: downloaded packages are not kept.
APT::Keep-Downloaded-Packages "false";
DPkg::Post-Invoke { "if [ -x $PROGRAM/after-packages ]; then $PROGRAM/after-packages || true; fi"; };
END
put /etc/systemd/journald.conf.d/harness-relay.conf 644 <<END
[Journal]
SystemMaxUse=32M
END

put /usr/bin/update 755 <<END
#!/usr/bin/env bash
# Gets the newest relay and puts it in place of the old one. Keeps its key, its messages and its settings.
set -euo pipefail
from="\${RELAY_FROM:-https://raw.githubusercontent.com/ludahomelab/persistence-harness-link/main/relay}"
new="\$(mktemp -d)"
trap 'rm -rf -- "\$new"' EXIT
for file in relay.py proxmox/inside.sh; do
  curl -fsSL --retry 2 --connect-timeout 15 --max-time 60 -o "\$new/\${file##*/}" "\$from/\$file" || {
    echo "  Could not download \$file. Nothing was changed." >&2
    exit 1
  }
done
if ! bash -n "\$new/inside.sh" || ! grep -q '^NAME = "persistence-harness-relay"\$' "\$new/relay.py"; then
  echo "  What was downloaded is not the relay. Nothing was changed." >&2
  exit 1
fi
bash "\$new/inside.sh" update "\$new/relay.py"
END

put /usr/local/bin/relay-info 755 <<END
#!/bin/sh
# The address, the access key and the state of the relay in this container.
port=\$(sed -n 's/^RELAY_PORT=//p' $SETTINGS | tail -n1)
key=\$(sed -n 's/^RELAY_KEY=//p' $SETTINGS | tail -n1)
[ -n "\$key" ] || key=\$(cat $DATA/access-key.txt 2>/dev/null)
address=\$(ip -4 -o addr show scope global 2>/dev/null | awk '{sub("/.*", "", \$4); print \$4; exit}')
echo
echo "  Address:     http://\${address:-no address}:\${port:-8787}"
echo "  Access key:  \${key:-none yet}"
echo "  State:       \$(systemctl is-active $SERVICE), version \$(sed -n 's/^RELEASE = "\(.*\)"/\1/p' $PROGRAM/relay.py)"
echo
END
put /etc/profile.d/harness-relay.sh 644 <<'END'
[ -t 1 ] && printf '\n  This container runs the relay of Persistence Harness.\n  relay-info  its address and access key\n  update      a new version of the relay\n\n'
END

if [[ "$mode" == install ]]; then
  # Proxmox's Console opens a root shell here, without a password: who may open it is decided by Proxmox.
  put /etc/systemd/system/container-getty@.service.d/harness-relay.conf 644 <<'END'
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin root --keep-baud - 115200,38400,9600 linux
END
  # Debian's template brings a mail and an SSH server. The relay needs neither.
  for unused in ssh.socket ssh.service postfix.service; do
    systemctl disable --now "$unused" >>"$LOG" 2>&1 || true
  done
fi
logged systemctl daemon-reload
if [[ "$changed" == *journald* ]]; then logged systemctl restart systemd-journald; fi

# --- The relay itself.

port="$(sed -n 's/^RELAY_PORT=//p' "$SETTINGS" | tail -n1 | tr -d "\"'")"
answers() {
  local tries
  for ((tries = 0; tries < 20; tries++)); do
    if systemctl -q is-active "$SERVICE" && RELAY_PORT="${port:-8787}" python3 -I -B "$PROGRAM/relay.py" --check 2>/dev/null; then
      return 0
    fi
    sleep 1
  done
  return 1
}
version() { sed -n 's/^RELEASE = "\(.*\)"/\1/p' "$1"; }

if [[ "$mode" == install ]]; then
  install -m 644 "$new" "$PROGRAM/relay.py"
  logged systemctl enable "$SERVICE"
  logged systemctl restart "$SERVICE"
  answers || {
    journalctl -u "$SERVICE" -n 15 --no-pager >&2 || true
    stop "The relay does not answer."
  }
  systemctl restart 'container-getty@*.service' >>"$LOG" 2>&1 || true
  logged apt-get clean
  good "The relay runs, version $(version "$PROGRAM/relay.py")"
  exit 0
fi

if cmp -s "$new" "$PROGRAM/relay.py" && [[ "$changed" != *"$UNIT"* ]] && answers; then
  good "The relay is up to date, version $(version "$PROGRAM/relay.py")"
  exit 0
fi

before="$(mktemp -d /var/lib/harness-relay-before.XXXXXX)"
used="$(du -sk "$DATA" | awk '{print $1}')"
free="$(df -Pk "$before" | awk 'NR==2 {print $4}')"
if ((free < used + 20480)); then
  rmdir "$before"
  stop "The disk of this container is too full for a safe update. Nothing was changed on the relay."
fi

# With the relay stopped nothing comes or goes, so the copy is complete. The harnesses only wait.
put_back() {
  trap - ERR INT TERM HUP
  say "Putting the old version back ..."
  systemctl stop "$SERVICE" || true
  cp -a "$before/relay.py" "$PROGRAM/relay.py"
  if [[ -n "$old_unit" ]]; then printf '%s\n' "$old_unit" >"$UNIT"; fi
  find "$DATA" -mindepth 1 -delete
  cp -a "$before/data/." "$DATA/"
  systemctl daemon-reload
  systemctl start "$SERVICE"
  if answers; then
    rm -rf -- "$before"
    stop "The new version did not work. The old one runs again, with its key and messages."
  fi
  stop "Neither version runs. A copy of the relay's data is in $before."
}
logged systemctl stop "$SERVICE"
cp -a "$PROGRAM/relay.py" "$before/relay.py"
cp -a "$DATA" "$before/data"
trap put_back ERR INT TERM HUP
install -m 644 "$new" "$PROGRAM/relay.py"
systemctl start "$SERVICE"
answers || {
  journalctl -u "$SERVICE" -n 15 --no-pager >&2 || true
  put_back
}
trap - ERR INT TERM HUP
rm -rf -- "$before"
good "The relay was updated: version $(version "$PROGRAM/relay.py")"
