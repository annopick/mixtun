#!/bin/sh
set -eu
umask 077
case ${1:-udp} in
    udp) server=udp; client=udp ;;
    tcp) server=tcp-server; client=tcp-client ;;
    *) exit 2 ;;
esac
control=${2:-tls-auth}
case $control in
    tls-auth) direction=0 ;;
    tls-crypt) direction="" ;;
    *) exit 2 ;;
esac
material=${3:-inline}
net=${4:-73}
case $net in 73|74) ;; change) net="73 74" ;; *) exit 2 ;; esac
echo "profile $client $control $material"
openssl req -new -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
    -keyout ca.key -out ca.crt -days 1 -subj /CN=lab-ca
for role in server client; do
    openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
        -keyout "$role.key" -out "$role.csr" -subj "/CN=$role"
    printf 'keyUsage=digitalSignature\nextendedKeyUsage=%sAuth\n' "$role" > ext
    openssl x509 -req -in "$role.csr" -CA ca.crt -CAkey ca.key -days 1 \
        -extfile ext -out "$role.crt"
done
openvpn --genkey secret control.key
cat > server.conf <<CONF
local 127.0.0.1
proto $server
dev tun
disable-dco
ifconfig-noexec
route-noexec
topology subnet
server 10.8.0.0 255.255.255.0
ca ca.crt
cert server.crt
key server.key
dh none
$control control.key $direction
config push.conf
CONF
cat > client.ovpn <<CONF
client
dev tun
proto $client
remote 127.0.0.1 1194
remote-cert-tls server
CONF
if [ "$control" = tls-auth ]; then echo 'key-direction 1' >> client.ovpn; fi
inline() {
    echo "<$1>"
    cat "$2"
    echo "</$1>"
}
case $material in
    inline)
        inline ca ca.crt
        inline cert client.crt
        inline key client.key
        inline "$control" control.key ;;
    external)
        printf 'ca ca.crt\ncert client.crt\nkey client.key\n%s control.key\n' "$control" ;;
    *) exit 2 ;;
esac >> client.ovpn
case ${5:-cert} in
    cert) ;;
    password|wrong)
        openssl rand -hex 24 > expected
        if [ "$5" = password ]; then
            cp expected supplied
        else
            openssl rand -hex 24 > supplied
        fi
        echo auth-user-pass >> client.ovpn
        cat >> server.conf <<'CONF'
script-security 2
auth-user-pass-verify "/bin/sh /verify.sh" via-file
tmp-dir /lab
CONF
        ;;
    *) exit 2 ;;
esac
snapshot() {
    cat /proc/net/route /proc/net/ipv6_route /etc/resolv.conf
}

for subnet in $net; do
    cat > push.conf <<CONF
push "route 10.$subnet.0.0 255.255.0.0"
push "dhcp-option DNS 10.$subnet.0.53"
CONF
    if [ "$subnet" = 74 ]; then echo 'push "redirect-gateway def1"' >> push.conf; fi
    openvpn --config server.conf > server.log 2>&1 &
    pid=$!
    trap 'kill "$pid" 2>/dev/null || true' EXIT
    for i in $(seq 1 50); do
        grep -q 'Initialization Sequence Completed' server.log && break
        kill -0 "$pid" 2>/dev/null || break
        sleep 0.1
    done
    grep -q 'Initialization Sequence Completed' server.log || { tail server.log >&2; exit 1; }
    snapshot > before
    status=0
    timeout 15 /probe || status=$?
    snapshot > after
    cmp before after
    echo 'network unchanged'
    kill "$pid"
    wait "$pid" || true
    trap - EXIT
    if [ "$status" != 0 ]; then exit "$status"; fi
done
