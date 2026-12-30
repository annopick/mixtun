set -eu
cd /lab
case "$foreign_option_1" in
    'dhcp-option DNS 172.30.77.66'|'dhcp-option DNS 172.30.77.82') ;;
    *) exit 2 ;;
esac
rules=$(./policy "$route_network_1" "$route_netmask_1" up)
prefix=$(printf '%s\n' "$rules" | head -n 1 | cut -d' ' -f1)
pending=$(mktemp /lab/.push.XXXXXX)
trap 'rm -f "$pending"' EXIT
printf '%s %s %s %s\n' "$route_network_1" "$route_netmask_1" "${foreign_option_1##* }" "$prefix" > "$pending"
chmod 0644 "$pending"
mv -f "$pending" /lab/push
