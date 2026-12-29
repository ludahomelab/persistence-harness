#!/usr/bin/env bash
# Makes a small container (LXC) on Proxmox VE 9 with the relay in it, or updates one that is there.
# Paste this one line into the Shell of the Proxmox host:
#
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/ludahomelab/persistence-harness/main/relay/proxmox/create.sh)"
#
# It uses Proxmox's own commands (pveam, pct) and leaves nothing on the host but the container: no
# scheduled job, no service, no file. It sends no statistics. Guide: docs/other-ai/PROXMOX.md
#
# Every answer can also be given beforehand, with the names that community-scripts.org uses:
#   var_ctid var_hostname var_cpu var_ram var_disk var_brg var_net (dhcp or 192.168.1.20/24) var_gateway
#   var_ns var_vlan var_container_storage var_template_storage
# and two of its own: relay_port, and relay_yes=1 to be asked nothing.

set -Eeuo pipefail

FROM="${RELAY_FROM:-https://raw.githubusercontent.com/ludahomelab/persistence-harness/main/relay}"
GUIDE="https://github.com/ludahomelab/persistence-harness/blob/main/docs/other-ai/PROXMOX.md"
EARLIER_GUIDE="https://github.com/ludahomelab/persistence-harness-link/blob/main/docs/other-ai/PROXMOX.md"
TITLE="Relay for Persistence Harness"
TAG="harness-relay"
FAMILY="debian-13-standard"
DOWNLOAD_MB=400

made="" work="" fetched=""

say() { printf '  %s\n' "$*"; }
good() { printf '  \033[32m✓\033[0m %s\n' "$*"; }
stop() {
  printf '\n  \033[31m✗\033[0m %s\n' "$1" >&2
  shift
  for line in "$@"; do printf '    %s\n' "$line" >&2; done
  exit 1
}
quiet() { [[ "${relay_yes:-}" == 1 ]]; }
nothing() {
  printf '\n  Stopped. Nothing was changed.\n'
  exit 0
}

# whiptail draws on the terminal and gives its answer on another channel.
box() { whiptail --backtitle "$TITLE" --title "$@" 3>&1 1>&2 2>&3; }
yes_no() { whiptail --backtitle "$TITLE" --title "$@"; }

# Called however the script ends. A container that did not get finished is only removed when it was
# made by this very run, and only after a yes.
finish() {
  local code=$?
  trap - EXIT
  [[ -z "$work" ]] || rm -rf -- "$work"
  [[ -z "$fetched" ]] || pveam remove "$fetched" >/dev/null 2>&1 || say "The template $fetched is still there."
  if [[ $code -ne 0 && -n "$made" ]]; then
    echo
    if ! quiet && yes_no "It did not work" --yesno \
      "Container $made is not finished. The reason stands in the shell behind this box.\n\nRemove container $made again?" 11 68; then
      pct stop "$made" >/dev/null 2>&1 || true
      pct destroy "$made" --purge 1 >/dev/null && say "Container $made was removed." || true
    else
      say "Container $made is still there, unfinished. To remove it: stop it, then More > Remove."
    fi
  fi
  exit "$code"
}

check_host() {
  [[ "$(id -u)" == 0 ]] || stop "This needs the root user." "Open the Shell of the Proxmox host as root."
  { command -v pveversion && command -v pct; } >/dev/null ||
    stop "This is not the Shell of a Proxmox host." \
      "On Proxmox's page, click the name of the server (not a VM or a container), then Shell."
  local version
  version="$(pveversion | sed -n 's|^pve-manager/\([0-9]*\).*|\1|p')"
  [[ "$version" == 9 ]] || stop "This was made for Proxmox VE 9. This host says: $(pveversion)."
  [[ "$(dpkg --print-architecture)" == amd64 ]] || stop "This needs a PC with an Intel or AMD processor."
  quiet || [[ -t 0 && -t 1 ]] || stop "This asks questions, so it needs a real shell." "Or set relay_yes=1."
}

fetch() {
  work="$(mktemp -d)"
  local file
  for file in relay.py proxmox/inside.sh; do
    curl -fsSL --retry 2 --connect-timeout 15 --max-time 60 -o "$work/${file##*/}" "$FROM/$file" ||
      stop "Could not download $file." "From: $FROM" "Nothing was changed."
  done
  if ! bash -n "$work/inside.sh" || ! grep -q '^NAME = "persistence-harness-relay"$' "$work/relay.py"; then
    stop "What was downloaded is not the relay." "Nothing was changed."
  fi
}

number() { [[ "$1" =~ ^[0-9]{1,9}$ ]] && ((10#$1 >= $2 && 10#$1 <= $3)); }
is_ip() {
  local part parts
  [[ "$1" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || return 1
  IFS=. read -ra parts <<<"$1"
  for part in "${parts[@]}"; do ((10#$part <= 255)) || return 1; done
}
is_net() { [[ "$1" == dhcp ]] || { is_ip "${1%/*}" && [[ "$1" == */* ]] && number "${1#*/}" 1 32; }; }
is_name() { [[ "$1" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$ ]]; }
is_free_id() {
  number "$1" 100 999999999 && pvesh get /cluster/nextid --vmid "$1" >/dev/null 2>&1
}
is_bridge() { [[ "$1" =~ ^[A-Za-z0-9_.-]{1,15}$ && -e "/sys/class/net/$1" ]]; }

# The storages of this host that take <content>: "name type free-in-KiB", most room first.
storages() { pvesm status --enabled 1 --content "$1" 2>/dev/null | awk 'NR>1 && $3=="active" {print $1, $2, $6}' | sort -k3,3nr; }

# storage <content> <what for> <given>: the given one, the only one, or a question. It lands in $picked.
storage() {
  local content="$1" what="$2" given="$3" name type free all
  local -a rows=()
  all="$(storages "$content")"
  [[ -n "$all" ]] || stop "No storage of this host takes $what." "On Proxmox's page: Datacenter > Storage > Edit > Content."
  while read -r name type free; do
    rows+=("$name" "$type, $((free / 1048576)) GB free")
    [[ -z "$given" || "$given" != "$name" ]] || { picked="$name" && return; }
  done <<<"$all"
  [[ -z "$given" ]] || stop "The storage '$given' does not take $what, or is not active."
  if ((${#rows[@]} == 2)) || quiet; then
    picked="${rows[0]}"
  else
    picked="$(box "Storage" --menu "Where should $what go?" 18 68 8 "${rows[@]}")" || nothing
  fi
}

# ask <variable> <title> <question> <check> <what is wrong>
ask() {
  local -n answer="$1"
  local given="$answer"
  while true; do
    given="$(box "$2" --inputbox "$3" 12 68 "$given")" || nothing
    given="${given//[[:space:]]/}"
    if $4 "$given"; then
      answer="$given"
      return
    fi
    yes_no "$2" --msgbox "$5" 9 68
  done
}
in_cores() { number "$1" 1 "$(nproc)"; }
in_ram() { number "$1" 256 65536; }
in_disk() { number "$1" 2 1024; }
in_port() { number "$1" 1024 65535; }
in_vlan() { [[ -z "$1" ]] || number "$1" 1 4094; }
in_address() { [[ -z "$1" ]] || is_ip "$1"; }

choose_bridge() {
  local net name
  local -a rows=()
  for net in /sys/class/net/*/bridge; do
    [[ -e "$net" ]] || continue
    name="$(basename "$(dirname "$net")")"
    [[ "$name" =~ ^(fwbr|docker|br-|lxcbr|virbr) ]] || rows+=("$name" "")
  done
  if ((${#rows[@]} > 2)); then
    var_brg="$(box "Network" --menu "Which bridge (network) should it use?" 16 68 7 --default-item "$var_brg" "${rows[@]}")" || nothing
  else
    ask var_brg "Network" "The bridge (network) it uses." is_bridge "This host has no bridge with that name."
  fi
}

advanced() {
  ask var_ctid "Container ID" "The ID number of the container in Proxmox." is_free_id "That ID is taken, or not a number from 100 up."
  ask var_hostname "Hostname" "The hostname of the container." is_name "Letters, digits and hyphens only."
  choose_bridge
  ask var_vlan "VLAN" "VLAN tag. Leave it empty if you do not use any." in_vlan "Empty, or a number from 1 to 4094."
  ask var_net "Address" "Its address: dhcp, or a fixed one such as 192.168.1.20/24." is_net "Write dhcp, or an address with / and the size of the network, such as 192.168.1.20/24."
  if [[ "$var_net" != dhcp ]]; then
    ask var_gateway "Router" "The address of the router on that network." is_ip "An address such as 192.168.1.1."
    ask var_ns "DNS" "The DNS server it uses. Leave it empty to use the one of this Proxmox host." in_address "Empty, or an address such as 192.168.1.1."
  fi
  ask relay_port "Port" "The port the relay listens on." in_port "A number from 1024 to 65535."
  ask var_disk "Disk" "Size of its disk in GB. Debian and the relay use about 1 GB; waiting messages use at most 0.2 GB." in_disk "A whole number from 2 up."
  ask var_ram "Memory" "Memory in MB, as an upper limit. It uses far less." in_ram "A whole number from 256 up."
  ask var_cpu "Processor" "Processor cores it may use." in_cores "A whole number from 1 to $(nproc)."
}

settings() {
  local how
  var_ctid="${var_ctid:-$(pvesh get /cluster/nextid)}"
  var_hostname="${var_hostname:-harness-relay}"
  var_cpu="${var_cpu:-1}" var_ram="${var_ram:-512}" var_disk="${var_disk:-2}"
  var_net="${var_net:-dhcp}" var_gateway="${var_gateway:-}" var_vlan="${var_vlan:-}" var_ns="${var_ns:-}"
  relay_port="${relay_port:-8787}"
  if [[ -z "${var_brg:-}" ]]; then
    var_brg=vmbr0
    is_bridge vmbr0 || var_brg="$(find /sys/class/net/ -maxdepth 1 -name 'vmbr*' -printf '%f\n' | sort -V | head -n1)"
  fi
  if ! quiet; then
    how="$(box "$TITLE" --menu "\nThis makes a small container that passes sealed messages between two harnesses in your home.\n" 15 68 3 \
      "Default" "Usual settings, address from your router" \
      "Advanced" "Pick ID, hostname, VLAN, address, size" \
      "Exit" "Change nothing")" || nothing
    case "$how" in
    Advanced) advanced ;;
    Exit) nothing ;;
    esac
  fi
  is_free_id "$var_ctid" || stop "The number $var_ctid is taken, or not a number from 100 up."
  is_name "$var_hostname" || stop "'$var_hostname' cannot be the name of a container."
  in_cores "$var_cpu" || stop "'$var_cpu' cores are not possible here."
  in_ram "$var_ram" || stop "'$var_ram' MB of memory are not possible. The least is 256."
  in_disk "$var_disk" || stop "A disk of '$var_disk' GB is not possible. The least is 2."
  in_port "$relay_port" || stop "The port '$relay_port' is not possible. It goes from 1024 to 65535."
  in_vlan "$var_vlan" || stop "'$var_vlan' is not the number of a VLAN."
  is_bridge "$var_brg" || stop "This host has no bridge '$var_brg'."
  is_net "$var_net" || stop "'$var_net' is not an address. Write dhcp, or one such as 192.168.1.20/24."
  in_address "$var_gateway" || stop "'$var_gateway' is not the address of a router."
  in_address "$var_ns" || stop "'$var_ns' is not the address of a DNS server."
  [[ "$var_net" == dhcp || -n "$var_gateway" ]] || stop "A fixed address also needs var_gateway, the address of your router."

  storage rootdir "the container" "${var_container_storage:-}"
  var_container_storage="$picked"
  local free
  free="$(storages rootdir | awk -v s="$var_container_storage" '$1==s {print $3}')"
  ((free > var_disk * 1048576)) || stop "The storage '$var_container_storage' has no $var_disk GB free."
}

confirm() {
  quiet && return
  local address="$var_net"
  [[ "$var_net" == dhcp ]] && address="from your router (DHCP)"
  yes_no "Make this container?" --yesno "\
ID:        $var_ctid
Hostname:  $var_hostname
System:    Debian 13, unprivileged
Disk:      $var_disk GB on $var_container_storage
Memory:    up to $var_ram MB
Cores:     $var_cpu
Network:   $var_brg${var_vlan:+, VLAN $var_vlan}
Address:   $address${var_ns:+, DNS $var_ns}
Port:      $relay_port

It starts by itself when Proxmox starts." 19 68 || nothing
}

# The newest Debian 13 template that is already on a storage of this host, else a download. One that was
# downloaded only for this is removed again at the end: it takes room and Proxmox can always get it back.
template() {
  local name store free
  volume="$(while read -r store _; do pveam list "$store" 2>/dev/null; done < <(storages vztmpl) |
    awk '{print $1}' | grep -E "vztmpl/${FAMILY}_[^/]*_amd64\.tar\." | sort -t/ -k2V | tail -n1)" || volume=""
  if [[ -n "$volume" ]]; then
    good "Debian 13 is here already ($volume)"
    return
  fi
  storage vztmpl "the downloaded Debian template" "${var_template_storage:-}"
  store="$picked"
  free="$(storages vztmpl | awk -v s="$store" '$1==s {print $3}')"
  ((free > DOWNLOAD_MB * 1024)) || stop "The storage '$store' has no $DOWNLOAD_MB MB free for the Debian template."
  say "Downloading Debian 13 from Proxmox (about 130 MB) ..."
  pveam update >/dev/null || say "The list of templates could not be refreshed. Going on with the one that is there."
  name="$(pveam available --section system | awk '{print $2}' | grep -E "^${FAMILY}_.*_amd64\.tar\." | sort -V | tail -n1)" ||
    stop "Proxmox's list has no Debian 13 template."
  pveam download "$store" "$name" >"$work/download.log" 2>&1 || {
    tail -n 5 "$work/download.log" >&2
    stop "The Debian template could not be downloaded."
  }
  volume="$store:vztmpl/$name"
  fetched="$volume"
  good "Debian 13 downloaded"
}

create() {
  local net="name=eth0,bridge=$var_brg,ip=$var_net" notes
  [[ "$var_net" == dhcp || -z "$var_gateway" ]] || net+=",gw=$var_gateway"
  [[ -z "$var_vlan" ]] || net+=",tag=$var_vlan"
  notes="**$TITLE**

Passes sealed messages between two harnesses. In the **Console** of this container, type

- \`relay-info\` for its address and access key
- \`update\` for a new version of the relay

[Guide]($GUIDE)"
  local -a dns=()
  [[ -z "$var_ns" ]] || dns=(--nameserver "$var_ns")
  # Proxmox unpacks the template under the umask of this shell; with a strict one Debian's own programs
  # could not read their files. Nesting: systemd of Debian 13 isolates its services with it.
  (
    umask 022
    pct create "$var_ctid" "$volume" --hostname "$var_hostname" --ostype debian \
      --cores "$var_cpu" --memory "$var_ram" --swap 256 --rootfs "$var_container_storage:$var_disk" \
      --net0 "$net" "${dns[@]}" --unprivileged 1 --features nesting=1 --onboot 1 --timezone host \
      --tags "$TAG" --description "$notes"
  ) >"$work/create.log" 2>&1 || {
    tail -n 15 "$work/create.log" >&2
    stop "Proxmox could not make the container."
  }
  made="$var_ctid"
  good "Container $made made"
  pct start "$made" || stop "The container does not start."
}

address_of() {
  pct exec "$1" -- ip -4 -o addr show dev eth0 scope global 2>/dev/null </dev/null |
    awk '{sub("/.*", "", $4); print $4; exit}' || true
}

network() {
  local tries until
  address=""
  for ((tries = 0; tries < 45; tries++)); do
    address="$(address_of "$made")"
    [[ -z "$address" ]] || break
    sleep 1
  done
  [[ -n "$address" ]] || stop "The container got no address on $var_brg." \
    "Is there a DHCP server on that network? Try again with Advanced and a fixed address."
  until=$((SECONDS + 60))
  while ! pct exec "$made" -- getent hosts deb.debian.org >/dev/null 2>&1 </dev/null; do
    ((SECONDS < until)) || stop "The container has the address $address but does not reach the internet." \
      "Names are not found. The name server it was given: $(pct exec "$made" -- sed -n 's/^nameserver *//p' /etc/resolv.conf </dev/null | xargs || true)"
    sleep 1
  done
  good "It has the address $address"
}

inside() {
  pct push "$made" "$work/relay.py" /root/relay.py
  pct push "$made" "$work/inside.sh" /root/inside.sh
  pct exec "$made" -- env "RELAY_PORT=$relay_port" bash /root/inside.sh install /root/relay.py </dev/null ||
    stop "The relay could not be set up in the container."
  pct exec "$made" -- rm -f /root/relay.py /root/inside.sh </dev/null
}

result() {
  local id="$made" key mac at
  # From here on the container is finished, and nothing may offer to remove it.
  made=""
  key="$(pct exec "$id" -- cat /var/lib/harness-relay/access-key.txt </dev/null)"
  mac="$(pct config "$id" | sed -n 's/^net0:.*hwaddr=\([0-9A-Fa-f:]*\).*/\1/p')"
  at="http://$address:$relay_port"
  if [[ "$(curl -fsS --max-time 5 "$at/health" 2>/dev/null)" == *persistence-harness-relay* ]]; then
    good "The relay answers at $at"
  else
    say "The relay runs. This host itself does not reach $at, which can be"
    say "right if the container is on another network. Open the address in a browser on your PC."
  fi
  cat <<END

  The relay is ready, in container $id.

    Address:     $at
    Access key:  $key

  Type both on the page of the harness that sends the invitation.
END
  if [[ "$var_net" == dhcp ]]; then
    cat <<END
  The address must stay the same. In your router, give this container a fixed
  address (its network card is $mac).
END
  fi
  cat <<END

  To see them again: open the container's Console and type  relay-info
  A new version of the relay: type  update  there

END
}

# This script was in another repository before. A container made there names the earlier guide in its notes on
# Proxmox's page; that address is replaced, and everything else in the notes stays.
guide_in_notes() {
  local notes next
  notes="$(pvesh get "/nodes/localhost/lxc/$1/config" --output-format json |
    perl -CO -MJSON -0777 -ne 'print decode_json($_)->{description} // ""')" || return 0
  next="${notes//"$EARLIER_GUIDE"/"$GUIDE"}"
  [[ "$next" == "$notes" ]] || pct set "$1" --description "$next" >/dev/null ||
    say "The notes of container $1 still name the earlier guide. The new one: $GUIDE"
}

# One or more relays are there already: update one, or go on and make another.
known() {
  local file how
  local -a rows=()
  quiet && return
  # Read from the files: asking pct for each container takes seconds on a host with many. What stands
  # below the first [ belongs to snapshots.
  for file in /etc/pve/lxc/*.conf; do
    [[ -f "$file" ]] || continue
    if grep -qE "^tags: *(.*;)?$TAG(;|\$)" <<<"$(sed '/^\[/,$d' "$file")"; then
      rows+=("$(basename "$file" .conf)" "Update the relay in $(sed -n '/^\[/q; s/^hostname: *//p' "$file")")
    fi
  done
  ((${#rows[@]})) || return 0
  how="$(box "There is a relay already" --menu "\nWhat do you want to do?\n" 16 68 6 "${rows[@]}" \
    "New" "Make another container with a relay" "Exit" "Change nothing")" || nothing
  case "$how" in
  New) return ;;
  Exit) nothing ;;
  esac
  [[ "$(pct status "$how")" == "status: running" ]] || stop "Container $how is not running. Start it first."
  pct push "$how" "$work/relay.py" /root/relay.py
  pct push "$how" "$work/inside.sh" /root/inside.sh
  local code=0
  pct exec "$how" -- bash /root/inside.sh update /root/relay.py </dev/null || code=$?
  pct exec "$how" -- rm -f /root/relay.py /root/inside.sh </dev/null
  ((code)) || guide_in_notes "$how"
  exit "$code"
}

main() {
  local volume="" address="" picked=""
  trap finish EXIT
  check_host
  fetch
  known
  settings
  confirm
  printf '\n  %s\n\n' "$TITLE"
  template
  create
  network
  inside
  result
}

main
