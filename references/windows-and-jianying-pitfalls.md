# Windows、FFmpeg 9、Overlay Studio 与剪映 MCP 避坑清单

## 1. Windows PowerShell 5.1 与 Python 环境
- **命令连接符**：PowerShell 5.1 不支持 `&&` / `||`，统一用 `;` 分隔并检查 `$LASTEXITCODE`。
- **避免内联复杂 Python**：PowerShell 传递原生 EXE 参数易吞双引号，多行或含路径引号的脚本先落盘 `.py` 再执行。
- **伪 `python` 占位符**：若直接执行 `python` 报 exit `9009`（Microsoft Store 占位符），改用本机真实解释器绝对路径。
- **UTF-8 中文读取**：在 Windows 运行第三方未显式指定 `encoding="utf-8"` 的脚本（如 `cut-video/make_review.py`）前，务必先设 `$env:PYTHONUTF8 = "1"`。
- **Node CLI 执行策略**：PowerShell 下调用 `npx` 易被 `npx.ps1` 执行策略拦截（`UnauthorizedAccess`），统一改用 **`npx.cmd`**（如 `& npx.cmd remotion render ...`）。

---

## 2. FFmpeg 9+ 破坏性变更与稳定参数
- **filtergraph 脚本**：旧 `-filter_complex_script` 已移除，改用 **`-/filter_complex filter.txt`**。
- **帧率控制**：旧 `-vsync` 已移除，改用 **`-fps_mode cfr`** 或 **`-fps_mode vfr`**。
- **老显卡 NVENC API 不兼容**：遇 `Required: 13.1 Found: 11.1` 时，稳定回退至 `libx264 -preset fast -crf 18 -pix_fmt yuv420p -movflags +faststart`。
- **单帧导出**：FFmpeg 9 导出单张图需带 `-frames:v 1 -update 1`；若 `yuv420p` 叠加 PNG 导 JPG 报 `Non full-range YUV`，改输出 `.png` 或用 Pillow 合成。
- **ASS 字幕路径**：Windows 下直接在滤镜里写带盘符冒号的路径易出错，最稳做法是设置 `cwd` 到字幕目录并传相对名 `-vf "ass=subtitles.ass"`，中文字体写 `Microsoft YaHei`。

---

## 3. 累计帧漂移与多轨响度收口
- **多段拼接时长漂移**：60–100+ 段 `trim+concat` 拼接后，实测 `cut.mp4` 时长常比各段理论之和多 `+0.5 ~ +1.2s`。**绝不跳过 `ffprobe` 实测总长线性校准**，否则片尾字幕与图解会提前约 1 秒。
- **禁止仅靠默认 `alimiter` 收尾**：人声叠音效后用默认 `alimiter` 易触发自动增益冲到 `-12.5 LUFS / 0.0 dBFS`。统一用**两遍 `loudnorm=I=-14:TP=-1.5:LRA=11:linear=true`** 收口，再跑 `ebur128=peak=true` 确认实测落点为 `-14.0 LUFS / -1.5 dBFS`。

---

## 4. Remotion 与 Overlay Studio 导出要点
- **Remotion SVG 细节**：SVG `<text>` 不解析 `\n` 换行（需拆成多条 `<text>`）；避免用彩色 Emoji 字符（如 `❌`/`✅`），改用矢量勾选/叉号防跨字体乱码。
- **Overlay Studio 无头导出**：
  - `outputDir` 必须提前创建，否则直接报错失败。
  - 本地服务地址 `base` 写 `http://127.0.0.1:5177`（避开 Windows `localhost` IPv6 坑）。
  - `caption-track` 的 `lines` 必须为 **竖线格式 `start|end|text|`**（关键词用 `*词*` 包裹），切勿写成 `start-end | text`，否则字幕静默为空。
  - 导出完成后记得关闭临时 Vite 服务进程释放端口。

---

## 5. 剪映 MCP 联调要点
- **附件白名单**：剪映 `attachments` 仅支持音视频/图片媒体文件（`.mp4/.mov/.wav/.mp3/.jpg/.png`）；**严禁把 `.srt` 放入 `attachments`**，否则会直接触发「部分附件未能导入，任务未发送」。字幕由用户在剪映「文本 → 导入本地字幕」一键载入。
- **跨草稿会话改绑**：若同一对话已绑定旧草稿，新草稿任务会返回 `agent_project_binding_mismatch`。必须经用户确认后依次调用：`create_project` → `open_project` → `get_agent_sessions` → `switch_agent_session(confirmed=true)` → `submit_task`。
- **跟进与预览**：提交后严格按 `heartbeat.pollAfterMs` 定时调用 `get_task`，完成后先按回执 `previewAction` 调用 `preview_video` 发预览卡再回复结果。
