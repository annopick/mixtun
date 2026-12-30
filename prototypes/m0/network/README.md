# M0 网络组合实验

对应 #2 的网络部分和 #1 的 E01–E05、E10、E11 的合成子场景。结论限于 Linux ARM64 容器。建议继续验证 ADR-0004、0006 的分进程方案。相同的 C++20 规则表能驱动实际出口并给出单次查询的预期结果。当前更新需要重建 TUN，会中断连接，尚不能承诺无损热更新。

## 复现

在仓库根目录执行。需要支持 Linux 容器的 Docker、可用的 /dev/net/tun、容器 NET_ADMIN 和空闲的 172.30.77.0/24。若子网冲突，Docker 创建网络会失败，请保留现有网络。构建需要访问镜像仓库和 Alpine 软件源。

```sh
cd prototypes/m0/network
sh lab.sh
# 重复压力和固定源端口对照见 concurrency.md
docker run --rm --network none --name mixtun-m0-net-unit mixtun-m0-net:lab python3 -B -m unittest -v
docker ps -a --filter name=mixtun-m0-net
docker network ls --filter name=mixtun-m0-net
```

脚本在构建时编译并测试策略，运行六个功能阶段，再核对目标日志并测量。断言失败返回非零。正常结束和常规退出信号下仅清理本次创建的容器和网络，保留本地镜像和构建缓存。运行时使用 Docker 内部网络，不发布端口，不挂载宿主目录或 Docker 套接字，不修改宿主路由或 DNS。三个容器各用独立网络命名空间，仅服务端启用 IPv4 转发。一次性 CA、密钥、证书、UUID 和协议配置都留在容器 /run 的 tmpfs 中。请只在容器中执行内部脚本。

实测环境为 2026-12-30 的 Docker Desktop，Engine 29.5.2，Linux 6.12.76-linuxkit aarch64。Dockerfile 按摘要固定 Alpine 3.22.2、sing-box 1.14.12、Xray 25.12.8 镜像，按包版本固定 OpenVPN 2.6.23、OpenSSL、Python、iproute2 和 g++。Alpine 仓库没有做快照，传递依赖随仓库变化，旧包下架会影响重建。下方首轮性能表来自旧版 sing-box 1.12.14，本轮候选及对照数据见[短连接超时复测](concurrency.md)。

## 验证路径

地址均省略 172.30.77 前缀。家庭、国内、国际都是合成分类，不依赖真实服务或地理库。

- 客户端 .2 为 UID 1001 设置独立路由表，仅把实验目标 /26 交给 sing-box 的 mix0，其余目的地不可达。核心使用其他 UID，避免回环。对照 UID 1002 走 eth0。脚本检查两者的实际路由。
- 直连出口绑定 eth0。代理通过回环 SOCKS 交给 Xray，再以 VLESS、XHTTP packet-up、TLS 连接 .3 的 8443。脚本检查服务端 XHTTP 监听、VLESS 请求和直连目标未进入代理的日志，并对同一监听端口独立校验证书和 edge.test 名称。该探测协商 TLS 1.3，未逐包分析业务握手。
- .3 同时运行 OpenVPN 2 UDP 服务。客户端用 route-noexec 和自带的 push.sh 读取实际推送，过滤 redirect-gateway def1。回调校验并原子写入同一份路由与 DNS 记录。每次重连前清除上次回调文件，连上后核对本次记录。只接受实验的两个 /28，绑定 vpn0 的流量使用表 90。每次连接都比较主表与基线，只排除 VPN 接口自身的连接网段。内部网络原先没有默认路由。实验借用同一桥内的 .128/28 作隧道地址池，目标通过 .3 回送，无源地址转换。
- policy.cpp 将实际推送前缀排在较宽的直连规则前，按 VPN 状态生成 VPN 或阻断动作。core.py 转译规则为 sing-box 配置。verify.py 独立核对各阶段的 C++ 决定和 HTTP 对端地址。该夹具仅覆盖 IPv4 前缀，未接入其他目录的 ABI 原型。DNS 分组与失败应答由适配脚本处理。
- 独立目标容器 .4 在多个别名上提供 1 MiB 文件和四个 UDP DNS 监听地址。目标记录接受的 TCP 连接、HTTP 来源和应答字节数，客户端逐次校验文件 SHA-256。应用向无监听的 .110 发 TCP、UDP 53 查询，由 TUN 接管，关闭缓存。功能阶段用 UDP 响应中的真实 A 记录发起下载，TCP 查询验证同一地址。audit.py 逐阶段核对目标日志的来源、目的、域名、字节数和次数。

## 观测结果

| 合成场景 | 结果 |
|---|---|
| E01、E02 | .97 看到直连 .2，.105 看到代理 .3 |
| E03、E04 | 推送 .64/28 时 .65 看到 VPN .130，.81 看到 .2。改推 .80/28 后两者交换来源。主表无新增默认或半默认路由 |
| E05、E10 | 停止 VPN 后 .65 下载被阻断，家庭域名两种查询均返回 SERVFAIL，直连和代理仍可用。先重连相同前缀验证恢复，再切换推送 |
| E11 | 终止 Xray 客户端后 .105 下载被阻断，家庭和直连仍可用。国际查询未旁路，重启后恢复 |
| 独立审计 | 21 次 HTTP 请求，32 次上游查询。家庭域名只在 .66 和 .82 分别出现 4 和 6 次，来源均为 .130。国内 .98 收到 12 次来自 .2 的查询，国际 .106 收到 10 次来自 .3 的查询 |

### 短时测量

每行 20 次新建 HTTP 连接，记录发起连接到读完 1 MiB 的毫秒数，不含策略子进程和文件校验。并发阶段三个线程逐轮同步后开始下载。连接或读取超时单独计数，中位数和 P95 仅使用完成的样本，P95 取升序第 ceil(完成数 × 0.95) 项。虚拟桥、调度、Python 和服务端开销均计入。下表及[原始样本](samples.csv)来自同一次运行，100 次均完成。历史超时缺少端口和状态记录。后续复测捕获到连接握手超时，见[并发复现命令与样本](concurrency.md)。当前采样器遇到任何测量超时均返回非零。

| 路径 | 中位数 ms | P95 ms |
|---|---:|---:|
| 原生直连 | 0.55 | 0.68 |
| TUN 单路直连 | 2.35 | 2.83 |
| 并发直连 | 6.55 | 9.42 |
| 并发代理 | 8.66 | 9.94 |
| 并发 VPN | 8.12 | 15.68 |

短文件直连经过 TUN 的完成时间增加，值得继续评估原生直连。样本不足以外推规则延迟、物理网吞吐或 ADR-0006 的性能达标情况。

### 适用边界

断线、重连和重建 TUN 都由脚本驱动，只在切换后的稳定状态验证。Xray 停止时国际查询可能超时或连接关闭，未实现同类备用。目标日志覆盖监听器接受的 TCP 连接和收到的请求，未抓包验证切换瞬间或未完成握手的报文。未验证 IPv6、真实桌面系统 DNS、并发 VPN 冲突、首次连接前保护、自动恢复、缓存、功耗和长测。文件探针直接使用解析结果，真实应用与系统解析链路、网络层字节计数仍待实测。协议间通过本机 SOCKS 衔接，未测其独立成本。

## 官方依据

[sing-box 固定版 TUN 配置](https://github.com/SagerNet/sing-box/blob/v1.12.14/docs/configuration/inbound/tun.md)说明自动路由与手工路由的边界，[DNS 规则动作](https://github.com/SagerNet/sing-box/blob/v1.12.14/docs/configuration/dns/rule_action.md)用于离线临时失败。[Xray 传输配置](https://xtls.github.io/en/config/transport.html)用于核对 XHTTP 和 TLS 组合。[OpenVPN 2.6 手册](https://openvpn.net/community-docs/community-articles/openvpn-2-6-manual/)用于核对 route-noexec、route-up、pull-filter 和推送环境变量。
