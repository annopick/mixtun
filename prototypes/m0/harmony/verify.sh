#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d "${TMPDIR:-/tmp}/mixtun-m0.XXXXXXXX")
trap 'rm -rf "$work"' EXIT

/usr/bin/clang --version | grep -F 'Apple clang version 21.0.0 (clang-2100.1.1.101)'
/usr/bin/clang -std=c11 -Wall -Werror -c check.c -o "$work/check.o"
/usr/bin/clang++ -std=c++20 -Wall -Werror probe.cpp "$work/check.o" -o "$work/check"
"$work/check"

sdk=${HARMONY_SDK:-/Applications/DevEco-Studio.app/Contents/sdk/default}
ndk="$sdk/openharmony/native"
bin="$ndk/build-tools/cmake/bin"
llvm="$ndk/llvm/bin"
for metadata in "$sdk/sdk-pkg.json" "$ndk/oh-uni-package.json"; do
    grep -E '"version" *: *"26\.0\.0\.105"' "$metadata" || {
        echo "需要 HarmonyOS SDK 和 Native 26.0.0.105 ($metadata)" >&2
        exit 1
    }
done
"$llvm/clang++" --version | grep 'clang version 15\.0\.4 '
"$bin/cmake" --version | grep '^cmake version 3\.28\.2$'
"$bin/ninja" --version | grep -Fx '1.13.2'
"$bin/cmake" -S . -B "$work/target" -G Ninja \
    -DCMAKE_MAKE_PROGRAM="$bin/ninja" -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/ohos.toolchain.cmake" \
    -DOHOS_ARCH=arm64-v8a -DOHOS_COMPATIBLE_SDK_VERSION=26.0.0
"$bin/cmake" --build "$work/target"
so="$work/target/libmixtun_probe.so"
"$llvm/llvm-readelf" -h -d "$so" > "$work/elf"
grep -E 'Class: +ELF64' "$work/elf"
grep -E 'Type: +DYN' "$work/elf"
grep -E 'Machine: +AArch64' "$work/elf"
grep -F 'Shared library: [libace_napi.z.so]' "$work/elf"
"$llvm/llvm-nm" -D --defined-only "$so" | grep ' T mixtun_m0_abi_version$'
"$llvm/llvm-nm" -D --undefined-only "$so" | grep ' U napi_module_register$'
"$llvm/llvm-nm" -D --undefined-only "$work/target/check_abi" | grep ' U mixtun_m0_abi_version$'
