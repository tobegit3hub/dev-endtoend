---
name: dev-plan
description: 用户给出需求或 Issue id 时，创建/读取 GitHub Issue，产出方案设计文档并评论到 Issue。用于需求分析、技术方案设计阶段。
---

# dev-plan

只做方案设计，不改代码。

## 步骤

1. **确定 Issue**
   - 给了 Issue id 或 URL：`gh issue view <n> --json number,title,body,url,comments`
   - 只给需求：整理标题和正文，写入临时文件后 `gh issue create --title "<标题>" --body-file req.md`，记下新 Issue 编号。
2. **了解上下文**：读 README、目录结构、相关代码与测试；按需读取，不全文通读。
3. **写方案**（写到临时文件 `plan.md`，精简到能指导编码即可）：

   ```markdown
   > 方案设计（dev-plan）

   **目标**：要解决什么问题、验收标准
   **改动**：涉及文件/模块与关键接口变化
   **步骤**：按序的实现要点
   **测试**：可执行的验证命令与预期结果
   **风险**：影响面、备选方案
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

   `plan.md` 末尾必须带 `<!-- dev-plan -->`。
5. 输出 Issue URL 和一段摘要，等用户确认后再进入 dev-code；用户要求修改则改方案并更新同一评论。
