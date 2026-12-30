#!/bin/sh
set -eu
cd "$(dirname "$0")"

check() {
    if ! output=$(sh run.sh "$@"); then
        echo "$output" >&2
        exit 1
    fi
    echo "$output"
    actual=$(echo "$output" | grep -E '^(route |dns |redirect |event CONNECTED$|network )')
    if [ "$actual" != "$expected" ]; then
        echo "预期回调和网络状态为" >&2
        echo "$expected" >&2
        exit 1
    fi
}

expected='route 10.73.0.0/16
dns 10.73.0.53
event CONNECTED
network unchanged'
check udp tls-auth inline 73 cert
check udp tls-crypt external 73 password
check tcp tls-auth inline 73 password
expected="$expected
route 10.74.0.0/16
redirect ignored 1 0
dns 10.74.0.53
event CONNECTED
network unchanged"
check tcp tls-crypt external change cert

if output=$(sh run.sh tcp tls-auth inline 73 wrong); then
    echo '错误口令未被拒绝' >&2
    exit 1
fi
echo "$output"
echo "$output" | grep -Fxq 'event AUTH_FAILED'
echo "$output" | grep -Fxq 'network unchanged'
if echo "$output" | grep -Eq '^(route |dns |event CONNECTED$)'; then exit 1; fi
echo 'PASS'
