# videos

项目介绍视频及其生成脚本。

[![dev-endtoend 介绍视频](poster.png)](dev-endtoend-intro.mp4)

| 文件 | 说明 |
| --- | --- |
| [`dev-endtoend-intro.mp4`](dev-endtoend-intro.mp4) | 28.5 秒介绍视频，1920×1080 / 30fps / H.264 / ~0.6 MB，无音轨 |
| [`poster.png`](poster.png) | 标题卡封面，用作 README 缩略图与分享预览图 |
| [`make_intro.py`](make_intro.py) | 生成器：Pillow 逐帧绘制 → 管道喂给 ffmpeg 编码 |

## 重新生成

```bash
# 依赖：python3 + Pillow、ffmpeg（macOS: brew install ffmpeg）
python3 videos/make_intro.py
```

默认输出 `videos/dev-endtoend-intro.mp4` 与 `videos/poster.png`。常用参数：

```bash
# 只导出几张静帧看效果，不编码（时间是成片里的秒数，调版式用）
python3 videos/make_intro.py --at 1.5,14,27 --frames-dir /tmp/frames

# 换画质/帧率，或只出封面
python3 videos/make_intro.py --crf 28 --fps 24
python3 videos/make_intro.py --skip-video --poster videos/poster.png

# 改总时长：时间轴按 38s 设计稿等比缩放，只加速、不丢内容
python3 videos/make_intro.py --duration 38   # 复现 38s 加长版
python3 videos/make_intro.py --duration 20   # 更短的 20s 版
```

时间轴的设计长度是 38s（见 `DESIGN_TOTAL`），落盘时长由 `--duration` 等比缩放（默认 28.5s，约 1.33×），所以每个场景的占比不变。

渲染是确定性的：在**同一套字体 + 同一 ffmpeg/libx264 版本**下重跑会得到逐字节相同的 MP4，可以放心用它复现历史版本；换环境后编码器默认参数可能变化，画面一致但字节可能与历史文件不同。

## 内容与结构

| 时间 | 段落 | 讲什么 |
| --- | --- | --- |
| 0–2.6s | 标题 | 项目定位：把一句需求变成可 review 的 PR |
| 2.6–6.8s | 痛点 | 需求在 Issue、改动在终端、评审在 PR，靠人手搬运 |
| 6.8–19.5s | 流水线 | `dev-plan` → `dev-code` → `dev-pr`，每步产物与「人工确认」关卡 |
| 19.5–24.8s | 上手 | 终端里两句话跑完整个流程 |
| 24.8–28.5s | 收尾 | 幂等评论 / 人工确认关卡 / 全自动模式 + 仓库地址 |

改文案或时间轴直接编辑 `make_intro.py`：每个场景是一个 `scene_*()` 函数，参数是场景内本地时间（38s 设计稿口径），`SCENES` 列表负责分配时间段。

## 字体

脚本默认使用 macOS 自带字体，非 macOS 环境需要改 `make_intro.py` 顶部的 `CJK_TTC` / `MONO_TTC`：

- 中文：PingFang SC（`/System/Library/Fonts/PingFang.ttc`）
- 等宽：Menlo（`/System/Library/Fonts/Menlo.ttc`）

中文与等宽混排由 `draw_mixed()` 逐字选字体，避免中文变成豆腐块。换成思源黑体 / JetBrains Mono 之类的开源字体同样可用（注意调整 `CJK_FACE` 里的 face index）。
