---
name: dev-pr
description: 代码本地验证通过后创建 GitHub PR，对新代码做 code review，并把 review 报告评论到 PR。用于提 PR 与代码评审阶段。
---

# dev-pr

前置：dev-code 已完成、分支已推送、测试通过；否则先回 dev-code。

## 步骤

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
   > Code Review（dev-pr）

   **结论**：通过 / 需修改
   **问题**：`文件:行` 级别（阻塞/建议）+ 原因和改法
   **验证**：已执行命令与结果
   ```

   ```bash
   id=$(gh api repos/{owner}/{repo}/issues/<pr>/comments --paginate \
     -q '.[] | select(.body | contains("<!-- dev-pr-review -->")) | .id' | tail -1)
   if [ -n "$id" ]; then gh api -X PATCH repos/{owner}/{repo}/issues/comments/$id -F body=@review.md
   else gh pr comment <pr> --body-file review.md; fi
   ```

   有阻塞问题：回 dev-code 修复并推送，再更新同一评论；不要 approve 自己的 PR，用评论表达结论。
5. 输出 PR URL 和结论。未获明确要求不合并、不强推。
