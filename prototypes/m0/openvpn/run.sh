#!/bin/sh
set -eu
cd "$(dirname "$0")"
docker build -q -t mixtun-m0-ovpn3:lab . >&2
docker run --rm --name "mixtun-m0-ovpn3-$$" --network none --cap-drop ALL --cap-add NET_ADMIN --device /dev/net/tun \
    --read-only --tmpfs /lab:mode=0700 --tmpfs /tmp mixtun-m0-ovpn3:lab "$@"
