---
name: dev-endtoend
description: 端到端研发流程：需求/Issue → 方案设计 → 编码实现与本地验证 → 创建 PR 并 code review。默认每个阶段停下等人工确认；用户输入"全自动"时尽可能自动跑完全流程。用于一句话完成需求→方案→编码→PR→review。
---

# dev-endtoend

用 `gh` CLI 把「方案 → 编码 → PR → review」串成可人工确认的流程；各阶段产物以 Issue/PR 评论落盘，聊天里只给摘要和链接。

## 输入

- Issue id/URL 或需求文本
- 可选：`全自动`

记录 Issue 编号；进入编码阶段后记录分支名，进入 PR 阶段后记录 PR URL，后续步骤复用。

## 流程

### 1. 方案

只做方案设计，不改代码。

1. **确定 Issue**
   - 给了 Issue id 或 URL：`gh issue view <n> --json number,title,body,url,comments`
   - 只给需求：整理标题和正文，写入临时文件 `req.md` 后 `gh issue create --title "<标题>" --body-file req.md`，记下新 Issue 编号。
2. **了解上下文**：读 README、目录结构、相关代码与测试；按需读取，不全文通读。
3. **写方案**到临时文件 `plan.md`，精简到能指导编码即可：

   ```markdown
   > 方案设计

   **目标**：要解决什么问题、验收标准
   **改动**：涉及文件/模块与关键接口变化
   **步骤**：按序的实现要点
   **测试**：可执行的验证命令与预期结果
   **风险**：影响面、备选方案

   <!-- dev-plan -->
   ```

4. **评论到 Issue**（幂等：已有标记评论则更新，否则新建）：

   ```bash
   id=$(gh api repos/{owner}/{repo}/issues/<n>/comments --paginate \
     -q '.[] | select(.body | contains("<!-- dev-plan -->")) | .id' | tail -1)
   if [ -n "$id" ]; then
     gh api -X PATCH repos/{owner}/{repo}/issues/comments/$id -F body=@plan.md
   else
     gh issue comment <n> --body-file plan.md
   fi
   ```

5. 输出 Issue URL 和摘要。非全自动：问"方案是否确认？"，确认后才继续；有修改意见则改方案并更新同一评论后重新确认。

### 2. 编码

前置：Issue 中已有带 `<!-- dev-plan -->` 的方案评论且用户已确认；没有就先完成方案并询问用户。

1. **读取依据**：`gh issue view <n> --json number,title,body,url,comments`，取带 `<!-- dev-plan -->` 的评论作为实现方案。
2. **建分支**（默认分支自动探测）：

   ```bash
   base=$(gh repo view --json defaultBranchRef -q .defaultBranchRef.name)
   git fetch origin && git switch -c dev/issue-<n> origin/$base
   # 分支已存在则 git switch dev/issue-<n>
   ```

3. **实现**：严格按方案改动，不扩大范围；顺手发现的问题记入报告，不顺手改。
4. **本地验证**：按仓库配置识别命令（package.json scripts / Makefile / pyproject / go test 等），至少跑测试与构建，记录实际命令和结果；失败就修到通过。
5. **提交推送**：只 `git add` 本任务相关文件，然后

   ```bash
   git commit -m "feat: <摘要> (#<n>)"
   git push -u origin dev/issue-<n>
   ```

6. **实现报告评论到 Issue**（幂等，标记 `<!-- dev-code -->`），内容：

   ```markdown
   > 实现报告

   **分支**：dev/issue-<n>
   **变更**：文件列表 + 一句话说明
   **验证**：命令 → 结果（通过/失败）
   **遗留**：未覆盖项或后续事项

   <!-- dev-code -->
   ```

   ```bash
   id=$(gh api repos/{owner}/{repo}/issues/<n>/comments --paginate \
     -q '.[] | select(.body | contains("<!-- dev-code -->")) | .id' | tail -1)
   if [ -n "$id" ]; then gh api -X PATCH repos/{owner}/{repo}/issues/comments/$id -F body=@report.md
   else gh issue comment <n> --body-file report.md; fi
   ```

7. 输出分支名、报告链接、验证结果。非全自动：问"代码是否确认？"，确认后才继续。

### 3. PR + Review

前置：编码阶段已完成、分支已推送、测试通过。

1. **确认状态**：`git status` 干净，分支已推送，验证通过（以 Issue 中 `<!-- dev-code -->` 报告为准，必要时重跑测试）。
2. **创建 PR**（已存在则复用）：

   ```bash
   base=$(gh repo view --json defaultBranchRef -q .defaultBranchRef.name)
   gh pr view --json url,number 2>/dev/null || \
     gh pr create --base "$base" --head dev/issue-<n> \
       --title "<摘要> (#<n>)" --body-file pr.md
   ```

   `pr.md` 包含：`Closes #<n>`、方案与实现报告链接、变更摘要、验证命令与结果。
3. **Review 新代码**：`gh pr diff <pr>` 只看本 PR 改动，检查正确性、边界、测试覆盖、安全与范围外改动。
4. **Review 报告评论到 PR**（幂等，标记 `<!-- dev-pr-review -->`；PR 评论接口与 Issue 相同，用 PR 编号）：

   ```markdown
   > Code Review

   **结论**：通过 / 需修改
   **问题**：`文件:行` 级别（阻塞/建议）+ 原因和改法
   **验证**：已执行命令与结果

   <!-- dev-pr-review -->
   ```

   ```bash
   id=$(gh api repos/{owner}/{repo}/issues/<pr>/comments --paginate \
     -q '.[] | select(.body | contains("<!-- dev-pr-review -->")) | .id' | tail -1)
   if [ -n "$id" ]; then gh api -X PATCH repos/{owner}/{repo}/issues/comments/$id -F body=@review.md
   else gh pr comment <pr> --body-file review.md; fi
   ```

   有阻塞问题：回编码阶段修复并推送，再更新同一评论；不要 approve 自己的 PR，用评论表达结论。
5. 输出 PR URL 和结论。

### 全自动

跳过以上人工确认连续执行，仅在下列情况停下询问：

- 需求或方案有实质歧义
- 测试失败且无法自行修复
- 缺少 gh 认证/权限或工具
- 需要合并、强推、删除等破坏性操作

## 汇总

输出 Issue URL、PR URL、review 结论、验证命令与结果。

## 约束

- 未明确要求不合并不强推。
- 各阶段产物以 Issue/PR 评论落盘，聊天里只给摘要和链接。
