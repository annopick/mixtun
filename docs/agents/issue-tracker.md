# Issue 管理

本项目使用 GitHub Issues 管理需求、技术规格和开发任务。

仓库为 annopick/mixtun，统一使用 gh CLI 操作。
Issue 标题、正文及评论使用中文。

## 操作规范

- 创建任务使用 gh issue create。
- 读取任务使用 gh issue view，同时读取正文、标签和评论。
- 查询任务使用 gh issue list，按状态和标签筛选。
- 评论任务使用 gh issue comment。
- 修改标签使用 gh issue edit。
- 关闭任务前，先发表评论说明处理结果，再执行 gh issue close。

## 任务关系

- 使用 GitHub 原生子任务管理父子关系。
- 使用 GitHub 原生依赖关系管理阻塞关系。
- 所有阻塞任务关闭后，当前任务才可开始。
- 原生关系不可用时，在正文顶部使用 Part of #编号
  和 Blocked by: #编号 记录关系。

## 仓库保护

每次会话首次创建 Issue 前，使用 gh repo view
核对目标仓库为 annopick/mixtun。
目标不一致时，停止创建并向用户确认。

## 技能集成

- 发布技术规格时，创建 GitHub Issue。
- 获取任务时，读取对应 GitHub Issue。
- Wayfinder 使用带有 wayfinder:map 标签的 Issue 管理任务地图，
  通过子任务记录研究、原型、需求澄清和实施任务。
- 领取任务时分配给当前执行者，完成后记录结论并关闭任务，
  同步更新任务地图中的决策记录。

**PRs as a request surface: no.**
