# 在单仓库构建和验收跨平台交付物

为同步演进 C ABI、服务与客户端，采用单仓库管理 core、service、cli、desktop、frontend、platform、adapters、packaging、scripts、tests 和 docs。固定 Go、CMake、C++ 工具链、Node.js、Wails 和第三方核心版本，脚本获取并校验核心，避免提交大型二进制。

## 验证和发布

- 提供 Shell 和 PowerShell 的 doctor、bootstrap、build、test、package 脚本。GitHub Actions 覆盖静态检查、单元和集成测试、构建、打包校验、发布、性能和稳定性回归。网络变更及特权测试使用隔离自托管环境，功耗和高刷使用真实设备。
- M0 验证原型和性能基线，关键方案验证通过再进入正式实现。M1 公共核心和规则配置，M2 服务、CLI 和系统网络管理，M3 多出口与 DNS 联通，M4 GUI、托盘及诊断，M5 安装升级修复卸载，M6 三平台性能与 72 小时稳定性验收，M7 正式发布。每阶段独立验证。
- 优先评估 GPL-3.0-or-later，完成 sing-box、Xray、OpenVPN 2 和 3、GUI 及其他依赖的许可证、声明和源码交付审查后再定。
- 交付中文快速开始、三平台安装、协议配置导入、分流与 DNS、常见问题和网络恢复、性能稳定性报告、开发构建、架构设计及第三方许可声明。
