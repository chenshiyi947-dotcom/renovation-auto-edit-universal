# 零参考图：从视频提取主体人物制作 3:4 抖音封面手册

本流程**无需用户提前准备任何人物参考图或固定形象库**，直接从当前剪辑的视频中自动提取出镜主体人物的最清晰关键帧，完成商业级人像精修与 3:4（`1080×1440`）高点击率中文封面排版，适用于任何博主与任何装修/家居短视频。

---

## 一、三步自动化流程

### 第 1 步：自动从视频提取最佳主体人物帧（去模糊、优选神态）
运行随附脚本 [extract_cover_frames.py](../scripts/extract_cover_frames.py)（传入精剪后的 `cut.mp4` 或原片；如有片尾速查卡可用 `--max-sec` 避开尾页）：

```powershell
python "SKILL/scripts/extract_cover_frames.py" "<video.mp4>" "<workdir>/cover_candidates" --samples 18 --top 3
```

- 脚本会自动在视频人物面部区域计算清晰度与曝光得分，过滤掉手势虚影与糊帧，输出 `candidate_1.jpg` ~ `candidate_3.jpg` 及汇总接触表 `cover_candidates_sheet.jpg`。
- **必做肉眼选帧**：用 `read_file` 查看 `cover_candidates_sheet.jpg`，挑选 **眼睛清晰睁开、嘴型自然不夸张、面部正对镜头且无遮挡** 的 1–3 张主体帧。

---

### 第 2 步：基于视频主体帧生成 3:4 无字精修底图（二选一）

#### 模式 A：AI 商业精修重构底图（推荐，质感最高）
调用 `image-generator`，**直接把第 1 步从视频提取的 1–3 张 `candidate_*.jpg` 作为输入参考图**，套用下方通用提示词模板（只需替换 `{{SCENE_AND_ACTION}}` 段落以贴合本期视频主题）：

```text
Generate a high-CTR 3:4 vertical portrait (1080x1440) Douyin video cover based STRICTLY on the speaker shown in the attached video keyframes.

[1:1 Subject Identity Lock — Extracted Directly From Video]
- Faithfully preserve the EXACT person from the attached video frames: same facial bone structure, eyes, eyebrows, nose, lips, hairstyle, glasses/accessories (if worn in the video), and natural body proportions. Do NOT swap faces or turn them into a generic influencer face.
- Keep their real outfit style from the video (or lightly elevate its tailoring/cleanliness without changing who they are).

[Commercial Editorial Retouching & Photography]
- Commercial portrait retouching: clean, luminous, naturally smooth skin with realistic catchlights in the eyes and soft hair rim light, never over-plastic.
- Shot on medium format 85mm f/1.4 lens: razor-sharp subject, creamy cinematic shallow depth of field background, clean warm editorial lighting, zero harsh shadows.

[Video-Matched Scene, Pose & Prop]
- {{SCENE_AND_ACTION}}
  (Example: Confident half-body portrait in a clean, softly blurred version of the video's interior setting; holding a relevant prop or making a clear natural hand gesture matching the video topic, warm confident eye contact.)

[Douyin 3:4 Composition & Cleanliness]
- Strict 3:4 vertical aspect ratio.
- Leave an unobstructed, clean 24%–26% negative space above the subject's head (soft blurred wall/ceiling tone) reserved for later Chinese title typography.
- ABSOLUTELY NO text, Chinese characters, numbers, logos, or watermarks anywhere in the image.
```

> 同样需用 `read_file` 核验生成底图：五官与视频出镜人 1:1 一致、手部自然、顶部留白充足、无任何乱码文字。

#### 模式 B：纯本地零生图直排版（离线 / 无生图额度秒出兜底）
直接取第 1 步挑出的最清晰高清视频帧 `candidate_X.jpg` 跳到第 3 步，`render_douyin_cover.py` 会自动按 `--crop-y 0.22` 智能保留顶部留白并裁切至 `1080×1440`（如需拉亮去灰可先用内置 `bright_clean.cube` 或 `warm_studio.cube` 轻调色）。

---

### 第 3 步：Python 零乱码中文排版（默认直存桌面）
运行随附脚本 [render_douyin_cover.py](../scripts/render_douyin_cover.py)（使用系统微软雅黑加粗，支持 `*高亮*` 琥珀暖金放大关键词，自动输出至当前用户桌面 `~/Desktop/`）：

```powershell
# 标准底栏版（适合干货/避坑/清单）
python "SKILL/scripts/render_douyin_cover.py" `
  --base "<AI精修底图 或 cover_candidates/candidate_1.jpg>" `
  --pill "装修避坑指南 · 建议收藏" `
  --line1 "装修最容易漏掉的" `
  --line2 "*18处*开关插座" `
  --mode bar --badge "水电必留" --desc "入户 · 客餐 · 厨卫 · 卧室全覆盖" `
  --name "18处开关插座"

# 4 格实景对比条版（适合风格盘点/前后对比）
python "SKILL/scripts/render_douyin_cover.py" `
  --base "<底图路径>" `
  --pill "00年 → 25年 · 装修风格演变" `
  --line1 "锐评不同年代" `
  --line2 "*装修风格*" `
  --mode gallery `
  --cards "图1.png|05 花开富贵" "图2.png|12 欧式奢华" "图3.png|22 奶油风" "图4.png|25 中古风" `
  --name "锐评不同年代装修风格"
```

- **最终核验**：用 `read_file` 检查桌面成品，确认标题底部不压发顶、文字锐利无乱码、底栏不遮挡手势或道具，再交付用户。
