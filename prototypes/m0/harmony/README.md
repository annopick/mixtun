# M0 · HarmonyOS 7 arm64 系统 VPN 与 NDK

对应 [#2](https://github.com/annopick/mixtun/issues/2)、[#1](https://github.com/annopick/mixtun/issues/1) 和 ADR-0001、0006、0010。二期目标为手机和平板。**建议保留 ArkTS 管理系统 VPN、C++20 核心通过 C ABI 接入的方案，进入真机验证。** 本次通过了原生代码交叉编译和链接。扩展内能否加载模块、持续转发及恢复网络仍待实测。首期不交付鸿蒙客户端。

## 复现与实测

在仓库根目录执行，使用安装包自带的 SDK。也可以将 HARMONY_SDK 设为包含 sdk-pkg.json 和 openharmony 的绝对目录。无需下载依赖、签名或连接设备。

```sh
sw_vers
uname -m
sdk="${HARMONY_SDK:-/Applications/DevEco-Studio.app/Contents/sdk/default}"
cat "$sdk/sdk-pkg.json" "$sdk/openharmony/native/oh-uni-package.json"
grep -i vpn "$sdk/openharmony/ets/kits/@kit.NetworkKit.d.ts"
grep -E 'function |Promise<|AuthorizationResult|onCreate\(|onDestroy\(' \
  "$sdk/openharmony/ets/api/@ohos.net.vpnExtension.d.ts" \
  "$sdk/openharmony/ets/api/@ohos.app.ability.VpnExtensionAbility.d.ts"
HARMONY_SDK="$sdk" bash prototypes/m0/harmony/verify.sh
```

实测环境为 macOS 26.6.2 (25G83) arm64、DevEco Studio 26.0.0。脚本校验 Apple Clang 21.0.0 (clang-2100.1.1.101)、HarmonyOS SDK 与 Native 26.0.0.105 Release (API 26)、OHOS Clang 15.0.4、CMake 3.28.2 和 Ninja 1.13.2。无第三方库。只用固定版本号作合成输入，不创建套接字、VPN 或修改网络。构建目录随脚本退出清理。

[华为升级指南](https://developer.huawei.com/consumer/en/doc/harmonyos-releases/upgrade-adaptation/)将 26.0.0 开发套件对应到 HarmonyOS 7.0。本机顶层包标识为 HarmonyOS 26.0.0。其 openharmony 子目录提供公共 API 声明和原生工具链。这里使用华为随附的 [NDK CMake 工具链](https://developer.huawei.com/consumer/en/doc/harmonyOS-Guides/build-with-ndk-cmake/)，设置 OHOS_ARCH=arm64-v8a、OHOS_COMPATIBLE_SDK_VERSION=26.0.0。OpenHarmony 源码或设备的行为不能直接作为 HarmonyOS 产品验收证据。

| 验收入口 | 实测结果 |
| --- | --- |
| macOS 执行 check.c | C11 调用 C++20 的 mixtun_m0_abi_version()，输出 ABI v1，退出码 0 |
| NDK Release 构建 | libmixtun_probe.so 和 C 调用程序 check_abi 均链接成功。工具链提示未使用 --gcc-toolchain，未阻断构建 |
| llvm-readelf 和 llvm-nm | ELF64、DYN、AArch64。库导出原名 mixtun_m0_abi_version，调用程序引用同名符号。库依赖 libace_napi.z.so 并引用 napi_module_register |

目标程序只编译和检查，未在 macOS 上执行 OHOS ELF。版本查询只验证 C 链接和一个定宽整数返回值，不代表生产 ABI、跨语言开销或协议兼容性。

## 接入与生命周期

以下依据华为 [VPN 开发指南](https://developer.huawei.com/consumer/en/doc/harmonyos-guides/net-vpnextension)、[vpnExtension 参考](https://developer.huawei.com/consumer/en/doc/harmonyos-references/js-apis-net-vpnextension/)、[系统授予权限](https://developer.huawei.com/consumer/en/doc/harmonyos-guides/permissions-for-all) 和上述 SDK 声明。采用 Stage 模型，ArkTS 从 @kit.NetworkKit 导入 VpnExtensionAbility 和 vpnExtension。

1. 在 module.json5 的 requestPermissions 声明 ohos.permission.INTERNET，extensionAbilities 注册 type 为 vpn 的 VpnExtensionAbility 子类及入口。安装时授予的联网权限不能代替用户对 VPN 的授权。先检查 SystemCapability.Communication.NetManager.Vpn 和目标设备支持情况。
2. 用户主动启动时，用本应用 bundleName 和扩展 abilityName 构造 Want，调用 startVpnExtensionAbility(want)。尚未信任时系统弹窗，授权后进入扩展 onCreate。API 26 可在启动前用 createVpnObserver().onAuthorizationResult 监听同意或拒绝，保留观察者并在结束时调用 offAuthorizationResult。拒绝或启动异常时保持未连接。启动 Promise 完成不能作为转发就绪信号。
3. 扩展中调用 createVpnConnection(this.context)。为出口实例创建上游套接字，在发送流量前等待 protect(socketFd) 成功，让上游经物理网络发出，避免回流。保护失败则关闭该套接字并报告失败。以 addresses、routes、dnsAddresses、mtu 等构造 VpnConfig，等待 create(config) 返回虚拟网卡 FD。遇到 2203002（已有 VPN）时提示冲突，禁止代替用户拆除其他连接。
4. 建议在同一扩展进程内将 FD 交给原生平台层，明确借用、复制和关闭责任。原生线程处理读写，C ABI 只传配置、批量操作和状态，避免逐包进入 ArkTS。公共核心做路由和 DNS 决策，系统路由与 DNS 配置由平台层负责。
5. 主动断开时停止新工作、取消读写、释放自有资源并等待连接 destroy()，再由已授权的启动方用同一 Want 调用 stopVpnExtensionAbility。扩展 onDestroy 复用幂等清理逻辑。官方指南列出启动方进程退出可触发系统停止 VPN，不能假设具有桌面后台服务的存活语义。异常退出后需核对网络配置基线。

## 真机验收缺口

[HarmonyOS Node-API](https://developer.huawei.com/consumer/en/doc/harmonyos-references/napi/) 适配层 module.cpp 注册 mixtun_probe，导出 abiVersion。下一步在签名测试 HAP 中打包共享库，为 libmixtun_probe.so 声明类型 `export const abiVersion: () => number;`，在扩展中验证以下调用。此片段未编译或执行。

```ts
import probe from 'libmixtun_probe.so';
if (probe.abiVersion() !== 1) {
  throw new Error('ABI 版本不匹配');
}
```

- 分别在获授权的 HarmonyOS 7 arm64 手机、平板记录系统构建号、签名与扩展模块限制，确认扩展内注册和调用成功。未验证分发资质、上架审核或设备策略。
- 在隔离实验网验证首次拒绝、同意、再次启动、已有 VPN、无效 FD、断开和重复清理。用合成 IPv4/IPv6 TCP、UDP 和 DNS 请求核对实际出口、上游保护、FD 释放及停止后的网络配置基线。
- 覆盖锁屏、切网、进程退出与重连，记录丢包、延迟、功耗和资源变化。当前无真机数据，未运行 ArkTS、TUN 或任何协议核心。
