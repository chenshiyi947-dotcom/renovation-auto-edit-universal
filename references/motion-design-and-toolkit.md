# 装修动态图解设计、五轨分工与随附工具手册

## 1. 先回答“画面要证明什么”再画图

决定加动效前先填完这句话：**「听到 ____，观众要看清 ____ 从 ____ 变成 ____。」** 若只能写出“更有气氛”，保留真人或换景别即可。

| 表达目的 | 第一眼给什么 | 只做的关键动作 | 落在什么结果上 |
| :--- | :--- | :--- | :--- |
| 标位置 / 边界 | 墙面、门洞、柜体等参照物 | 沿真实轮廓描线或引线落点 | 橙线/插座图标停在目标位 |
| 对比两个方案 | 同尺度、同视角双图 | 固定基准，只改差异零件或标红错项 | 观众移一次视线即看懂差异 |
| 展示内部构造 | 完整外表面 | 掀开/剖视露内部 | 引线标材料或点位，保留外轮廓 |
| 演示因果 / 动作 | 可识别日常物件 | 完成一次明确变化（断电、推入、切换） | 定格前后差异并落勾选/叉号 |
| 多项清单 / 流程 | 简洁步骤表或点位卡 | 随口播逐项亮出，前项减弱当前突出 | 完成标记等到口播确认再落下 |
| 片尾速查沉淀 | 同批图例重排成网格 | 整体平滑上推后静止 `2.5–3.5s` | 无多余字幕，适合截图收藏 |

---

## 2. 1080 × 1920 竖屏视觉与安全区基准

新素材必须先抽帧复核**人脸、最高/最低手势位置、背景强干扰物（如亮色灯具）与平台 UI 按钮**，再微调坐标：

- **默认配色体系**：墨绿主文字/描边 `#132F2C`、青绿结构 `#397C70`、米纸底 `#FFF9E9`、暖橙动作高亮 `#F66824`、浅橙点亮 `#FFAB46`、深橙索引 `#D95719`；中文字体优先 `Microsoft YaHei`（加粗），数字可用 `Arial`。意义不可只靠颜色传递，保留形状、箭头或文字。
- **分层默认安全区**：
  - **顶栏（分区标题 / 提问）**：左上角 `y ≈ 150–340`，避开右上角强光物体与顶部状态栏；可跨多个知识点复用，无新增信息就空着。
  - **动态图卡**：默认左上角 `(62, 1067–1110)`，宽约 `889 × 321 px`（占幅宽 ~82%，右侧留空给互动按钮），严格避开人脸与手势区；卡内左栏放序号进度条 + 简短大词 + 一句要点，右栏 `440 × 290` 放矢量图解。
  - **口播字幕**：另起一层，置于图卡下方（约画幅高度 `78%–82%`，`MarginV ≈ 340–400`，`MarginR >= 150`），白字深描边 + 单句最多 1 处暖橙关键词高亮，每行建议 4–13 字，不断开主体/数字/否定词。
  - **片尾速查页**：3 列网格（如 3×5 或 3×6）覆盖全屏，末尾静止约 `3s`；正文与字幕在速查页入场帧之前严格结束。
- **节拍参考（30fps）**：卡体约 `0.23s` 缓出，大词逐字错开 ~`0.05s`，右图约 `0.32s` 短弹入；相邻成对概念共享底图坐标只换关键项；手势星点/射线仅贴峰值附近 `17–21` 帧，跟踪不稳直接去掉。

---

## 3. 五轨分工与音效配合

| 轨 | 内容 | 可编辑与返修方式 |
| :--- | :--- | :--- |
| **01 底片与原声** | 精剪净片 `cut.mp4`（+ `-14 LUFS` 混音） | 改剪点回 `keeps.json` 重出并联动更新下游帧表 |
| **02 动态图解** | 透明 ProRes 4444 `art.mov`（Remotion 或内置 `motion.cjs`） | 改统一帧表 `plan.json` 或图形函数后重渲染 |
| **03 标题与字幕** | Overlay Studio 透明字层 `type.mov` + 校对 `subtitles.srt` | 改 `overlay.json` 重渲染，或剪映内用原生字幕（二选一，不重影） |
| **04 配乐（可选）** | 低存在感节拍底乐，避开人声核心频段 | 控制在约 `-30 LUFS` 以下，问答切换轻微闪避 |
| **05 动作音效** | 与视觉变化帧对齐的极短木点、开关声、翻纸声 `sfx.wav` | 仅给有意义的画面变化落声，压低至 `-12 dB` 以下不抢拍 |

> 全时长透明轨必须从 `0` 秒起与主轨严格对齐，空白段保持透明；若片尾有不透明速查页，底片仅在速查页覆盖区用 `tpad=stop_mode=clone` 延长，严禁无遮盖硬定帧。

---

## 4. 随附 Node 图解引擎（`motion.cjs` / `audit.cjs`）速查

将 `assets/example.json` 或 `assets/quote.json` 复制到当前项目目录改名为 `plan.json`（禁止直接改安装目录内文件），常用命令：

```powershell
node "SKILL/scripts/motion.cjs" check "plan.json"
node "SKILL/scripts/motion.cjs" build "plan.json" "v01"
node "SKILL/scripts/motion.cjs" frame "plan.json" "sample.svg" 30
node "SKILL/scripts/motion.cjs" mov "plan.json" "v01/art.mov"          # 末尾可加起止帧如 90 150 先测小段
node "SKILL/scripts/audit.cjs" "plan.json" --art "v01/art.mov" --os "v01/overlay.json" --srt "v01/subtitles.srt"
```

- **计划核心约定**：所有时间基于成片 `fps` 与 `total`（左闭右开 `[start, end)`）；内置 15 个经典装修场景、「步骤」「分工表」以及 **6 大通用 JSON 装修动效模板**（见 [assets/universal_templates.json](../assets/universal_templates.json)，改 JSON 即可 2 分钟渲染全片，速查页最高支持 18 组 3×6 网格）：
  1. **`红黑对比`**：`bad:{tag,title,sub}` + `good:{tag,title,sub}` + `revealAt`，用于避坑 vs 推荐、3要1不要对比。
  2. **`尺寸标尺`**：`orientation:"v"|"h"` + `items:[{label,value,at,accent}]`，用于插座高度、台面尺寸、走道净宽。
  3. **`空间点位`**：`room` + `pins:[{x,y,label,at,accent,dir}]`（百分比坐标，自带防重叠标签避让），用于水电/家具平面点位。
  4. **`时间轴`**：`nodes:[{tag,label,at,accent}]`，用于年代风格演变、施工工序节点。
  5. **`预算拆解`**：`unit` + `bars:[{label,value,text,at,accent}]`，用于装修费用占比、工期分配。
  6. **`速查清单`**：`items:[{text,ok,at}]`（`ok:true` 绿勾 / `ok:false` 红叉），用于水电验收清单、避坑红黑榜。
- **关键帧平滑推拉 + 呼吸感 + 轻调色 LUT 命令速查**：
  ```powershell
  # 方式 A：精剪的同时开启关键帧推拉 + 呼吸感 + 轻调色 LUT（默认 --camera-mode keyframe，零跳切、零抖动）
  python "SKILL/scripts/render_precision_cut.py" "<workdir>" `
    --punch-in 1.18 --zoom-ramp 0.36 --breath 0.03 --zoom-ease cubic `
    --punch-center 0.45,0.44 --punch-min-dur 2.2 `
    --lut warm_studio --lut-strength 0.75

  # 方式 B：对已剪好气口的成片直接施加关键帧推拉 + 呼吸感（支持 --auto-cuts 自动识别停顿切点）
  python "SKILL/scripts/camera_motion.py" "<input.mp4>" "<output.mp4>" `
    --auto-cuts --zoom 1.18 --ramp 0.36 --breath 0.03 --ease cubic --center 0.45,0.44
  ```
- **一键混音合成（含音效 / 可选 BGM 闪避 / `-14 LUFS`）与自动质检**：
  ```powershell
  # 五轨合成 + 自动音效 + 可选 BGM Sidechain 闪避 + 两遍 -14 LUFS 混音
  python "SKILL/scripts/mix_and_composite.py" "base_graded.mp4" "final_master.mp4" `
    --plan "plan.json" --art "art.mov" --type "type.mov" --ass "subtitles.ass" `
    --bgm "<bgm-dir>\干货轻快.mp3" --bgm-vol 0.14

  # 一键全项质检 + 12 宫格接触表
  python "SKILL/scripts/video_qa.py" "final_master.mp4"
  ```
- **Remotion 通用参数化渲染（无需改 `Root.tsx`，传任意 `plan.json` 直接出 `art.mov` 与 `type.mov`）**：
  ```powershell
  Set-Location "<remotion-project-dir>"
  & npx.cmd remotion render src/index.ts UniversalRenovationArt "<out>\art.mov" --props="<path>\plan.json" --codec=prores --prores-profile=4444 --pixel-format=yuva444p10le --image-format=png
  & npx.cmd remotion render src/index.ts UniversalRenovationType "<out>\type.mov" --props="<path>\plan.json" --codec=prores --prores-profile=4444 --pixel-format=yuva444p10le --image-format=png
  ```
  - `--ease` 可选：`cubic`（默认，剪映/PR 同款先慢-中快-后慢 S 曲线）、`snappy`（起手极快推拉 + 柔缓落位）、`quint`（更强冲刺感 S 曲线）；如确需硬切双机位感可传 `--camera-mode cut`。
  - 可选 LUT：`warm_studio`（暖灰选材室高质感）、`bright_clean`（明亮通透干货风）、`site_degray`（工地去灰提亮风）或自定义 `.cube` 路径；4K 源片可追加 `--out-size 1080x1920` 实现无损推拉。
- **字幕专有名词词库命令速查**：
  ```powershell
  python "SKILL/scripts/fix_subtitles.py" prompt                                   # 输出 Whisper 初始提示词
  python "SKILL/scripts/fix_subtitles.py" fix "cut_synced.srt" -o "fixed.srt"      # 批量纠错 + 打印差异清单
  python "SKILL/scripts/fix_subtitles.py" ass "fixed.srt" -o "styled.ass"          # 导出安全区暖橙高亮 ASS
  ```
- **Remotion 规范**：将同一 `plan.json` 传入组件，根时间轴用 `useCurrentFrame()`，卡内动作一律用相对帧 `f - card.start`；禁用墙钟时间、随机函数与 SVG `\n` 换行；导出透明轨使用 `--codec=prores --prores-profile=4444 --pixel-format=yuva444p10le --image-format=png`。
