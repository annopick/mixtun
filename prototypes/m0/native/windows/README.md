# Windows 11 x86_64 原生网络实验入口

**2026-12-30 未运行 Windows guest。** 这次只验证了目标夹具、日志审计和非 Windows 拒绝路径。没有 Windows 构建号、接管流量、DNS 恢复或性能样本。不能据此判定 M0 通过或解释原有全局 DNS 故障。

物理机通过已验证的 SSH 运行时，请只用[独立预检和受限冒烟](physical.md)。以下 tun.json 和 guest 步骤仅限隔离虚拟机。

## 可用性与边界

在共享宿主 macOS 26.6.2 (25G83)、Mac16,9、M4 Max arm64 上只读检查。16 个逻辑核、64 GiB 内存，工作卷初次可用 401 GiB，复查 400 GiB。以下命令供复查，镜像路径仅本地查看。

```sh
sw_vers
uname -sm
sysctl hw.model machdep.cpu.brand_string hw.memsize hw.ncpu
df -h .
for t in prlctl vmrun VBoxManage utmctl qemu-system-x86_64 swtpm pwsh; do command -v "$t"; done
qemu-system-x86_64 --version
qemu-system-x86_64 -accel help
ls /opt/homebrew/share/qemu | grep edk2
ps -Aco comm | grep qemu
find "$HOME" /Volumes /Users/Shared /private/tmp \( -iname '*.iso' -o -iname '*.vhd*' -o -iname '*.vmdk' -o -iname '*.qcow2' -o -iname '*.pvm' -o -iname '*.utm' -o -iname '*.vmx' \) -print 2>/dev/null
```

- QEMU 11.1.3 的 x86_64 加速器只列出 tcg。有 edk2-x86_64-secure-code.fd，PATH 未找到 swtpm、prlctl、vmrun、VBoxManage、utmctl 或 pwsh。可读路径命中麒麟、Android、Ubuntu 相关介质。未发现获授权的 Windows 镜像或运行实例。未探测远程桌面账户或启动他人的虚拟机。扫描忽略权限错误，不能排除其他位置存在镜像。
- [微软评估中心](https://www.microsoft.com/en-us/evalcenter/evaluate-windows-11-enterprise)列有 Enterprise x64 ISO，面向 IT 专业人员，注册后评估 90 天，安装时按要求登录和激活。本次没有获授权的注册身份或已许可 guest，未提交个人信息、下载介质或代为接受条款。
- [微软 VM 要求](https://learn.microsoft.com/en-us/windows/whats-new/windows-11-requirements#virtual-machine-support)包括至少两个虚拟处理器、4 GB 内存、64 GB 存储及安全启动与虚拟 TPM 要求，还需核实宿主处理器支持。磁盘容量够，当前跨架构只能软件模拟，未验证合规的 vTPM 和启动链。未绕过检查。Windows 本轮分配 0 vCPU、0 虚拟磁盘，资源留给同时准备 Ubuntu 的 worker。未操作已运行的 QEMU。
- 下一轮优先使用已有授权、支持 Windows 11 的 x86_64 虚拟化宿主，建议分配 4 vCPU、8 GiB、80 GiB，启用 UEFI 安全启动和 TPM 2.0。先与 Ubuntu worker 核对资源，按许可完成安装、登录、激活后再隔离。不得用 Arm64 Windows 上运行的 x64 应用替代。

## 在两台专用 guest 内复现

只用没有 NAT、桥接、宿主网卡或其他成员的内部虚拟交换机。通过虚拟机控制台操作。每台仅一张实验网卡，无默认网关，无外部 DNS。准备好离线工具后创建可回滚快照。脚本不会创建虚拟机或配置物理网卡。以下地址在 **guest 内** 预置。

| 角色 | 地址 | 条件 |
| --- | --- | --- |
| Linux 目标 | 192.168.77.3/24 | 允许 .2 访问 UDP 53、5354 及 TCP 8080、8081，端口空闲。198.18.0.10/32 保留为实验服务地址，隔离网不发布该路由 |
| Windows 11 x64 | 192.168.77.2/24 | DNS 仅 192.168.77.3，172.19.0.0/30 空闲，管理员控制台，未运行其他代理或 VPN |

两端放置 lab.py 和 Python 3.9+。Windows 使用原生 x64 Python，并在当前目录放置 tun.json 和核验来源与摘要的 [sing-box 1.12.14 Windows amd64 发行包](https://github.com/SagerNet/sing-box/releases/tag/v1.12.14)所需文件。先检查运行环境和配置。若检查失败，保留诊断并停止。以下步骤尚未在 Windows 执行。

1. Linux 目标机前台启动，另一个终端确认首行 ready。权限仅用于绑定实验地址 53 端口。

```sh
sudo python3 -B -u lab.py serve > target.jsonl
```

2. Windows 管理员 PowerShell A 记录环境，检查 CPU 架构为 9、桌面系统为 Windows 11、DNS 与拓扑符合上表。脚本检查单活动网卡、地址、无默认路由，无法自行证明虚拟交换机隔离或许可。

```powershell
Get-CimInstance Win32_OperatingSystem | Select-Object Caption,BuildNumber
Get-CimInstance Win32_Processor | Select-Object Architecture,NumberOfLogicalProcessors
Get-CimInstance Win32_ComputerSystem | Select-Object TotalPhysicalMemory
Get-CimInstance Win32_VideoController | Select-Object CurrentRefreshRate
powercfg /getactivescheme
Get-NetIPConfiguration
Get-DnsClientServerAddress
.\sing-box.exe version
.\sing-box.exe check -c tun.json
if ($LASTEXITCODE -ne 0) { throw 'config check failed' }
cmd /c "python -B -u lab.py guest --isolated-vm > guest.jsonl"
```

3. A 的第一次提示表示基线探针成功。在同目录另开管理员 PowerShell B，前台运行下列命令，待 TUN 就绪后回 A 按回车。A 第二次提示时在 **B** 按 Ctrl+C，确认核心已退出再回 A 按回车。即使活动探针报错也要正常停止 B，保留两端日志。

```powershell
.\sing-box.exe run -c tun.json
```

4. A 检查退出码和日志。将 complete 的 16 位实验标识带到目标机。目标机 Ctrl+C 停止夹具后运行审计。

```powershell
$LASTEXITCODE
Get-Content guest.jsonl | ForEach-Object { $_ | ConvertFrom-Json } | Select-Object event,phase,equal,token
```

```sh
read -r run_id
python3 -B lab.py audit target.jsonl "$run_id"
```

## 怎样读证据

每个阶段用不同的绝对域名，经 Windows 系统解析函数查 IPv4，直接对返回地址发起 HTTP GET，核验回显内容。独立目标记录来源、监听端口、查询名和 HTTP 写出字节。下表是预期值，全部来源应为 192.168.77.2。

| 阶段 | 目标 DNS UDP | 返回 A | 目标 HTTP TCP |
| --- | ---: | --- | ---: |
| before | 53 | 192.168.77.3 | 8080 |
| active | 5354 | 198.18.0.10 | 8081 |
| after | 53 | 192.168.77.3 | 8080 |

活动阶段使用[限定路由的 TUN](https://github.com/SagerNet/sing-box/blob/v1.12.14/docs/configuration/inbound/tun.md)和[路由动作](https://github.com/SagerNet/sing-box/blob/v1.12.14/docs/configuration/route/rule_action.md)将实验服务地址的 8080 明确改写到目标 .3 的 8081，便于区分同源直连流量。该地址是夹具固定映射，未验证 ADR-0003 的真实 IP 分流。系统解析若同时访问原生 53，目标审计会拒绝。目标只能看到送达监听器的请求。

要求 guest 退出码 0、recovery.equal 为真、有 complete 且独立审计输出 target-ok。比较停用 3 秒后的网卡、IPv4 地址、接口度量与 DHCP、活动路由和 DNS 服务器列表。差异保留在 snapshot，可能包含外部变化。失败时保存证据、确认进程退出、回滚专用 guest 快照，不批量重置 DNS 或路由。未枚举 WFP、NRPT、持久路由或验证异常退出修复。尚缺 TCP DNS、IPv6、三核心组合、家庭域名隔离、断线、长测和性能对照，详见[复测口径](../../../../docs/testing/m0.md)。

## 本次实际执行

在本目录、宿主 Python 3.9.6 执行。测试仅绑定 127.0.0.1 动态端口，不启动 sing-box。

```sh
python3 -B -m unittest -v
python3 -m json.tool tun.json >/dev/null
python3 -B lab.py guest --isolated-vm
```

test_loopback 经 UDP 收到 198.18.0.10 并另经 TCP 核验 HTTP 回显。test_audit 接受合成三阶段日志，拒绝缺失、跨端口 DNS 旁路、重复 HTTP 和错误来源。两项 OK。配置仅通过 JSON 语法检查。最后一条在 macOS 返回 1，提示 requires administrator on Windows 11 x64 guest。
