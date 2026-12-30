#!/bin/bash
set -eu
cd "$(dirname "$0")"
mkdir -p .lab
cd .lab
get() {
    curl -fsSL --retry 2 -o "$1" "$3" "${@:4}"
    echo "$2  $1" | shasum -a 256 -c -
}
get sing.tgz 02a74a7aba4ad5f8c4e8b1a7f797b74ef6e5710d1b9b776c066e68554b1cd10c https://github.com/SagerNet/sing-box/releases/download/v1.12.14/sing-box-1.12.14-darwin-arm64.tar.gz
tar xzf sing.tgz --strip-components 1 sing-box-1.12.14-darwin-arm64/sing-box
get xray.zip cde3406670061f4b9fad672727d1e616e6c335db2fb414456991c0246a368c7c https://github.com/XTLS/Xray-core/releases/download/v25.12.8/Xray-macos-arm64-v8a.zip
unzip -oq xray.zip xray
bottle() {
    get "$1.tgz" "$2" "https://ghcr.io/v2/homebrew/core/$1/blobs/sha256:$2" -H 'Authorization: Bearer QQ=='
    tar xzf "$1.tgz"
}
bottle openvpn c7b866645e66a09d319b145b5c93f7a36c4376d8ffc98513db4188a57e442409
bottle pkcs11-helper c9f3dc59eee6baeba82754476d23350f8059e27c131f032c24351519017cf786
