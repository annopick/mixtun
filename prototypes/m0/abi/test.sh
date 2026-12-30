#!/bin/sh
set -eu
cd "$(dirname "$0")"
. ./env.sh
tmp=$(mktemp -d)
trap 'rm -f "$tmp/contract.o" "$tmp/contract"; rmdir "$tmp"' EXIT
clang -std=c11 -Wall -Wextra -Werror -c tests/contract.c -o "$tmp/contract.o"
clang++ -std=c++20 -O3 -Wall -Wextra -Werror lookup.cc "$tmp/contract.o" -o "$tmp/contract"
"$tmp/contract"
go test -count=1 ./...
