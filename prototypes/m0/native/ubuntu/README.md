# Ubuntu 24.04 amd64 离线网络实验

## 复跑

在项目根目录的 Apple Silicon macOS 终端执行。需要 QEMU x86_64、Python 3 与 pip、xz、curl、unzip 和系统自带的 hdiutil、tar、shasum。与 Windows worker 错开，脚本在启动前检查同名 QEMU 进程。先用以下只读命令核对本机网段和资源，确认没有占用 10.231.149.0/24 和 10.78.0.0/30 的本地网络。

```sh
uname -sm
sw_vers
sysctl -n machdep.cpu.brand_string hw.memsize
netstat -rn -f inet
df -h /tmp
ps -Ao pid,comm | grep qemu
qemu-system-x86_64 --version
qemu-system-x86_64 -accel help
bash prototypes/m0/native/ubuntu/run.sh
```

脚本输出专用临时目录。查看其中的 result.log 和串口 console，成功需同时看到 M0-PASS、M0-DONE。无网卡启动可能等待约两分钟，虚拟机限时 15 分钟。关机丢弃写层，临时目录保留下载和构建文件，可在核查后删除。仅在一次性离线 guest 中执行 guest.sh。

宿主下载 [Ubuntu Minimal 发行镜像及校验表](https://cloud-images.ubuntu.com/minimal/releases/noble/release-20261211/)、[Noble amd64 包索引](https://archive.ubuntu.com/ubuntu/dists/noble/main/binary-amd64/)、[sing-box 1.12.14](https://github.com/SagerNet/sing-box/releases/tag/v1.12.14) 和 [Xray 25.12.8](https://github.com/XTLS/Xray-core/releases/tag/v25.12.8)。run.sh 固定镜像、索引和两个发行包的 SHA-256，按索引校验四个 deb。Zig 0.13.0 由 pip 安装在临时目录，交叉编译静态 Linux x86_64 策略程序。未做签名验证。OpenVPN 使用 Noble 初始仓库版本，仅供隔离复现。

## 范围

2026-12-30，Apple M4 Max、64 GiB、macOS 26.6.2 (25G83)。本机未发现可用的 Ubuntu amd64 镜像。无 /dev/kvm，QEMU 11.1.3 的 x86_64 加速器列表仅 tcg。单线程 TCG、1 vCPU、1536 MiB、3.5 GiB 虚拟盘快照、无显示、无虚拟网卡。未采集电源模式。无宿主桥接、转发或宿主网络修改。

prepare.sh 仅转换临时副本，复用 [原实验](../../network/) 的功能阶段、策略、推送处理、HTTP、DNS 和目标侧审计。省略计时循环。guest 内用 Linux bridge 与三对 veth 接入 client、edge、target 三个网络命名空间，地址依次为 10.231.149.2、.3、.4。只有 edge 开启 IPv4 转发。各节点通过 ip netns exec 单独挂载 /run，临时生成凭据。UID 1001 经表 100，UID 1002 对照走 eth0。没有运行容器。

## 验证方法和限制

- 客户端 UID 1001 在接管前和停用后调用系统 gethostbyname，通过仅当前挂载命名空间可见的 resolv.conf 访问 .98，再按返回的地址下载并逐字节检查 1 MiB。运行中的 DNS 探针直接对 .110:53 发起 UDP 和 TCP 请求，目标侧解析器使用 UDP。节点私有 /run 会遮住系统 stub 文件，未测桌面 systemd-resolved 接管。
- 比较客户端前后链路、所有 IPv4 路由表、IPv4 规则和系统 resolv.conf 内容摘要。删除实验节点后比较 guest 初始命名空间的链路、主表、IPv4 规则和该摘要，要求命名空间列表为空。启动时无外部网卡，systemd-networkd-wait-online 曾超时，随后 cloud-init 继续执行。
- 调试时曾因 /run 隔离读不到基线文件，现单独在客户端网络命名空间采集。另一次清理后发现 vclient 留存，清理函数中的 set +e 使后续断言失效，该轮结果作废。已将容错清理限制在子 shell，显式移除残留 veth，复查前清理本实验遗留接口。
- 本次在串口交互式执行，使用只读数据光盘卷标 M0LAB，调用 `mount -o ro /dev/disk/by-label/M0LAB /mnt`，复制文件到空的 /lab 后运行 `bash /lab/guest.sh`。run.sh 将上述步骤合并进 cloud-init 并自动关机，完整自动启动入口只做了脚本语法检查。证据仅摘录最终复跑的串口输出。
- 该实验覆盖 Ubuntu guest 原生内核和进程的 IPv4 功能。没有测物理网卡、默认网络、切换瞬间未完成握手的报文、系统服务崩溃修复、自动重连、IPv6、缓存、长测或功耗。串口中的耗时包含 TCG 开销，不可用于性能验收。

## 复跑结果

[串口记录](serial.log) 第 1–6 行确认 Ubuntu 24.04.5 LTS，内核 6.8.0-155-generic x86_64，OpenVPN 2.6.9、sing-box 1.12.14（system 栈）、Xray 25.12.8。六阶段逐项比对客户端断言与目标收到的 DNS、TCP 连接和 HTTP 请求计数。

| 串口行号 | 观测 |
| --- | --- |
| 27–70 | UID 1001 指向 mix0，1002 指向 eth0。推送 .64/28 和 .66，.65 从 .130 到达，.81 和 .97 从 .2 到达，.105 从 .3 到达。各文件 1048576 字节 |
| 71–122 | VPN 停止后 .65 阻断，家庭域名两次 SERVFAIL，目标无家庭查询，国内和国际仍可用。重连后恢复 |
| 123–144 | 改推 .80/28 和 .82，.81 经 VPN，.65 改直连，家庭查询仅出现在 .82 |
| 145–185 | Xray 停止后 .105 阻断，国际 UDP 超时、TCP 连接关闭，其他两组仍成功。重启后国际查询和下载恢复 |
| 186–216 | 独立 TLS 探针校验 edge.test 成功，Xray 日志确认 XHTTP 监听和 VLESS 请求。客户端基线一致，停用后系统解析仍返回 .97，HTTP 200、来源 .2，最终 guest 仅 lo，M0-PASS |

两次故障均由脚本控制，按稳定阶段检查。OpenVPN 收到 redirect-gateway def1，实验以 pull-filter 和 route-noexec 隔离默认路由变更。此次没有在 guest 配置真实默认出口。
