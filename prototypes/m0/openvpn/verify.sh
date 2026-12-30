#!/bin/sh
# 仅供合成服务端的 via-file 验证。
set -eu
{
    read -r user
    read -r password
} < "$1"
[ "$user" = lab ] && [ "$password" = "$(cat /lab/expected)" ]
