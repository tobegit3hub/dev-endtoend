---
name: dev-code
description: 基于 Issue 需求与已确认的方案设计实现代码，本地测试验证，并把实现报告评论到 Issue。用于编码实现与自测阶段。
---

# dev-code

前置：Issue 中已有 `<!-- dev-plan -->` 方案评论且用户已确认；没有就先走 dev-plan 或询问用户。

## 步骤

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
   > 实现报告（dev-code）

   **分支**：dev/issue-<n>
   **变更**：文件列表 + 一句话说明
   **验证**：命令 → 结果（通过/失败）
   **遗留**：未覆盖项或后续事项
   ```

   ```bash
   id=$(gh api repos/{owner}/{repo}/issues/<n>/comments --paginate \
     -q '.[] | select(.body | contains("<!-- dev-code -->")) | .id' | tail -1)
   if [ -n "$id" ]; then gh api -X PATCH repos/{owner}/{repo}/issues/comments/$id -F body=@report.md
   else gh issue comment <n> --body-file report.md; fi
   ```
7. 输出分支名、报告链接、验证结果，等用户确认后再进入 dev-pr。
