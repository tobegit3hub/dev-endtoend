# dev-endtoend

The end-to-end and separated steps for development.

分步与端到端研发 Skill：用 `gh` CLI 把「方案 → 编码 → PR → review」串成可人工确认的流程，产物统一落在 Issue/PR 评论里。

| Skill | 作用 |
| --- | --- |
| [dev-plan](skills/dev-plan/SKILL.md) | 需求/Issue → 方案设计 → 评论到 Issue |
| [dev-code](skills/dev-code/SKILL.md) | 按方案实现 + 本地测试 → 评论实现报告到 Issue |
| [dev-pr](skills/dev-pr/SKILL.md) | 创建 PR + code review → 评论 review 报告到 PR |
| [dev-endtoend](skills/dev-endtoend/SKILL.md) | 依次执行以上三步，默认每阶段人工确认，`全自动` 跳过确认 |

## 演示视频

[![dev-endtoend 介绍视频](videos/poster.png)](videos/dev-endtoend-intro.mp4)

28.5 秒看懂整条流水线（[下载 MP4](videos/dev-endtoend-intro.mp4)）。视频由 [`videos/make_intro.py`](videos/make_intro.py) 程序化生成，可复现，重新渲染见 [videos/README.md](videos/README.md)。

## 使用

把 `skills/` 下的目录安装到所用 Agent 的 skills 目录，然后在仓库内对话：

- `用 dev-plan 设计 #12` 或 `用 dev-plan 做：支持导出 CSV`
- `用 dev-code 实现 #12`
- `用 dev-pr 给 #12 提 PR 并 review`
- `用 dev-endtoend 完成 #12`
- `全自动：用 dev-endtoend 完成 #12`

## 前置

- 代码托管在 GitHub，当前目录在仓库内
- 已安装并登录 `gh`（`gh auth login`）
- 评论用 `<!-- dev-plan -->`、`<!-- dev-code -->`、`<!-- dev-pr-review -->` 标记幂等更新，重复执行不会刷屏
