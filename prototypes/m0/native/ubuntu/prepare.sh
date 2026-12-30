#!/bin/bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
network=$here/../../network
mkdir -p payload
for f in common.py core.py push.sh verify.py audit.py target.py policy.cpp; do
    sed 's/172\.30\.77/10.231.149/g' "$network/$f" >"payload/$f"
done
sed -n '/^server sh -ec /,$p' "$network/lab.sh" | sed '
/^docker exec -u 1002 .* python3 verify.py native/,$d
s/172\.30\.77/10.231.149/g
s/172\[\.\]30\[\.\]77/10[.]231[.]149/g
s/docker exec -i "$client"/localexec/g
s/docker exec -u 1001 "$client"/probe 1001/g
s/docker exec -u 1002 "$client"/probe 1002/g
s/^observed_lines=0$/observed_lines=$observed/
s|</dev/null|</dev/null >/dev/null|
s/docker logs "$target"/cat target.out/g
s/docker exec -i "$target"/node target/g
' >payload/phases.sh
grep -q '^functional proxy-down' payload/phases.sh
if grep -Eq 'docker|172.30.77' payload/phases.sh; then exit 1; fi
cp "$here/guest.sh" "$here/native.py" payload/
