# M0 · Wails 原生窗口基线

## 外屏 60／120／144 Hz 补测

macOS 26.6.2 arm64 的外屏保持 3840×2160 和逻辑 1920×1080、DPR 2。由 Core Graphics 在测试进程生命周期内切换刷新率。每档用同一 760×620 窗口前台滚动 60 秒，退出该进程后核对恢复 165 Hz。运行期间另用 Core Graphics 和 AppKit 核对 144 Hz 模式。实际显示模式切换方法可查 [Core Graphics API](https://developer.apple.com/documentation/coregraphics/cgdisplaysetdisplaymode%28_%3A_%3A_%3A%29)。

```sh
cd prototypes/m0/wails
npm ci --no-fund --no-audit
npm run build
go build -tags desktop,production -o bin/probe .
swiftc with-refresh.swift -o bin/with-refresh
for hz in 60 120 144; do
    ./bin/with-refresh "$hz" "$PWD/bin/probe" > "bin/$hz.jsonl"
    node verify.mjs --raf "bin/$hz.jsonl"
done
```

| 外屏 | rAF 平均频率 | 回调间隔 P95 | 严格周期预算内 |
| --- | ---: | ---: | ---: |
| [60 Hz](evidence/mac-modes/60.ndjson) | 60.00 Hz | 19 ms | 42.57% |
| [120 Hz](evidence/mac-modes/120.ndjson) | 59.98 Hz | 19 ms | 0.03% |
| [144 Hz](evidence/mac-modes/144.ndjson) | 71.96 Hz | 16 ms | 0.09% |

每档一轮，宿主仍有其它实验进程。Wails 测试页记录的是 WebKit 的 rAF 回调，时间戳在该环境呈整数毫秒，可用样本无法证明物理呈现数量。120 和 144 Hz 下回调节奏约为显示频率的一半，原因待定位。现有观测不足以通过高刷验收。

同机在 165 Hz 亮屏时取得一次 `powermetrics` 芯片域读数。CPU 5.180 W、GPU 3.480 W、CPU/GPU/ANE 合计 8.660 W。采样约 1.03 秒，当时仍有并行实验，读数仅验证传感器可读。尚无四状态可比较样本。芯片域读数不包括整机及显示器输入。

2026-12-30 02:30–02:35 UTC，在交流供电的同一台 Mac 和 165 Hz 外屏上完成一轮四状态对照。每组识别到目标状态后稳定 10 秒，再采 45 秒。保留完整落在组内的 `powermetrics` 样本，按传感器秒级时间戳再留 1 秒边界余量。静止组保持可见，最小化组报告不可见，滚动组保持可见并完成 60 秒 rAF 记录。[对齐样本与状态事件](evidence/chip-power-165.ndjson)

| 状态 | 样本 | CPU 中位 W | GPU 中位 W | CPU/GPU/ANE 合计中位 W | 合计范围 W |
| --- | ---: | ---: | ---: | ---: | ---: |
| 关闭 | 41 | 4.004 | 3.331 | 7.419 | 4.089–20.114 |
| 前台静止 | 42 | 3.035 | 1.342 | 4.378 | 3.978–8.381 |
| 最小化 | 42 | 3.094 | 1.329 | 4.382 | 3.880–7.803 |
| 前台滚动 | 42 | 3.879 | 1.455 | 5.331 | 4.935–9.371 |

关闭组的后台负载波动较大。滚动组与前台静止组的合计中位数相差 0.953 W，仅代表这轮顺序采样的芯片域差值，尚不足以归因 Wails 的净功耗或估算整机功耗。165 Hz 滚动组 rAF 平均 164.94 Hz、P95 7 ms、周期预算内 90.62%，低于 95% 门槛。物理呈现和交错重复整机功耗仍待验收。

### WindowServer 软件侧呈现

2026-12-30 02:56 UTC，在同一台 Mac 的 165 Hz 外屏上，ScreenCaptureKit 按测试进程 PID 和窗口标题限定采集。测试版在窗口右上角加了二进制帧序号，供采集器读取。记录窗口帧的 WindowServer `displayTime` 和序号，去掉连续重复序号，以首次观察时间计算间隔。采集期间后台同时下载 Windows 客体镜像。[Apple 帧时间字段](https://developer.apple.com/documentation/screencapturekit/scstreamframeinfo/displaytime)

60 秒滚动产生 9,897 个 rAF 序号，平均 164.95 Hz。窗口采集看到了首尾序号和其中 7,992 个不同序号，观察频率为 133.20 Hz，间隔 P95 为 11.40 ms。当前采集链路的漏采未能排除，未观察序号不能作为面板掉帧计数。实际面板刷新仍待独立仪器验证。[窗口采集样本](evidence/mac-windowserver/165-frames.csv) [同轮 rAF 日志](evidence/mac-windowserver/165-raf.ndjson)

经测试机操作者授权后，可在同一亮度和模式下用以下命令采集关闭、静止、最小化及滚动窗口。脚本按 Wails 事件确认状态并保留原始芯片域记录。

```sh
sudo -v
python3 -B collect-chip-power.py bin/probe bin/chip-power-run
```

对应 [ADR-0007](../../../docs/adr/0007-desktop-gui.md)、[#1 E22](https://github.com/annopick/mixtun/issues/1) 和 [#2](https://github.com/annopick/mixtun/issues/2)。目前保留 Wails 为候选。已验证 macOS 原生加载、JS ↔ Go 通信、隐藏启动和 165 Hz 模式可见窗口滚动回调。**目标刷新率的真实呈现、可见与最小化的功耗差值均待实机验证，E22 未通过验收。**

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

## 锁屏阶段只读检查与实机入口

2026-12-30 UTC 01:10–01:12，本机 Mac16,9，macOS 26.6.2 (25G83) arm64，交流供电。重复检查可用以下命令，输出只保留状态和显示模式。

```sh
sw_vers
uname -m
sysctl -n hw.model
pmset -g batt | head -1
ioreg -n Root -d1 | grep -oE '"(CGSSessionScreenIsLocked|kCGSSessionOnConsoleKey|kCGSessionLoginDoneKey)"=[A-Za-z]+'
system_profiler SPDisplaysDataType | grep -E 'Resolution|Hz|Online|Asleep'
xcrun --find xctrace
ioreg -p IOUSB -w0 | grep -Ei 'power meter|watt|energy|power monitor'
mkdir -p bin
node telemetry.mjs > bin/telemetry.jsonl
node verify.mjs --telemetry bin/telemetry.jsonl
node verify.mjs --telemetry evidence/20261230.ndjson
```

- OnConsole、LoginDone、ScreenIsLocked 均为 Yes。唯一枚举到的外屏 3840×2160，逻辑 1920×1080 @ 165.00 Hz，Online 和 Display Asleep 同为 Yes。采集前后均锁屏、休眠。没有另行授权的交互设备。未登录、唤醒、启动 GUI 或调整显示设置。165 Hz 为配置值。未采到新 rAF、呈现、CPU 或 GPU 数据。
- 当前 Command Line Tools 下 xcrun 找不到 xctrace。普通用户 powermetrics 返回 `must be invoked as the superuser`，没有提权。USB 名称筛查未发现可识别的功率计，串口清单也未发现可用仪器，未接入外部测量服务。
- [只读实机原始字段](evidence/20261230.ndjson)来自 AppleSmartBattery 的 PowerTelemetryData。01:11:07.935Z 至 01:11:52.933Z 共 46 次读数，跨度 44.998 秒。SystemPowerInAccumulatorCount 仅在第二次读取时从 9787837 跳到 9787897，SystemPowerIn 从 11100 变为 23920，第 2 至 46 个读数相同。未核实公开单位、更新时间和覆盖范围，不能按秒积分或换算 W。此段仅验证遥测可读性，锁屏和并行工作负载不满足关闭组基线。未取得整机或芯片域功耗。
- 本轮 `npm test` 六项、`npm run build`、`go mod verify`、`go vet -tags desktop,production ./...`、`go test -tags desktop,production ./...`（无 Go 测试）及 macOS 原生构建通过。后续亮屏记录见下文。单元测试的数列只检查算法。

### 对接实机日志

按上文构建。仅在已解锁、常亮且有授权的目标桌面运行。单独预热，正式每轮启动新进程，关闭窗口后再校验。先开启独立仪器并同步时钟。滚动组选与实测模式相同的预算，点击自动滚动，等待自然结束。屏幕黑底数字随每次回调递增，便于相机逐帧对照，会增加少量绘制负载。静止组不点击，最小化组从可见窗口手动最小化。两组保持状态超过 55 秒再退出。关闭组确认进程已退出，另存进程检查证据。

```sh
./bin/probe > bin/run.jsonl
node verify.mjs bin/run.json
```

每组在 bin/run.json 写入一个真实 JSON 对象，路径相对于该文件，时间统一 UTC。原片、追踪与仪器文件留在本机 bin 下。按以下字段填入实测值。

| 字段 | 内容 |
| --- | --- |
| device、display、conditions、sync | 四个非空字符串。分别记录机器和系统及 WebView、物理屏型号和刷新模式及缩放、供电亮度和负载及人工状态核对、仪器型号与采样精度及时间同步误差 |
| hz、state、log | 核对后的数字 60、120、144 或补充 165。状态取 scroll、static、minimized、closed。log 为 run.jsonl，closed 省略 |
| kind、source | 仅回调用 raf 和 webview。呈现用 present 和 camera 或 display-trace。整机输入用 power 和 input-meter |
| raw、csv | 呈现和功耗必填。原始仪器文件路径和对应的两列 UTF-8 CSV 路径 |
| from | 仅功耗必填，稳定至少 10 秒后的 ISO 8601 UTC 起点，取后续 45 秒 |

呈现 CSV 表头为 `epoch_us,frame`。第一列为 Unix 微秒整数，第二列为屏上新出现且对应列表移动的回调序号。仅取 60 秒窗口内每个新序号首次出现的时刻。相机须有足够时间分辨率，确认无断采，保留重复画面造成的长间隔。系统轨迹须能对应目标窗口已显示内容和序号，无法关联时只报 rAF。脚本校验首尾覆盖到 100 ms 内，分别输出回调和已观察呈现的 hz、p95 和 within。unseen 为未在导出中观察到的回调数，可能含边界帧。轨迹连续性需要核对原片，精度不足或无法排除断采时不能判通过。

功耗 CSV 表头为 `epoch_us,watts`，仅取窗口内独立输入功率计的正瓦数，至少 45 点，相邻及首尾缺口不超过 1.5 秒。meanInputW 按首末读数间梯形积分除以实际秒数，逐轮与同条件关闭组相减。进程 CPU、GPU 和唤醒另表记录。校验器检查时间、状态事件和数值一致性，无法认证来源、实际刷新模式、物理遮挡、最小化原因或关闭状态。需人工对照原始文件，缺项保持未测。当前 E22 仍未验收。

## 亮屏阶段 165 Hz 补充实验

同日 UTC 01:13:11 复查时，控制台 UID 与当前进程相同，系统已不再报告锁屏或休眠。仍为同一块 4K 外屏，未更改系统设置。随后直接执行原生窗口。预热时发现同一毫秒的 start 和 ready 经异步桥倒序到达，正式版等待 ready 写完再启动。预热结果不计入统计。

```sh
# 已授权、未锁屏、已处于 165 Hz 的单屏 macOS 桌面，按上文构建后执行
./bin/probe --run165 > bin/warm.jsonl
sh collect165.sh
# 脚本打印本轮 bin/run165.* 目录。复核留档时执行
for log in evidence/165/*.ndjson; do node verify.mjs --raf "$log"; done
```

脚本仅用于本次补充模式，不能替代核实物理屏幕状态。每轮启动前与退出后检查控制台和显示模式，分别保存 before 和 after。每个进程运行约 66 秒，启动后自动滚动 60 秒，随后退出。cpu 文件为每 10 秒一次的主进程 ps 快照，依次为运行时间、累计 CPU 时间、%CPU、RSS KiB。窗口 760×620 CSS 像素、DPR 2，WebView UA 含 AppleWebKit/605.1.15。日志中的 visible 来自页面可见性，无法排除局部遮挡。滚动序号更新会改变负载，未用相机检查白屏和错位。

[第一轮实机元数据](evidence/165/1.json)可用 `node verify.mjs evidence/165/1.json` 复算。功耗和物理呈现需各自的外部仪器文件。

| UTC 开始 | rAF 间隔数 | 平均 Hz | P95 / 最大 ms | ≤ 6.060606… ms | 进程第 10 至 60 秒 CPU 增量 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 01:14:56.950 | 9876 | 164.75 | 7 / 33 | 84.33% | 4.41 s |
| 01:16:04.572 | 9892 | 164.89 | 7 / 41 | 85.06% | 4.02 s |
| 01:17:12.412 | 9884 | 164.81 | 7 / 31 | 82.85% | 4.04 s |

三轮回调频率中位数 164.81 Hz，严格预算内占比中位数 84.33%，均低于 95% 目标。原始间隔只观察到整数毫秒，6 ms 与 7 ms 跨越预算边界。不能把这一比例解释为实际掉帧率。主进程 CPU 增量除以约 50 秒，约占一个逻辑核 8.04% 至 8.82%，未计 WebKit 或 GPU，无法推算功耗。没有独立功率计、显示轨迹或高速相机。未调整屏幕刷新率，60、120、144 Hz 的物理呈现、四种状态的整机功耗和混合 DPI 均待实测。

另跑一次 `./bin/probe --smoke`，通过 `node check-smoke.mjs evidence/visible-smoke.ndjson` 复核。UTC 01:18:29.270 可见，01:18:39.602 隐藏，01:18:44.542 恢复可见。两次变化相隔 4.940 秒。切换实验最长回调间隔 602 ms，无法定位原因。此轮统计预算默认 60 Hz，显示模式仍为 165 Hz，不能作为 60 Hz 测试或最小化功耗结果。所有探针均已退出。
