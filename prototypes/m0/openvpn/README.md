# M0 · OpenVPN 3 Core 兼容性探针

**结论**　建议保留 Core 3.10.1 作为 ADR-0006 的候选适配器。对下列合成配置，C++ 客户端完成真实握手，能分别取得具体推送路由、DNS 地址和全局接管请求。适配层可将这些信息按出口实例交给 mixtun 裁决，见 ADR-0002。继续沿用 ADR-0004 的桌面子进程方案，暂不据此替换桌面核心。

## 复现

在仓库根目录执行，需本地 Linux Docker 引擎或 Docker Desktop、BuildKit、容器可用的 /dev/net/tun 及 NET_ADMIN。首次构建需联网访问镜像仓库、Debian 和 GitHub。

```sh
cd prototypes/m0/openvpn
for f in *.sh; do sh -n "$f" || exit 1; done
sh test.sh
# 单独运行一次服务端变更推送实验
sh run.sh tcp tls-crypt external change cert
# 单独运行错误口令对照，预期退出码 1
sh run.sh tcp tls-auth inline 73 wrong
```

`run.sh` 的五个位置参数依次为传输（udp/tcp）、控制通道（tls-auth/tls-crypt）、材料（inline/external）、推送（73/74/change）、认证（cert/password/wrong）。省略时各取首项。测试以退出码 0 和末行 PASS 表示通过，构建及签发诊断写入标准错误。只运行合成配置，不传入个人文件。容器内的 lab.sh 只供镜像入口使用。

## 实测记录

2026-12-30，宿主 macOS 26.6.2 arm64，Docker Desktop 4.76.0，Engine 29.5.2。容器 Debian 13.6，Linux 6.12.76-linuxkit aarch64，G++ 14.2.0，C++20，OpenSSL 3.5.10，OpenVPN 2.6.14 服务端。Dockerfile 固定基础镜像摘要、直接安装的包版本与 Core 源码 SHA-256。Debian 仓库及间接依赖未做快照，旧包下架会导致重建失败。

[测试标准输出](results.txt) 按下表顺序记录。A 为 10.73.0.0/16 和 10.73.0.53，B 为 10.74.0.0/16 和 10.74.0.53。DNS 通过 dhcp-option DNS 推送。

| 传输 | 控制通道 | CA、证书、私钥及控制密钥 | 认证 | 实测 |
| --- | --- | --- | --- | --- |
| UDP | tls-auth | 内嵌 | 双向证书 | CONNECTED，A |
| UDP | tls-crypt | 外部文件 | 双向证书加口令 | CONNECTED，A |
| TCP | tls-auth | 内嵌 | 双向证书加口令 | CONNECTED，A |
| TCP | tls-crypt | 外部文件 | 双向证书 | 首次 A，再连仅 B，两次 CONNECTED，第二次另收到 redirect-gateway def1 对应的 IPv4 回调 |
| TCP | tls-auth | 内嵌 | 同上方 TCP 内嵌组，改用错误口令 | AUTH_FAILED，无路由、DNS 或 CONNECTED |

服务端和客户端在同一容器内使用 127.0.0.1。服务端通过 TUN 启动，禁用地址和路由执行。客户端显式编译 USE_TUN_BUILDER，通过 merge_config 合并材料、eval_config 校验、provide_creds 提供口令、connect 建连。探针用 Unix 数据报套接字对承接客户端 TUN，打印回调，忽略全局接管请求，收到 CONNECTED 就停止。change 保持客户端文件和证书不变，重启服务端、更换推送并启动新客户端进程。测试精确比较路由、DNS、全局接管回调及连接结果，能发现旧网段残留。每次客户端运行前后比较容器内 /proc/net/route、/proc/net/ipv6_route 和 /etc/resolv.conf，六次均一致。快照不覆盖中途瞬态变化。

运行时容器使用 --network none、只读根文件系统和临时内存目录，不发布端口、不挂载宿主目录。容器仅保留 NET_ADMIN，供服务端打开隔离的 TUN。密钥、证书、口令和配置每组临时生成，容器退出自动移除。仅实验服务端执行固定的 verify.sh 校验口令。客户端未加载脚本或插件。镜像及构建缓存留在本地。

## 验收边界

仅覆盖 #1 E04 的推送输入和回调边界。未验证同进程自动重连、操作系统生效路由、等效默认路由组合过滤、DNS 实际查询与隔离、NAS 传输、断线保护或多出口转发，不能判定 E03/E04/E05/E10 通过。未测 IPv6、纯口令、加密私钥、非合成配置、脚本和插件拒绝策略、目标桌面平台原生运行及鸿蒙。外部引用只在受控目录验证，产品导入前还需限制文件访问范围。性能和分发许可另行评估。

## 官方依据

- [OpenVPN 3 Core 源码](https://github.com/OpenVPN/openvpn3/tree/release/3.10.1) 和 [ClientAPI](https://github.com/OpenVPN/openvpn3/blob/release/3.10.1/client/ovpncli.hpp) 定义配置合并、凭据和连接事件接口。
- [TunBuilderBase](https://github.com/OpenVPN/openvpn3/blob/release/3.10.1/openvpn/tun/builder/base.hpp) 定义路由、DNS、全局接管及隧道建立回调。
- [OpenVPN 2.6 手册](https://openvpn.net/community-docs/community-articles/openvpn-2-6-manual.html) 说明 push、redirect-gateway、dhcp-option、tls-auth、tls-crypt 和 auth-user-pass-verify 的语义。
