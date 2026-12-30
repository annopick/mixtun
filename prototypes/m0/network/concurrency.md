# M0 短连接超时复测

## 1.14.12 候选回归

同一 Docker Linux arm64 拓扑升级到 [sing-box 1.14.12](https://github.com/SagerNet/sing-box/releases/tag/v1.14.12)，声明路由的默认域名解析器 `cn` 以通过新版本配置检查。上游已关闭[相同源端口对不同目的地址复用旧会话的问题](https://github.com/SagerNet/sing-box/issues/4224)。

保留 system 栈与操作系统自动分配源端口。三次独立运行 `sh lab.sh 10`，每次六个功能阶段通过，并发 600 次全部完成，合计 1800 次无超时。第三次由仓库默认入口完成。[第一轮](evidence/1.14.12-auto-1.txt)、[第二轮](evidence/1.14.12-auto-2.txt)、[第三轮](evidence/1.14.12-auto-3.txt)保留端口和原始时间。自然压力样本中未观测到跨出口端口复用，旧样本中未明确归因的超时、桌面原生平台和其他负载仍需核对。

另用首次连接直连、第二次走 VPN 的同一对照命令验证新版。源端口不同的 [control](evidence/1.14.12-control.txt) 和复用源端口的 [reuse](evidence/1.14.12-reuse.txt) 均完成两次下载，退出码为 0。旧版的 reuse 会在第二条连接复现超时。

以下记录为升级前的 1.12.14 实验。

2026-12-30，macOS 26.6.2 (25G83) arm64，Docker Engine 29.5.2，Linux 6.12.76-linuxkit aarch64。容器内实测 sing-box 1.12.14（含 with_gvisor）、Xray 25.12.8、OpenVPN 2.6.23、Python 3.12.16，临时端口区间 32768–60999。仅使用实验内部桥 172.30.77.0/24，架构和运行条件见 [README](README.md)。

## 复测命令

在本目录逐条运行。每条命令创建独立环境，预期失败的对照仍须核对错误相位和端点。禁止拿构建失败、bind 失败、DNS 断线探测或线程屏障超时代替下载超时。

```sh
(
    export SING_BOX_IMAGE=ghcr.io/sagernet/sing-box@sha256:797526f5e2c20537240b75debee99da00e554ef6dd84a578f922b588b151a763
    sh lab.sh
    sh lab.sh 10
    PORTS=fixed sh lab.sh 10
    PORTS=fixed sh lab.sh 10
    STACK=gvisor sh lab.sh 10
    for stack in system gvisor; do
        for test in control reuse same-control same; do
            STACK="$stack" sh lab.sh "$test"
            echo "exit=$?"
        done
    done
)
```

- 数字参数为同一环境内的并发组数（1–99，默认 1）。六个功能阶段、原生和 TUN 单路各 20 次只执行一遍。每组 20 轮，每轮直连 .97、代理 .105、VPN .81 同步起跑，各新建 TCP 连接读取 1 MiB，逐次核对策略、目标回报的来源、状态和 SHA-256。10 组共 600 次并发下载，另有 40 次单路测量。
- 默认保留 system 栈和内核自动选端口。fixed 只让并发段依组号、路径和轮次绑定不重复的 16001 起始端口，10 组用到 16600。这个对照隔离了源端口复用，不能代替自然分配回归，也不适用于真实应用。监听、路由和宿主设置不变。
- 每个 socket 超时仍为 4 秒，非整轮期限。记录 connect、request、headers 或 body，ms 从发起下载开始，state 为异常时应用套接字 TCP_INFO 首字节。[Linux 状态枚举](https://github.com/torvalds/linux/blob/v6.12/include/net/tcp_states.h)中 2 表示 SYN_SENT。ports 和 samples 按轮次一一对应，超时位置为 - 和 timeout，详细端口见 timeout 行。功能阶段成功行的来源 IP 后为应用源端口，两者分属不同连接段。任何测量超时均返回非零，并发段保留失败状态继续后续组，不重试失败样本。
- 两次下载的最小对照只启动 .80/28 推送。control 和 reuse 先直连 .97 后 VPN .81，same-control 和 same 两次均走 VPN .81，间隔 1.2 秒。第一次源端口 24001，第二次 control 类用 24002，复用类用 24001。四项都显式设置 SO_REUSEADDR。初版未设置时 gvisor 两次在 bind 返回 EADDRINUSE，已剔除；自然压力和 fixed 均不设置此选项。

## 真实基线

原版 5468a39 的 `sh lab.sh` 完成 100/100，原生、TUN 单路、并发直连、代理和 VPN 的中位数依次为 0.59、2.76、7.35、9.87、9.87 ms。原脚本会把测量超时记为缺样后退出 0。以下是当时在本目录用 zsh 跑的外层检查，给原版最后一行再追加 9 组。得到 30 行汇总，组 5 和 6 各一次 VPN 超时、组 10 一次直连超时，退出 1。单路直连另跑 400 次无超时，去掉 VPN 下载仅跑直连和代理也出现过一次直连超时。

```sh
set -o pipefail
sed '$a\
for i in $(seq 2 10); do verify parallel; done
' lab.sh | sh 2>&1 | awk '/^parallel .* n=20 /{print;n++;if(!/ timeout=0 /)bad++} /Traceback|Error:/{print} END{print n,bad+0;exit (bad||n!=30)}'
```

[增加相位记录后的 system 压力样本](evidence/system-auto.txt)为另一次运行，597/600。三个失败都在 10.78.0.1 到 172.30.77.81:8080 的 connect，state=2，未进入 HTTP 请求。

| 组 / 轮 | 源端口 | 耗时 ms | 先前成功记录 |
|---|---:|---:|---|
| 5 / 5 | 35226 | 4004.21 | TUN 单路直连第 6 次 |
| 5 / 9 | 56706 | 4003.19 | 代理组 1 第 13 次 |
| 6 / 4 | 56854 | 4004.99 | 代理组 2 第 8 次 |

[固定版依赖表](https://github.com/SagerNet/sing-box/blob/v1.12.14/go.mod)引用 sing-tun v0.7.3。[该版 TCPNat.Lookup](https://github.com/SagerNet/sing-tun/blob/v0.7.3/stack_system_nat.go#L78-L106)按源 IP 和端口查表，命中时直接返回旧映射，未比较目的地址。跨目标复用是本实验可重复触发的条件，与上述样本一致。未采集映射表现场或逐包追踪，无法给历史那次无端口记录的超时定因。

[可选 gvisor 栈](https://github.com/SagerNet/sing-box/blob/v1.12.14/docs/configuration/inbound/tun.md)原始规模完成 100/100，重复压力首轮 600/600，[第二轮](evidence/gvisor-auto.txt) 599/600。组 3 第 17 次 VPN 在 connect 超时 4005.18 ms，state=2，10.78.0.1:47306 到 .81:8080 与最后一次 second 功能阶段相同。两个栈的失败模式不能合并归因。保留 system 作为默认，gvisor 仅供对照。

## 最终脚本回归

| 命令与采样记录 | 结果 | 退出码 |
|---|---|---:|
| [sh lab.sh](evidence/final-original.txt) | 原始规模 100/100，三路并发中位数依直连、代理、VPN 为 7.04、9.52、9.66 ms | 0 |
| [sh lab.sh 10](evidence/final-auto.txt) | 单路 40/40，并发 595/600，组 8 直连失败 3 次、组 10 VPN 失败 2 次 | 1 |
| [PORTS=fixed sh lab.sh 10 第一次](evidence/final-fixed-a.txt) | 单路 40/40，并发 600/600 | 0 |
| [PORTS=fixed sh lab.sh 10 第二次](evidence/final-fixed-b.txt) | 单路 40/40，并发 600/600 | 0 |

四次均通过六阶段功能审计。表中链接只保留测量相关输出。核对两次 fixed 的并发源端口均恰好覆盖 16001–16600 各一次。自动分配的 5 次失败全为 connect、state=2。直连的 60810、60824、60826 曾成功用于 VPN，另两次 VPN 端口 50008、50032 未在这份采样记录中找到先前成功下载，不能据此归入同一原因。保留自然压力作为严格失败信号。固定源端口能稳定本次基准测量，尚未解决自动分配下的全部超时。

[两次下载对照的实测输出](evidence/pairs.txt)中，system 的 reuse 第二次连接超时 4006.47 ms，gvisor 的 same 第二次连接超时 4005.35 ms。两次均为 10.78.0.1:24001 到 172.30.77.81:8080，connect、state=2、退出 1，其余六项退出 0。此前同样开启 SO_REUSEADDR 连跑两次跨目标 reuse，system 两次均超时（4006.02、4005.12 ms），gvisor 两次均完成。最小用例不需要并发就能触发，未测不同等待间隔的边界。以上结果限于本实验，不外推桌面平台、DNS 故障或其他版本。
