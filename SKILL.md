---
name: renovation-auto-edit-universal
description: >-
  装修与家居短视频端到端自动剪辑通用独立技能：涵盖口播气口精剪、画外音提词/编导跟读剥离、NG重录择优、
  64位子像素关键帧呼吸推拉、3套轻调色LUT、B-roll实拍选镜与五类体裁导演编排、6大通用JSON动态图解与15词场景、
  装修专有名词字幕纠偏、广电响度混音（含可选BGM自动闪避）、零参考图从视频提取主体人物制作3:4抖音封面、
  自动化质检与剪映 MCP / Remotion / Overlay Studio 多轨交付。
  适用于装修知识口播、水电避坑、工地巡检、完工案例、本地推广等全流程制作。
---

# 装修口播全自动剪辑与封面通用工作流（`renovation-auto-edit-universal`）

将长条原始口播素材（常含 60%–80% 静音气口、画外编导提词、卡壳重录）与可选 B-roll 实拍，一站式加工为**高节奏、零残音、画面有证据、音画字幕严丝合缝**的竖屏成品与可编辑多轨工程。

> 核心原则：**保护原片 → 声学分诊+听审锁净片 → 画面服务句意 → 统一帧表防漂移 → 质检通过再交付**。  
> 禁止单凭 ASR 文字直接硬切，禁止用无关画面或空洞动效硬填，禁止把未经核实的假设写成实测。

---

## 一、单一主链路（6 步线性闭环）

按本次任务需求裁剪下游步骤（如仅要精剪净片则止于第 2 步；无 B-roll 时第 3 步只做图解/留白；不进剪映则交付本地分轨与预览）：

### 第 1 步：建档核片与 CFR 工作代理
1. **区分素材角色**：核对主讲原片、授权 B-roll、参考成片、文案稿与品牌尾板；不靠文件名猜归属，原片与已有工程一律只读。
2. **转恒定帧率正立代理**：用 `ffprobe` 查分辨率、旋转角与帧率。手机 VFR 竖拍（如 `1920x1080` 带 `-90°` 旋转）必须先转成正立 `30fps CFR` 代理 `proxy.mp4`（`libx264 -preset fast -crf 20`），并同步抽 `audio16k.wav`（16kHz 单声道 PCM）。

### 第 2 步：气口精剪、画外音提词剥离与半自动择 Take
> 详细算法与判据见 [精剪与画外音剥离手册](./references/precision-cut-and-prompts.md)。

1. **声学分诊**：运行 [analyze_islands.py](./scripts/analyze_islands.py) `analyze --pack`，自动完成底噪校准（要求动态范围 `S - F >= 8 dB`）、语音岛切分、主讲/画外音双特征标注（**响度差 15–20 dB 为主判据**，基频 F0 为辅助），并生成 `~26s` 打包听审 MP3 与时间对照表。
2. **听审择 Take（半自动护栏）**：
   - 剔除画外提词、笑场、确认问句与卡壳废句；核对全集条目编号或文稿要点是否完整闭环（防预设窗漏岛）。
   - **同义多遍重录**：自动选取最完整流畅、无多余停顿的最终 Take 直接推进。
   - **语义分歧护栏**：若同一句两遍在**数字、单位、对象、否定词或施工结论**上存在分歧且无锁定稿依据，**暂停该句并列出三栏对照（文案｜实说及源时间｜备选差异）询问用户**后再定稿。
3. **帧对齐精剪、自动景别推拉与轻调色 LUT**：
   - 运行 [render_precision_cut.py](./scripts/render_precision_cut.py) 执行 `trim`/`atrim` + 整数帧对齐 + `12ms/15ms` 防爆音微淡化 + `concat`（禁用 `select` 滤镜），同时输出交互微调页 `review.html`。
   - **可选关键帧平滑推拉 + 呼吸感（默认 `keyframe` 模式，零跳切、零抖动）**：加 `--punch-in 1.18`（1080p）或 `--punch-in 1.28 --out-size 1080x1920`（4K 无损推拉），通过 [camera_motion.py](./scripts/camera_motion.py) 的 64 位浮点光学锚点 + Bicubic 子像素插值，在切点执行 `0.36s` S 曲线关键帧快速推近/拉远，停留期叠加 `±3%` 极轻呼吸微移，人脸像素级锁稳不抖；对已剪好气口的成片也可直接单独调用 `camera_motion.py`。
   - **可选轻调色 LUT 预设（统一全片影调）**：加 `--lut warm_studio|bright_clean|site_degray --lut-strength 0.75`（内含 3 套 3D `.cube` 预设），拉齐主讲与 B-roll 影调、去灰提通透；人像磨皮美颜明确留给剪映草稿，不用 FFmpeg 硬扛美颜。
   - **必做全程回听**：抽听 `out/cut_check.mp3`；发现切口残留 0.1–0.2s 画外气音或结尾轻响，立即用 `analyze_islands.py micro` 打印 30ms 能量瀑布，右移起剪点或收紧尾点至 `-50 dB` 谷底重渲染。
4. **累计漂移校准**：以 `ffprobe` 实测的 `cut.mp4` 真实总时长 `actual_dur` 为唯一时间基准，按 `scale = actual_dur / sum_dur` 统一校准后续 SRT、ASS、图解 `plan.json` 与 Overlay Studio 时间轴。

### 第 3 步：画面导演决策（B-roll 实拍 / 图解 / 留白）
> 五类体裁、6 种构图、素材索引与合规红线见 [B-roll 与画面导演手册](./references/broll-and-directing.md)。

1. **先问“观众此刻要看什么”**：
   - 表达态度、反问、承诺或角色情绪 → **保留真人**；无新增视觉信息时留白。
   - 已有清晰实拍可证明动作/过程/空间/读数 → **优先授权 B-roll**（切入看动作/关键词，看清结果后在结论或换题处回人；插镜原声默认静音）。
   - 讲抽象结构、空间位置、参数对照或缺少合适实拍 → **画动态矢量图解**，并能区分“示意”与“现场实拍”。
2. **合规与真实性红线**：禁止跨工地冒充本单整改/验收结果；禁止借插镜掩盖改变句意的音频拼接；未提供授权口令/赠品/品牌尾板时如实列缺口，不擅自虚构。

### 第 4 步：图解、字幕、混音与封面制作
> 视觉规范、五轨结构及自带脚本命令见 [动效设计与工具手册](./references/motion-design-and-toolkit.md)。

1. **先试最难一段再批量出图**：抽 3–4 个关键帧（含动作峰值与片尾速查页）叠真人帧核验人脸、手势、背景亮物、字幕及平台安全区无遮挡后，再全量渲染透明通道 ProRes 4444 分轨（`art.mov` / `type.mov`）。
2. **广电级人声混音**：`highpass=f=80` → 轻度降噪 `afftdn=nf=-25` → 温和压缩 `acompressor` → **两遍 `loudnorm=I=-14:TP=-1.5:LRA=11`**；叠动作音效 `sfx.wav` 后务必再次两遍 `loudnorm` 收口，禁止峰值顶到 `0 dBFS`。
3. **字幕词库纠偏与零参考图封面制作**：
   - 转录前用 [fix_subtitles.py](./scripts/fix_subtitles.py) `prompt` 提取内置 [装修高频词库](./assets/renovation_glossary.json) 作为 Whisper 初始提示词；转录后用 `fix_subtitles.py fix` 自动纠偏装修同音错字并输出变更清单，用 `fix_subtitles.py ass` 一键导出安全区高亮 ASS（或导出 SRT 进剪映转原生动态字幕，二选一避免双字幕）。
   - **零参考图 3:4 抖音封面（直接从视频提取主体人物）**：详见 [从视频提取主体做封面手册](./references/cover-from-video.md)。先用 [extract_cover_frames.py](./scripts/extract_cover_frames.py) 从视频自动抽取最清晰的 3 张主体人物帧并肉眼选出最佳神态帧，再直接用该帧调用 `image-generator` 商业精修重构 3:4 无字底图（或离线直排兜底），最后由 [render_douyin_cover.py](./scripts/render_douyin_cover.py) 零乱码中文排版并默认保存至当前用户桌面 `~/Desktop/`。

### 第 5 步：多轨组装（本地预览 + 剪映 MCP）
> 环境命令、FFmpeg 9 参数与剪映 MCP 限制见 [Windows 与多工具避坑清单](./references/windows-and-jianying-pitfalls.md)。

- **本地五轨预览**：底片（仅在片尾不透明速查页覆盖区用 `tpad` 延长）+ 透明标题字层 + 透明图解层 + 混合人声/音效合成 `preview-composite.mp4`。
- **剪映 MCP 多轨草稿**：按 `jianying-create` 流程新建或确认切换草稿，从 0 秒对齐落轨；**仅传纯音视频/图片附件（禁传 `.srt` 进附件）**，完成后按回执 `previewAction` 展示预览卡。

### 第 6 步：全项质检（`video-qa`）与清晰交付
- **必过检查**：规格探测（分辨率/30fps/yuv420p/48kHz）+ `blackdetect`（0 黑帧）+ `silencedetect`（无异常长静音）+ `ebur128`（`-14.0 ± 0.5 LUFS`, `True Peak <= -1.5 dBFS`）+ **12 宫格接触表 + 尾帧肉眼核验**（静音能看懂变化，开声词画同步无漂移）。
- **交付区分**：明确列出「净片 / 全包装预览成片 / 封面 / 透明分轨 / 可编辑工程 JSON / 字幕 SRT / 波形复核页 `review.html` / 剪映草稿」及已知限制或待补拍缺口，不把预览冒充剪映导出。

---

## 二、随附工具与参考索引

| 类别 | 文件 | 用途 |
| :--- | :--- | :--- |
| **精剪脚本** | [scripts/analyze_islands.py](./scripts/analyze_islands.py) | 底噪校准、语音岛提取、`dB/F0` 画外音标注、`~26s` 打包听审 MP3、30ms 能量瀑布 |
| **精剪脚本** | [scripts/render_precision_cut.py](./scripts/render_precision_cut.py) | 整数帧对齐防爆音精剪、联动关键帧呼吸推拉、3 套轻调色 LUT、防漂移 SRT 与 `review.html` |
| **运镜脚本** | [scripts/camera_motion.py](./scripts/camera_motion.py) | 64 位子像素关键帧快速推近/拉远 + 持续呼吸感运镜（人脸像素级锁稳、零抖动，可独立运行） |
| **字幕脚本** | [scripts/fix_subtitles.py](./scripts/fix_subtitles.py) | 提取装修 Whisper 提示词、同音专有名词批量纠错与差异审校、安全区暖橙高亮 ASS 导出 |
| **混音合成** | [scripts/mix_and_composite.py](./scripts/mix_and_composite.py) | 自动读 `plan.json` 合成音效 + 可选 `--bgm` 人声自动闪避 + 两遍 `-14 LUFS` 混音 + 五轨合成 |
| **自动质检** | [scripts/video_qa.py](./scripts/video_qa.py) | 一键输出规格、黑帧、静音、`-14 LUFS / TruePeak` 响度与 12 宫格接触表 |
| **封面抽帧** | [scripts/extract_cover_frames.py](./scripts/extract_cover_frames.py) | 零参考图从视频自动评估清晰度与曝光，抽取 Top-3 清晰主体人物帧与选帧接触表 |
| **封面排版** | [scripts/render_douyin_cover.py](./scripts/render_douyin_cover.py) | 1080×1440 抖音 3:4 零乱码中文排版脚本（支持标准清单底栏、4 格实景条与智能裁切，默认存桌面） |
| **图解脚本** | [scripts/motion.cjs](./scripts/motion.cjs) / [timeline.cjs](./scripts/timeline.cjs) / [audit.cjs](./scripts/audit.cjs) | 内置 15 固定场景 + **6 大通用 JSON 模板**（[universal_templates.json](./assets/universal_templates.json)）+ 最多 18 项速查页 |
| **内置资产** | [assets/luts/](./assets/luts/) / [assets/renovation_glossary.json](./assets/renovation_glossary.json) | 3 套 `.cube` 轻调色预设（`warm_studio` / `bright_clean` / `site_degray`）与装修行业字幕词库 |
| **参考手册** | [references/cover-from-video.md](./references/cover-from-video.md) | 零参考图从视频提取主体人物制作 3:4 抖音封面的完整提示词与双模式流程 |
| **参考手册** | [references/precision-cut-and-prompts.md](./references/precision-cut-and-prompts.md) | 气口保护边、画外提词分离、打包听审、半自动择 Take 护栏与 30ms 修边 |
| **参考手册** | [references/broll-and-directing.md](./references/broll-and-directing.md) | 五类装修体裁、6 种句内构图、B-roll 索引可信度分级与真实性合规红线 |
| **参考手册** | [references/motion-design-and-toolkit.md](./references/motion-design-and-toolkit.md) | 图解配色/版式/节拍、五轨分工、`motion.cjs` 计划约定与 Remotion/Overlay 规范 |
| **避坑手册** | [references/windows-and-jianying-pitfalls.md](./references/windows-and-jianying-pitfalls.md) | PowerShell 5.1、FFmpeg 9、NVENC、累计漂移、Overlay 竖线字幕与剪映 MCP 避坑 |
