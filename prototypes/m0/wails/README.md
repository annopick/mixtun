# M0 · Wails 原生窗口基线

对应 [ADR-0007](../../../docs/adr/0007-desktop-gui.md)、[#1 E22](https://github.com/annopick/mixtun/issues/1) 和 [#2](https://github.com/annopick/mixtun/issues/2)。目前保留 Wails 为候选。已验证 macOS 原生加载、JS ↔ Go 通信和隐藏启动路径。**高刷、可见与最小化的功耗差值均待实机验证，E22 未通过验收。**

只用本地合成数据，Go 内嵌 React 生产包，直接构建 Wails，不启动开发服务器。没有服务、代理、流量读写、Ant Design 或后台轮询。万条等高记录按索引生成，可见 10 行，复用 12 个 DOM 行。自动滚动每秒 1200 CSS 像素，滚动事件只更新首行索引。未模拟每秒流量采集、动态连接增删、独立图表动画及 GUI 关闭后服务存续。

## 复现

从仓库根进入本目录。使用 Go 1.27.3、Node 24.15.0、npm 11.12.1，Wails v2.17.7、React 19.2.4、TypeScript 5.9.3、esbuild 0.27.4 与间接依赖见锁文件。首次拉取依赖需联网。先生成 dist 再编译 Go。

```sh
cd prototypes/m0/wails
npm ci --no-fund --no-audit
npm test
npm run build
go mod verify
go vet -tags desktop,production ./...
go test -tags desktop,production ./...
```

macOS arm64 需 Command Line Tools，实测 SDK 26.5。直接链接时由 link_darwin.go 补充 UniformTypeIdentifiers。原生冒烟约 25 秒，启动后第 10 秒请求最小化，第 15 秒请求恢复，第 25 秒退出。前端加载后独立计时 19 秒。只在测试桌面运行。

```sh
go build -tags desktop,production -o bin/probe .
system_profiler SPDisplaysDataType | grep -E 'Hz|Asleep|Resolution'
pmset -g batt
./bin/probe --smoke > bin/smoke.jsonl & pid=$!
for i in {1..24}; do
  sleep 1
  ps -p "$pid" -o etime=,time=,%cpu=,rss= || break
done
wait "$pid"
node check-smoke.mjs bin/smoke.jsonl
# 交互测量，关闭窗口后读取日志
./bin/probe > bin/manual.jsonl
```

Windows 11 x64 需 WebView2 Runtime。先执行上述公共构建，再用 PowerShell 7.4+ 保留 UTF-8 标准输出。保留控制台便于写日志，测量时移至后台。清单使用 [PerMonitorV2](https://learn.microsoft.com/en-us/windows/win32/hidpi/setting-the-default-dpi-awareness-for-a-process)。

```powershell
go tool rsrc -arch amd64 -manifest probe.manifest -o probe_windows_amd64.syso
go build -tags desktop,production -o bin/probe.exe .
./bin/probe.exe --smoke > bin/smoke.jsonl
node check-smoke.mjs bin/smoke.jsonl
./bin/probe.exe > bin/manual.jsonl
```

本次在 macOS 执行同一资源生成命令，再执行 `GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -tags desktop,production -o bin/probe.exe .`。file 显示 PE32+ x86-64，strings 检出 PerMonitorV2。未运行 Windows 程序。

## 实测记录

2026-12-30，macOS 26.6.2 (25G83) arm64，Apple M4 Max，交流供电。外屏 3840×2160，逻辑 1920×1080 @ 165 Hz，采样期间检查到 Display Asleep 为 Yes。未唤醒显示器或修改系统设置。原生可执行文件直接运行，未打包签名。WebView UA 含 AppleWebKit/605.1.15。以下 UTC 时间取自标准输出。

| 事件 | 时间 | visible | 视口 / DPR | 结果 |
| --- | --- | --- | --- | --- |
| ready | 00:52:02.184 | false | 760×620 / 2 | JS 已加载 |
| start | 00:52:02.185 | false | 同上 | 默认预算 60 Hz |
| idle | 00:52:21.383 | false | 同上 | intervals=[]，summary=null |

19.198 秒内收到 0 次 visibilitychange。初始隐藏时采样器不会安排 rAF。无法据此判断亮屏时 WebKit 的限帧行为，也无法确认窗口最小化的实际视觉效果。日志检查通过只表示阶段齐全且可重算统计。

| 启动后秒数 | 主进程累计 CPU 秒 | ps %CPU | RSS KiB |
| --- | --- | --- | --- |
| 2 | 0.16 | 0.2 | 102000 |
| 9 | 0.17 | 0.0 | 101856 |
| 13 | 0.18 | 0.1 | 102080 |
| 18 | 0.19 | 0.0 | 102144 |
| 24 | 0.25 | 1.4 | 102240 |

仅为短时进程快照，未含 WebKit 子进程、GPU 或整机。普通用户运行 `powermetrics -i 1000 -n 1 --samplers cpu_power,gpu_power` 返回要求超级用户，未提权。无瓦数结果。npm 的三项行为测试、TypeScript 严格检查、构建、go vet 和模块校验通过。Go 包无独立测试，用原生冒烟覆盖桥接。

## 帧时间与真机矩阵

- 选框只改变统计预算。按实际显示模式选择 60、120、144 Hz，165 Hz 仅作补充。先暖机一轮，每个组合固定窗口尺寸，独立采样 60 秒三轮，记录系统、WebView 版本、显卡、供电、刷新模式、缩放和窗口位置。保留每轮日志。隐藏、跨屏、调整大小另测，切勿混入稳态结果。
- idle 含原始相邻 [requestAnimationFrame](https://developer.mozilla.org/en-US/docs/Web/API/Window/requestAnimationFrame) 时间差（ms），隐藏时取消请求，恢复后首帧重新起算，停止后不再安排帧。无样本记 null。hz = 1000 × n / 间隔总和，p50/p95/p99 用升序第 ceil(p × n) 项，within 为间隔 ≤ 1000 / 目标 Hz 的比例，不加容差。时间戳精度可能影响边界。逐轮报告实际频率及 within 是否 ≥ 95%。回调节奏无法证明每帧已呈现，需另用系统呈现轨迹或高速相机检查真实滚动、动画与掉帧。
- Windows 逐一覆盖 100%、125%、150%、175%、200%、250%、300%，另在混合 DPI 与不同刷新率屏间来回拖动 10 次。对照 resize 中的 DPR、视口和屏幕实际位置，检查文字、点击位置和滚动连续性。macOS 在 Retina、ProMotion、固定刷新率外屏分别测试窗口和全屏。两平台连续拉伸窗口 30 秒，记录白屏、闪烁、错位、残影及时间。手动滚至末尾核对第 10000 行。
- 另从可见状态运行冒烟，核对 [Wails 窗口操作](https://wails.io/docs/v2.15.0/reference/runtime/window/) 前后是否收到 [Page Visibility](https://developer.mozilla.org/en-US/docs/Web/API/Page_Visibility_API) 的 false → true，恢复后滚动是否继续。缺少事件时记录平台差异。超时器可能被节流，按日志实际时间分析。

## 功耗复测

使用专用、已获授权的测试机，保持亮度、供电、屏幕模式、环境和后台负载一致。分别测关闭、打开静止、最小化静止和自动滚动。各状态稳定 10 秒后采 45 秒，交替顺序重复三轮。自动滚动组从点击开始计时。核对事件时间，剔除睡眠、切换和启动阶段。记录主进程及可归属的 WebView 渲染和 GPU 进程，无法归属时分列。比较各轮单核 CPU 时间占比、GPU 忙时、唤醒和整机平均瓦数，报告中位数、范围与相对关闭的差值。

- macOS 普通用户可用上面的 ps 命令延长采样，并在活动监视器查看进程。仅已有特权的实验室操作员可按本机 `man powermetrics` 和 `powermetrics -h` 核对支持项后运行 `powermetrics --samplers cpu_power,gpu_power -i 1000 -n 45`。芯片域功率不能直接归给窗口。
- Windows 普通权限先用任务管理器记录 CPU 和 GPU 引擎。已获性能跟踪权限且安装 Windows Performance Toolkit 时，在 WPR 选择可用的 [CPU usage、GPU activity、Power usage](https://learn.microsoft.com/en-us/windows-hardware/test/wpt/built-in-recording-profiles) 配置，开始采集，45 秒后保存，在 WPA 按时间段和进程筛选。跟踪文件仅留在实验机。
- 两平台优先用独立功率计同步采整机输入，每秒一条。无权限或无传感器时将对应指标记为未测，不从 CPU 或能耗评分推算瓦数。此原型不检验 #1 中带协议核心的整机空闲目标。
