#!/usr/bin/env bash
# The virtual machine for the test of the relay's installer, on a Linux computer with KVM.
#   machine.sh make         Debian 13 with Proxmox VE 9 on it
#   machine.sh try <part>   runs tests/proxmox/try.py there
#   machine.sh again        starts the machine again
#   machine.sh run <...>    a command there
# The steps are those of https://pve.proxmox.com/wiki/Install_Proxmox_VE_on_Debian_13_Trixie

set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
work="${VM_WORK:-/tmp/relay-proxmox}"
images=https://cloud.debian.org/images/cloud/trixie/latest
image=debian-13-generic-amd64.qcow2
keyring=136673be77aba35dcce385b28737689ad64fd785a797e57897589aed08db6e45

there() {
  ssh -q -i "$work/key" -p 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
    -o ConnectTimeout=5 -o ServerAliveInterval=15 root@127.0.0.1 "$@"
}
up() {
  local tries
  for ((tries = 0; tries < 60; tries++)); do
    there true 2>/dev/null </dev/null && return
    sleep 3
  done
  tail -n 40 "$work/serial.log"
  echo "The machine does not come up." >&2
  return 1
}
again() {
  local before
  before="$(there cat /proc/sys/kernel/random/boot_id </dev/null)"
  there systemctl reboot </dev/null || true
  for _ in $(seq 60); do
    sleep 3
    [[ "$(there cat /proc/sys/kernel/random/boot_id 2>/dev/null </dev/null || true)" == "$before" ]] || break
  done
  up
}

make() {
  mkdir -p "$work"
  cd "$work"
  sudo chmod 666 /dev/kvm
  sudo apt-get update -q
  sudo apt-get install -yq --no-install-recommends qemu-system-x86 qemu-utils cloud-image-utils
  curl -fsSLO "$images/$image"
  curl -fsSL "$images/SHA512SUMS" | grep " $image\$" | sha512sum -c
  qemu-img resize "$image" 24G
  qemu-img create -f qcow2 second.qcow2 24G
  ssh-keygen -q -t ed25519 -N '' -f key
  cat >user-data <<END
#cloud-config
hostname: pve
manage_etc_hosts: false
disable_root: false
ssh_authorized_keys: ["$(cat key.pub)"]
users:
  - name: root
    ssh_authorized_keys: ["$(cat key.pub)"]
END
  echo "instance-id: relay" >meta-data
  cloud-localds seed.img user-data meta-data
  nohup qemu-system-x86_64 -enable-kvm -cpu host -smp 4 -m 8192 -display none \
    -drive "file=$image,if=virtio" -drive file=second.qcow2,if=virtio -drive file=seed.img,if=virtio,format=raw \
    -nic user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:2222-:22 -serial "file:serial.log" >qemu.log 2>&1 &
  up
  there bash -s -- "$keyring" <<'END'
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
cloud-init status --wait >/dev/null || true
printf '127.0.0.1 localhost\n10.0.2.15 pve.example.internal pve\n' >/etc/hosts
hostnamectl set-hostname pve
cat >/etc/apt/sources.list.d/pve-install-repo.sources <<REPO
Types: deb
URIs: http://download.proxmox.com/debian/pve
Suites: trixie
Components: pve-no-subscription
Signed-By: /usr/share/keyrings/proxmox-archive-keyring.gpg
REPO
curl -fsSL https://enterprise.proxmox.com/debian/proxmox-archive-keyring-trixie.gpg -o /usr/share/keyrings/proxmox-archive-keyring.gpg
echo "$1  /usr/share/keyrings/proxmox-archive-keyring.gpg" | sha256sum -c
apt-get update -q
apt() { apt-get -yq -o Dpkg::Options::=--force-confold "$@" >/root/apt.log 2>&1 || { tail -n 40 /root/apt.log; exit 1; }; }
echo "grub-pc grub-pc/install_devices multiselect /dev/vda" | debconf-set-selections
apt full-upgrade
apt install proxmox-default-kernel
END
  again
  there bash -s <<'END'
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
uname -r
echo "postfix postfix/main_mailer_type select Local only" | debconf-set-selections
apt() { apt-get -yq -o Dpkg::Options::=--force-confold "$@" >/root/apt.log 2>&1 || { tail -n 40 /root/apt.log; exit 1; }; }
apt install proxmox-ve postfix open-iscsi chrony dnsmasq iptables lvm2 python3
# Proxmox hands the host's name server to its containers; the one of this image answers only the host itself.
systemctl disable -q --now systemd-resolved || true
rm -f /etc/resolv.conf
echo "nameserver 10.0.2.3" >/etc/resolv.conf
rm -f /etc/apt/sources.list.d/pve-enterprise.sources /etc/apt/sources.list.d/ceph.sources
# A home network of its own: a bridge, with a router that gives out addresses.
cat >/etc/network/interfaces <<NET
auto lo
iface lo inet loopback

auto vmbr0
iface vmbr0 inet static
    address 10.10.10.1/24
    bridge-ports none
    bridge-stp off
    bridge-fd 0
    bridge-vlan-aware yes
    bridge-vids 2-4094

auto vmbr0.20
iface vmbr0.20 inet static
    address 10.10.20.1/24
NET
cat >/etc/systemd/system/home-network.service <<UNIT
[Unit]
After=networking.service
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/sysctl -w net.ipv4.ip_forward=1
ExecStart=/usr/sbin/iptables -t nat -A POSTROUTING -s 10.10.0.0/16 ! -d 10.10.0.0/16 -j MASQUERADE
[Install]
WantedBy=multi-user.target
UNIT
cat >/etc/dnsmasq.d/home.conf <<DNS
interface=vmbr0
interface=vmbr0.20
bind-dynamic
dhcp-range=10.10.10.100,10.10.10.200,1h
dhcp-range=10.10.20.100,10.10.20.200,1h
no-resolv
server=10.0.2.3
DNS
ifreload -a || systemctl restart networking
systemctl enable networking
# Proxmox's own first draft, made while it was installed. It would take the place of the file above at the next start.
rm -f /etc/network/interfaces.new
systemctl enable --now home-network dnsmasq
systemctl restart dnsmasq
# The two storages of a usual installation: one for files, one (LVM-thin) for disks.
pvcreate -q /dev/vdb
vgcreate -q pve /dev/vdb
lvcreate -q -L 20G -T pve/data
pvesm set local --content iso,vztmpl,backup
pvesm add lvmthin local-lvm --vgname pve --thinpool data --content rootdir,images
pveversion
pvesm status
END
}

try() {
  tar -C "$root" -cz relay tests/proxmox tests/made_up_peers.py | there 'rm -rf /root/source && mkdir -p /root/source && tar -C /root/source -xz'
  there "cd /root && python3 -B /root/source/tests/proxmox/try.py $1" </dev/null
}

case "${1:-}" in
make) make ;;
try) try "$2" ;;
again) again ;;
run) shift && there "$@" ;;
*) sed -n '2,7p' "$0" && exit 2 ;;
esac
