#!/bin/sh
set -eu
cd "$(dirname "$0")"
stack=${STACK:-system}
ports=${PORTS:-auto}
case "$ports" in auto|fixed) ;; *) exit 2 ;; esac
case "$stack" in system|gvisor) ;; *) exit 2 ;; esac
workload=${1:-1}
echo "stack=$stack workload=$workload ports=$ports"
case "$workload" in
    control|reuse|same|same-control) ;;
    *[!0-9]*|0*|???*) exit 2 ;;
esac
prefix=mixtun-m0-net
docker build -q --build-arg SING_BOX_IMAGE -t "$prefix:lab" .
net=$(docker network create --internal --subnet 172.30.77.0/24 "$prefix-$$")
cleanup() {
    for id in ${client:-} ${edge:-} ${target:-}; do
        docker rm -f "$id" >/dev/null
    done
    docker network rm "$net" >/dev/null
}
trap cleanup EXIT
trap 'exit 1' INT TERM
start() {
    last=$1
    forward=0
    if [ "$last" = 3 ]; then forward=1; fi
    shift
    docker run -d --init --name "$prefix-$$-$last" --network "$net" --ip "172.30.77.$last" \
        --cap-add NET_ADMIN --device /dev/net/tun --tmpfs /run:mode=700 \
        --sysctl net.ipv4.ip_forward=$forward "$prefix:lab" "$@"
}
target=$(start 4 python3 -u target.py)
edge=$(start 3 sleep 600)
client=$(start 2 sleep 600)
server() { docker exec "$edge" "$@"; }
localexec() { docker exec "$client" "$@"; }
server sh -ec '
cd /run
umask 077
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 1 -subj /CN=lab -keyout ca.key -out ca.crt
for role in server client; do
    openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -subj /CN=$role -keyout $role.key -out $role.csr
    echo "extendedKeyUsage=${role}Auth" > ext
    echo keyUsage=digitalSignature >> ext
    if [ "$role" = server ]; then echo subjectAltName=DNS:edge.test >> ext; fi
    openssl x509 -req -in $role.csr -CA ca.crt -CAkey ca.key -days 1 -extfile ext -out $role.crt
done'
server python3 core.py xray server
server tar -C /run -cf - ca.crt client.crt client.key id | docker exec -i "$client" tar -C /run -xf -
localexec python3 core.py xray client
localexec sh -c 'ip rule add priority 100 uidrange 1001-1001 table 100'
activate() {
    localexec python3 core.py sing-box "$stack"
    localexec sh -ec '
        for i in $(seq 1 50); do
            if ip route add 172.30.77.64/26 dev mix0 table 100 2>/dev/null; then exit 0; fi
            sleep .1
        done
        exit 1'
}
verify() { echo "=== $1 ==="; docker exec -u 1001 "$client" python3 -u verify.py "$@"; }
observed_lines=0
functional() {
    verify "$1"
    snapshot=$(docker logs "$target" 2>/dev/null)
    printf '%s\n' "$snapshot" | tail -n "+$((observed_lines+1))" |
        docker exec -i "$target" python3 audit.py "$1"
    observed_lines=$(printf '%s\n' "$snapshot" | wc -l)
}
vpn() {
    server openvpn --dev vpn0 --dev-type tun --server 172.30.77.128 255.255.255.240 \
        --topology subnet --dh none --ca /run/ca.crt --cert /run/server.crt --key /run/server.key \
        --push "route 172.30.77.$1 255.255.255.240" --push "redirect-gateway def1" \
        --push "dhcp-option DNS 172.30.77.$(($1+2))" --log /run/vpn.log --writepid /run/vpn.pid --daemon
    localexec rm -f /lab/push /run/vpn.log
    localexec openvpn --dev vpn0 --dev-type tun --client --remote 172.30.77.3 \
        --ca /run/ca.crt --cert /run/client.crt --key /run/client.key --remote-cert-tls server \
        --verb 3 --route-noexec --pull-filter ignore redirect-gateway --script-security 2 \
        --route-up "/bin/sh /lab/push.sh" --log /run/vpn.log --writepid /run/vpn.pid --daemon
    localexec sh -ec '
        for i in $(seq 1 100); do
            if grep -q "Initialization Sequence Completed" /run/vpn.log; then
                grep PUSH_REPLY /run/vpn.log
                test "$(cat /lab/push)" = "$1"
                ip rule add priority 90 oif vpn0 table 90
                ip route replace "$(cut -d " " -f4 /lab/push)" dev vpn0 table 90
                ip route show table 90
                exit 0
            fi
            sleep .1
        done
        exit 1' sh "172.30.77.$1 255.255.255.240 172.30.77.$(($1+2)) 172.30.77.$1/28"
    test "$(main_routes)" = "$baseline"
    activate
}
stopvpn() {
    localexec sh -ec 'ip rule del priority 90; kill "$(cat /run/vpn.pid)"'
    server sh -ec 'kill "$(cat /run/vpn.pid)"'
    for node in localexec server; do
        "$node" sh -ec 'for i in $(seq 1 40); do
            if ! ip link show vpn0 2>/dev/null; then exit 0; fi
            sleep .1
        done; exit 1'
    done
}
stopmix() {
    localexec sh -ec 'kill "$(cat /run/sing-box.pid)"
        for i in $(seq 1 40); do
            if ! ip link show mix0 2>/dev/null; then exit 0; fi
            sleep .1
        done; exit 1'
}
main_routes() {
    localexec ip route show table main | grep -v "^172[.]30[.]77[.]128/28 dev vpn0 "
}
baseline=$(main_routes)
localexec ip route add unreachable default table 100
case "$workload" in
    control|reuse|same|same-control)
        vpn 80
        verify "$workload"
        exit 0 ;;
esac
vpn 64
docker exec -u 1001 "$client" ip route get 172.30.77.97 | grep 'dev mix0'
docker exec -u 1002 "$client" ip route get 172.30.77.97 | grep 'dev eth0'
functional first
stopvpn
stopmix
activate
functional vpn-down
stopmix
vpn 64
functional first
stopvpn
stopmix
vpn 80
functional second
localexec sh -c 'kill "$(cat /run/xray.pid)"'
functional proxy-down
localexec python3 core.py xray client
functional second
localexec sh -ec 'openssl s_client -brief -verify_return_error -verify_hostname edge.test -CAfile /run/ca.crt -connect 172.30.77.3:8443 -servername edge.test -alpn h2 </dev/null'
server grep 'listening TCP for XHTTP' /run/xray.log
server grep -m1 'proxy/vless/inbound: received request for tcp:172.30.77.105:8080' /run/xray.log
if server grep -q 'accepted tcp:172.30.77.97:8080' /run/xray.log; then exit 1; fi
docker exec -u 1002 "$client" python3 verify.py native
verify single
failed=0
for i in $(seq 1 "$workload"); do
    echo "batch=$i"
    if [ "$ports" = fixed ]; then
        verify parallel "$i" || failed=1
    else
        verify parallel || failed=1
    fi
done
exit "$failed"
