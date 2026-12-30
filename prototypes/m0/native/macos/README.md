# M0 macOS arm64 原生回环实验

对应 ADR-0001、0002、0004、0006、0008 和 [M0 复测口径](../../../../docs/testing/m0.md)。2026-12-30 在 Mac16,9、Apple M4 Max、64 GiB、macOS 26.6.2（25G83）、低电量模式关闭的宿主执行。无 GUI，未采集刷新率和功耗。三个核心经 file 检查均为 Mach-O 64-bit executable arm64。全程无需 Docker。

## 复现

以普通用户在 Apple Silicon Mac 上运行。使用系统 Python 3.9.6、bash、curl、shasum、tar、unzip，依赖 /opt/homebrew/opt 下已有的 openssl@4、lz4 和 lzo。实测 OpenSSL 4.1.0、LZO 2.10。下载脚本只在本目录 .lab 下解包，校验 SHA-256。OpenVPN 子进程单独设置动态库路径。下载需要联网，测试端点全为本次自建的 IPv4 回环服务。

```sh
cd prototypes/m0/native/macos
sw_vers
uname -m
sysctl -n hw.model hw.memsize machdep.cpu.brand_string
pmset -g | grep lowpowermode
bash fetch.sh
file .lab/sing-box .lab/xray .lab/openvpn/2.7.10/sbin/openvpn
.lab/sing-box version
.lab/xray version
DYLD_LIBRARY_PATH="$PWD/.lab/pkcs11-helper/1.31.0_1/lib:/opt/homebrew/opt/openssl@4/lib:/opt/homebrew/opt/lz4/lib:/opt/homebrew/opt/lzo/lib" .lab/openvpn/2.7.10/sbin/openvpn --version
python3 -B -u lab.py
```

版本与摘要来源为 [sing-box 1.12.14](https://api.github.com/repos/SagerNet/sing-box/releases/tags/v1.12.14)、[Xray 25.12.8](https://api.github.com/repos/XTLS/Xray-core/releases/tags/v25.12.8)、Homebrew arm64_tahoe 的 [OpenVPN 2.7.10](https://formulae.brew.sh/api/formula/openvpn.json) 和 [pkcs11-helper 1.31.0_1](https://formulae.brew.sh/api/formula/pkcs11-helper.json)。Homebrew 元数据会更新，归档摘要固定在 fetch.sh。与 Linux 实验的 OpenVPN 2.6.23 有版本差异。

## 观测

[原始输出](samples.txt) 包含第 0 轮预热及轮换起点的五轮串行样本。每次新建 TCP 连接，计时包含 SOCKS 握手（如有）、HTTP 请求、收齐并逐字节比对随机 1 MiB 和核对目标请求标记。初测等待 EOF 时 Xray 路径约 2 秒，故采用固定正文长度，未定位关闭延迟。各进程共存，UDP OpenVPN 同时在线。

| 应用路径 | 中位数 ms | 最小–最大 ms |
| --- | ---: | ---: |
| 原生直连 | 0.626 | 0.366–0.719 |
| 独立 sing-box SOCKS → 直连出口 | 0.726 | 0.649–1.427 |
| Xray SOCKS → VLESS + XHTTP packet-up + TLS | 4.672 | 4.370–5.358 |
| sing-box SOCKS → Xray SOCKS → 同一 VLESS 出口 | 5.829 | 4.742–7.093 |

目标记录的来源均为 127.0.0.1，单凭来源无法区分路径。Xray 服务端日志确认 12 次到目标的 TCP 接入，与两条代理路径含预热的总次数一致。停掉 Xray 服务端后，组合请求失败且目标新增请求为零，同一 sing-box 的直连入口仍成功（0.534 ms）。重启服务端后组合请求成功（6.654 ms）。仅一次故障窗口，未覆盖延迟重试。

OpenVPN 使用 [2.7 手册](https://openvpn.net/community-docs/community-articles/openvpn-2-7-manual/) 中的 dev null、ifconfig-noexec、route-noexec，点对点 TLS 双端均检查对端证书用途、VERIFY OK depth=0 和初始化完成日志。TCP、UDP 和主动重启后的 UDP 均通过。停止双方和重启后组合访问分别为 6.935 和 9.297 ms。未测自动重连、推送路由、家庭 DNS 或 VPN 业务数据。

## 安全与边界

本机 sudo -n -l 探测返回 1，提示需要密码。未提权，未创建 utun、修改系统设置或操作已有 VPN。每次运行生成临时 CA、证书、密钥和 UUID，不导入钥匙串。私有临时目录随正常退出清理，脚本只终止自己启动的子进程。本次回收 11 个子进程。运行前后 scutil --dns、ifconfig -l、IPv4/IPv6 默认路由的网关和接口查询均返回 0，各自的 SHA-256 前 16 位十六进制摘要一致。比较仅覆盖上述字段，无法证明系统接管后的恢复能力。

正式配置与隔离 macOS guest 未提供。此处用合成规则限定目标，未接 C++ 策略或 LaunchDaemon。仍需在授权隔离环境验证 TUN、双栈、DNS 分组与断线保护、真实网络恢复、并发与长测。短样本受回环、Python 和并行任务影响，不能外推吞吐、规则延迟或 M0 验收达标。

## 单接口 utun 实测

在本目录先以普通用户运行以下两项。第一项只读网络配置，执行本地 sing-box 配置检查和绑定 lo0 的 TCP 对照。第二项沿用上面的独立传输实验。两项均已通过，[预检记录](preflight.txt) 只代表对应时点。

```sh
/usr/bin/python3 -I -S -B -u scoped.py
/usr/bin/python3 -B -u lab.py
```

2026-12-30 经本机管理员授权实际运行 [scoped.py](scoped.py)。sing-box 创建 `utun32`，目标侧观察到回环来源和随机标记，探针核对随机回包及 EOF。停用后接口消失，接口表、网络及静态路由、DNS 与普通目标路由均恢复至预检基线。[实测日志](scoped-samples.txt)

复跑时由操作者在可信、无并发文件修改的工作区执行一次。

```sh
sudo /usr/bin/python3 -I -S -B -u scoped.py --run
```

- 每次重新核对本机固定版本 sing-box 的 SHA-256，在私有临时目录运行副本。检查 TEST-NET-1 的 192.0.2.241 和 192.0.2.249 无本机地址、当前 IPv4 socket、网关或更具体路由占用。只允许默认或 /1 覆盖。预检时两者均由已有 utun84 的 128.0.0.0/1 覆盖。检查是本机瞬时观测，无法排除其他进程随后抢占。没有向原路径发包探测。
- sing-box 以 gVisor、auto_route=false 创建空闲 utun，地址 192.0.2.241/32。仅添加绑定新接口的 192.0.2.249 主机路由，要求 HOST 和 IFSCOPE，普通查询仍走原路径。探针同时绑定新接口索引和源地址。仅该目的地址的指定 TCP 端口可改写到 lo0 的 127.0.0.1 随机端口，其余拒绝。无 DNS、默认路由、物理接口或其他 VPN 配置写入。
- 成功需看到新 utun 对应的 scoped host、目标 socket 实收随机标记及回环来源、探针验证随机回包、stopped 比对及两行 unused，且退出码为零。lo0 对照本身不能证明经过 utun。比对覆盖接口名及索引、IPv4/IPv6 网络和静态路由（含默认路由）、scutil --dns 和普通目标查询。忽略动态主机缓存，运行中允许该接口的 IPv6 作用域链路本地及组播条目。
- 异常时也尝试核对接口索引和路由归属，只删除本次成功添加的作用域路由并停止本次子进程。任何差异均报错，不覆盖外部配置。不要强杀父进程。SIGKILL、系统崩溃和并发网络切换的恢复未验证。
- 本机 PATH 未发现 openvpn，已有 arm64 2.7.10 二进制包含 utun 控制接口和 dev-node 支持，普通用户实测 dev null 双端 TCP、UDP 和 UDP 重启通过。正常双端隧道若在同一主机配置双方地址，内核可能本地交付，无法独立证明受保护数据路径。本次不为 OpenVPN 新增虚拟接口或路由，未验证其原生设备打开、业务转发或断线保护。utun 测试与传输实验分别运行。
