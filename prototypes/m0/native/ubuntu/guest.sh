#!/bin/bash
set -euo pipefail
source /etc/os-release
echo "$PRETTY_NAME $(uname -rm) $(systemd-detect-virt)"
[[ $ID == ubuntu && $VERSION_ID == 24.04 && $(uname -m) == x86_64 ]]
[[ $(systemd-detect-virt) == qemu && $(ls /sys/class/net) == lo && -z $(ip netns list) ]]
cd /lab
for f in *.deb; do dpkg-deb -x "$f" /lab; done
export PATH=/lab:/lab/usr/sbin:$PATH LD_LIBRARY_PATH=/lab/usr/lib/x86_64-linux-gnu
chmod +x policy xray sing-box
openvpn --version | sed -n 1p
sing-box version | sed -n 1p
xray version | sed -n 1p
openssl version
ip -V
modprobe tun
state() { ip -br link; ip -4 route; ip rule; sha256sum /etc/resolv.conf; }
before=$(state)
echo "$before"
ip link add brlab type bridge
ip link set brlab up
cleanup() (
    set +e
    for ns in client edge target; do
        ip netns pids "$ns" | xargs -r kill
        ip netns del "$ns"
    done
    for ns in client edge target; do
        if ip link show "v$ns" >/dev/null 2>&1; then ip link del "v$ns"; fi
    done
    ip link del brlab
)
trap cleanup EXIT
for pair in client:2 edge:3 target:4; do
    ns=${pair%:*}
    mkdir -m700 "/lab/$ns"
    ip netns add "$ns"
    ip link add "v$ns" type veth peer name eth0 netns "$ns"
    ip link set "v$ns" master brlab up
    ip -n "$ns" link set lo up
    ip -n "$ns" link set eth0 up
    ip -n "$ns" addr add "10.231.149.${pair#*:}/24" dev eth0
    ip netns exec "$ns" sysctl -w net.ipv4.ip_forward=$(( ${pair#*:} == 3 ))
done
node() {
    ip netns exec "$1" sh -ec 'mount --bind "/lab/$1" /run; shift; exec "$@"' sh "$@"
}
server() { node edge "$@"; }
localexec() { node client "$@"; }
probe() { localexec setpriv --reuid="$1" --regid="$1" --clear-groups "${@:2}"; }
node target python3 -u target.py >target.out 2>target.err &
client_state() { ip netns exec client bash -c 'ip -br link; ip -4 route show table all; ip rule; sha256sum /etc/resolv.conf'; }
client_before=$(client_state)
echo "$client_before"
echo 'nameserver 10.231.149.98' >resolver
native() {
    ip netns exec client sh -ec '
        mount --bind /lab/resolver /etc/resolv.conf
        exec setpriv --reuid=1001 --regid=1001 --clear-groups python3 native.py'
}
sleep 1
native
observed=$(wc -l <target.out)

workload=1
stack=system
ports=auto
source phases.sh
stopvpn
stopmix
localexec sh -ec 'kill "$(cat /run/xray.pid)"; ip rule del priority 100; ip route del unreachable default table 100'
client_after=$(client_state)
echo "$client_after"
[[ $client_before == "$client_after" ]]
native
cleanup
trap - EXIT
sleep 1
after=$(state)
echo "$after"
[[ $after == "$before" && -z $(ip netns list) ]]
echo M0-PASS
