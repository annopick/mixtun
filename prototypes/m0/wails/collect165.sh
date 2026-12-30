#!/bin/sh
# 仅在已授权的 macOS 测试桌面上手动启动，不切换显示模式。
set -eu
check_display() {
  session=$(ioreg -n Root -d1)
  case "$session" in *'"CGSSessionScreenIsLocked"=Yes'*) return 1;; esac
  echo "$session" | grep -q '"kCGSSessionOnConsoleKey"=Yes'
  uid=$(echo 'show State:/Users/ConsoleUser' | scutil | awk '$1=="UID" {print $3}')
  test "$uid" = "$(id -u)"
  mode=$(system_profiler SPDisplaysDataType)
  case "$mode" in *'Display Asleep: Yes'*) return 1;; esac
  echo "$mode" | grep -E 'Resolution|Hz|Online|Asleep'
  echo "$mode" | grep -q '@ 165.00Hz'
}
out=$(mktemp -d bin/run165.XXXXXX)
echo "$out"
for run in 1 2 3; do
  check_display > "$out/$run.before"
  ./bin/probe --run165 > "$out/$run.ndjson" &
  pid=$!
  for i in 1 2 3 4 5 6; do
    sleep 10
    ps -p "$pid" -o etime=,time=,%cpu=,rss= >> "$out/$run.cpu"
  done
  wait "$pid"
  check_display > "$out/$run.after"
  node verify.mjs --raf "$out/$run.ndjson"
done
