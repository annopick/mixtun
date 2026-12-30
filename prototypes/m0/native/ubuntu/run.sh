#!/bin/bash
# 在 Apple Silicon macOS 上运行。临时目录保留串口证据。
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d /tmp/mixtun-ubuntu.XXXXXX)
echo "临时目录 $work"
cd "$work"
bash "$here/prepare.sh"
get() {
    curl --retry 2 --max-time 300 -fsSL "$1" -o "$2"
    echo "$3  $2" | shasum -a 256 -c -
}
get https://cloud-images.ubuntu.com/minimal/releases/noble/release-20261211/ubuntu-24.04-minimal-cloudimg-amd64.img noble.img 998917f30f02a11770923b651ee0b8526b54096b375981b4b3d1fbf232e59b60
get https://github.com/SagerNet/sing-box/releases/download/v1.12.14/sing-box-1.12.14-linux-amd64.tar.gz sing.tgz da47b82d032048f313f6448843a50162e14ed28f7d0f3bd69266ec0e5a2f458b
tar -xzf sing.tgz -C payload --strip-components 1 sing-box-1.12.14-linux-amd64/sing-box
get https://github.com/XTLS/Xray-core/releases/download/v25.12.8/Xray-linux-64.zip x.zip 97f20fed49750c24fc389c2946549ba2a374907e07e9adb2ce75799dd80088d9
unzip x.zip xray -d payload
get https://archive.ubuntu.com/ubuntu/dists/noble/main/binary-amd64/Packages.xz p.xz 2a6a199e1031a5c279cb346646d594993f35b1c03dd4a82aaa0323980dd92451
xzcat p.xz | awk '/^Package: /{p=$2} p~/^(openvpn|libnl-3-200|libnl-genl-3-200|libpkcs11-helper1t64)$/ && /^Filename:/{f=$2} /^SHA256:/ && f{print f,$2;f=""}' |
while read -r f sha; do
    get "https://archive.ubuntu.com/ubuntu/$f" "payload/${f##*/}" "$sha"
done
python3 -m pip install --no-cache-dir --target zig ziglang==0.13.0
ZIG_GLOBAL_CACHE_DIR=$work/cache nice -n 15 zig/ziglang/zig c++ -target x86_64-linux-musl -static -std=c++20 -Os payload/policy.cpp -o payload/policy
mkdir seed
echo 'instance-id: m0' >seed/meta-data
cat >seed/user-data <<'CLOUD'
#cloud-config
ssh_genkeytypes: []
runcmd:
  - |
    exec >/dev/ttyS0 2>&1
    echo M0-START
    umask 022
    if mount -o ro /dev/disk/by-label/M0LAB /mnt && mkdir /lab && cp /mnt/* /lab/ && bash /lab/guest.sh; then
      echo M0-DONE
    else
      echo M0-FAIL
    fi
    poweroff
CLOUD
hdiutil makehybrid -o seed.iso seed -iso -joliet -default-volume-name cidata
hdiutil makehybrid -o lab.iso payload -iso -joliet -default-volume-name M0LAB
if pgrep -x qemu-system-x86_64 >/dev/null; then echo '另一个 x86_64 guest 正在运行'; exit 1; fi
nice -n 12 qemu-system-x86_64 -accel tcg,thread=single -cpu max -smp 1 -m 1536 \
    -nic none -display none -monitor none -serial file:console -no-reboot \
    -drive file=noble.img,format=qcow2,if=virtio,snapshot=on \
    -drive file=seed.iso,media=cdrom,readonly=on \
    -drive file=lab.iso,media=cdrom,readonly=on,if=ide,index=3 &
vm=$!
trap 'kill "$vm" 2>/dev/null || true' EXIT
for ((i=0;i<900;i++)); do
    if ! kill -0 "$vm" 2>/dev/null; then break; fi
    sleep 1
done
if kill -0 "$vm" 2>/dev/null; then echo 'guest 超时'; exit 1; fi
wait "$vm"
trap - EXIT
tr -d '\r' <console | sed -n '/^M0-START$/,/^M0-DONE$/p' >result.log
grep -Fx M0-PASS result.log
grep -Fx M0-DONE result.log
