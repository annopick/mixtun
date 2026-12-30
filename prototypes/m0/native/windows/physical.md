# Windows 11 AMD64 物理机受限冒烟

本路径验证一个 sing-box 的 IPv4 TUN、显式 DNS 查询和一条样本 TCP 流。无需 Python、Go、外部目标、服务安装或联网下载。物理机上不要使用隔离 VM 的 tun.json、lab.py guest 或更改任何已有网卡。驱动加载期间仍需保留本地恢复手段。

## 物理机结果

2026-12-30 在 Windows 11 专业版 x86_64（构建 26300）物理机上，通过已有的 RDP 管理员终端运行 sing-box 1.12.14。四轮均创建临时 Wintun，收到 CTRL_BREAK 后以退出码 0 正常结束。每轮停用后的网卡、地址、接口、活动路由和 DNS 快照均与运行前相同。[脱敏事件记录](physical-samples.ndjson)

首轮将新网卡的三个 `fec0:0:0:ffff::` IPv6 默认解析器条目误判为配置变化。脚本现在只接受新网卡上的三个已知默认条目或空列表，保留对该网卡路由及已有网卡配置的原检查。[Microsoft TCP/IP 文档](https://download.microsoft.com/download/9/4/6/946958ef-7b86-4ddc-bfdb-c7ed2af4ce51/tcpip_fund.pdf#page=504)

使用同一目标地址，TCP 8080 经 TUN 双向回显成功。诊断轮把 `hijack-dns` 的端口条件临时扩为 `[53, 53535]`，逐条运行探针。UDP 和 TCP 的 53535 均命中该规则，回环目标收到查询，客户端验证 A 记录。53 端口两种协议在核心均无入站记录，TCP 连接报告套接字访问权限错误，UDP 的回环目标等待超时。

对 `192.0.2.250:53` 查询 WFP 网络事件，两次复现均观测到 UDP、TCP 出站被运行时过滤器 `96307` 丢弃。WFP 状态将其映射到 IPv4 应用层连接授权层 `FWPM_LAYER_ALE_AUTH_CONNECT_V4`，过滤器名称为 `sing-tun`，描述为 `block ipv4 dns`，动作是 `FWP_ACTION_BLOCK`，条件是远端端口 53。此规则在实验核心退出、网络快照恢复之后仍在。现场运行的 sing-box 是 v2rayN 的子进程，规则与 sing-tun 严格路由的 DNS 防泄漏规则一致。Windows 系统解析器的全局行为仍需单独验证，标准 DNS 路径验收未通过。[脱敏 WFP 事件与过滤器快照](wfp-samples.ndjson) [Microsoft netsh WFP 文档](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/netsh-wfp) [sing-tun 对应实现](https://github.com/SagerNet/sing-tun/blob/v0.7.3/tun_windows.go#L319-L339)

## 独立客体对照

2026-12-30 在 Apple Silicon 上使用 QEMU 11.1.3 TCG 安装 Windows 11 Enterprise Eval x86_64（26300.9457），客体使用限制外联的独立虚拟网卡。系统从目标磁盘启动，在首次设置和部署控制台期间发生 `SYSTEM_SERVICE_EXCEPTION (0x3B)`。三个小型转储的异常均为 `0xC0000096`。内核转储及对应 Microsoft 符号将故障指令定位到 `ntoskrnl.exe!HalpAllocatePmcCounterSetEx+0x1c1` 的 `RDPMC`。该版本的 x86 TCG 源码标记该指令未实现。[Microsoft 异常代码](https://learn.microsoft.com/openspecs/windows_protocols/ms-erref/596a1078-e883-4972-9bbc-49e60bebca55) [QEMU 11.1.3 指令实现](https://github.com/qemu/qemu/blob/v11.1.3/target/i386/tcg/misc_helper.c#L73-L84)

保留安装盘，使用 `Nehalem-v1`、双 vCPU 和单线程 TCG 从差分磁盘复跑。在已安装 Windows 的首次设置控制台，从只读盘启动带诊断端口的同一套探针。确认客体没有 v2rayN 或现存 sing-box 进程，探针使用同一份 sing-box 1.12.14 Windows amd64 发行文件。客体 PowerShell 的五个执行策略范围均未设置，本次进程使用 `RemoteSigned`。[PowerShell 执行策略](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_execution_policies?view=powershell-5.1)

| 探针 | 独立 Windows 11 客体 | v2rayN 共存物理机 |
| --- | --- | --- |
| UDP 53 | 通过，核对 A 记录 | WFP 丢弃，目标等待超时 |
| TCP 53 | 通过，核对 A 记录 | WFP 丢弃，连接报套接字访问权限错误 |
| UDP/TCP 53535 | 两条均通过 | 两条均通过 |
| TCP 8080 | 双向回显通过 | 双向回显通过 |
| 停用恢复 | CTRL_BREAK 正常退出，网络基线一致 | CTRL_BREAK 正常退出，网络基线一致 |

独立组完成一轮，串口记录包含各协议的目标侧回执和恢复结果。该组在隔离虚拟网卡上使用显式套接字查询。Windows 系统解析器的全局 DNS 行为和物理机标准端口的共存路径仍待验收。[独立客体串口记录](independent-samples.ndjson)

## 先预检

在已验证的管理员终端中，进入本机仅可信管理员可写的专用目录。先只放 physical.ps1。以下命令均启动独立的 64 位 Windows PowerShell 5.1 进程。遵循本机执行策略。若管理员令牌、脚本签名、Add-Type 或驱动策略不允许执行，停止并保留错误，不调整策略或提权。

```powershell
powershell.exe -NoProfile -NonInteractive -File .\physical.ps1
```

默认只读取系统、会话编号、显示驱动报告的刷新率、管理员令牌、网卡、地址、接口、活动路由、DNS 和 TCP 对端。标准输出含网络配置基线，只在受控位置留存。退出码 0 且出现 preflight ok 后再考虑下一步。若保留网段已有非默认路由覆盖、网关、地址、DNS、TCP 对端或已有 mxM0- 网卡，脚本拒绝继续。还需确认 192.0.2.248/30 未被现场网络、VPN、UDP 或远程管理使用。若无法确认、网络正在切换或不能承受远程会话中断，止于预检。

SSH 下的 refreshHint 只用于记录环境。Wails 高刷与功耗采样需要另在已登录、解锁、前台可见的物理桌面确认实际显示模式和刷新率。SSH 和 RDP 中的读数不能证明屏幕以目标频率呈现。本脚本不切换会话、唤醒主机或更改电源策略。

## 显式启动一次

同目录放置配套 Physical.cs 和核验过来源的 [sing-box 1.12.14 Windows amd64](https://github.com/SagerNet/sing-box/releases/tag/v1.12.14) 发行文件。将下方占位串换成从可信发行包解出、独立核对的 **sing-box.exe** SHA256，非压缩包摘要。保持会话到返回，优先使用带终端的 SSH。若系统提示防火墙放行，不添加例外。

```powershell
powershell.exe -NoProfile -NonInteractive -File .\physical.ps1 -Smoke -Sha256 EXE_SHA256
```

脚本复查基线、摘要、架构、版本、with_gvisor 和动态配置检查。只在本机生成一次性 JSON。使用随机命名的 Wintun 地址 192.0.2.249/30，依靠 Windows 生成的直连路由。禁用 auto_route 和 strict_route，避免自动路由、解析缓存刷新和严格路由过滤。该版本[隧道实现](https://github.com/SagerNet/sing-tun/blob/v0.7.3/tun_windows.go)会初始化新虚拟接口自身的 DNS 为空并关闭其 DNS 注册。不会配置系统解析器或既有网卡。首次创建可能加载或安装 Wintun 驱动，清理范围不含卸载驱动。

活动快照检查原有网络配置及隧道直连路由。探针同时绑定源 IP 和接口索引，只向 192.0.2.250 发包。两次不同名称的 A 查询分别通过 UDP 和 TCP 53 进入 hijack-dns，均转到 127.0.0.1 动态 UDP 端口。另将 TCP 8080 改写到回环动态 TCP 端口，其余流量拒绝。目标与探针在同一个 PowerShell 进程中，用独立套接字验证回环来源、查询名称、返回 A 和回显内容。目标记录包含端口、来源和同一运行标识。未使用系统解析 API，不能推断系统 DNS 接管、无旁路、真实 IP 分流或独立远端出口。

## 判断结果和恢复

- 成功要求退出码 0、udp53、tcp53、tcp8080、stopped、recovery.equal 为真以及 complete。dnsOnTun 单独记录新网卡 DNS。检查每条事件的 data。若采集输出，分开保存标准错误，保留核心诊断。
- 仅本次子进程在挂起状态加入独立 Windows Job 后才运行。finally 向该进程组发 CTRL_BREAK。若 SSH 无共享控制台或 5 秒未退出，关闭 Job 终止所拥有的进程，stopped.data.forced 为真时只算强制退出恢复。PowerShell 进程死亡也会关闭 Job。网络断开不一定立即结束 SSH 进程，异常退出可能没有 after 记录或遗留临时 JSON。
- 最多复查十次网络配置基线。差异、超时或缺少完成记录均视为未通过。先重新只读预检，对照 before、started 的 PID 和网卡名及 after，确认本次进程和虚拟接口已消失。残留或身份不明时停止复跑，交现场管理员核对。不要按进程名批量结束、删除路由、重置 DNS、禁用网卡或改防火墙。快照未覆盖驱动存储、WFP、NRPT 或持久策略。

## 开发侧复核

`powershell.exe -NoProfile -File .\test-physical.ps1` 可单独测网段冲突、活动快照保护和回环夹具。开发时另在禁用外网的 Linux 容器中用 PowerShell 7.4.6 执行 `pwsh -NoProfile -File ./test-physical.ps1 /tmp/core`，其中 core 为 Linux sing-box 1.12.14。原始 TUN 配置通过 check，替换为回环 direct 入站后 UDP、TCP DNS 和 TCP 回显均通过。容器无默认接口，核心报告 missing default interface。该测试未启动 TUN、调用 Windows Job 或验证 SSH 恢复。
