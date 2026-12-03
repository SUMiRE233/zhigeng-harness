# 知更-demo · 单文件离线演示

`zhigeng-demo.html`（仓库根目录）是本目录 `template.html` + `demo-data.json` 的构建产物。

## 真实性边界

- **真实**：四幕中的问题、回答、引用原句、告警 `before_after`、敲门归并、临时回执、交接红线与在途事项，逐字来自 `Benchmark v1.1` 真机运行记录（`live-v11-r2` / `live-v11-r2-opt1`）。
- **编排**：步骤顺序、角色视角、按钮交互是为演示设计的；离线版不调用任何模型，不包含 Live API。
- **未修饰**：C09 在真机里是 `conflict_unresolved`（记 9.5），演示中如实标为「正式口径已更新 · 冲突待财务确认」，没有改成满分闭环。

## 文件

| 文件 | 用途 |
| :--- | :--- |
| `build_data.py` | 从 `.coordination/runtime/benchmark_v1/` 抽取真实字段，生成 `demo-data.json` |
| `demo-data.json` | 四幕演示数据（真实文本 + 少量演示元信息） |
| `template.html` | 单文件 HTML/CSS/JS 模板（含 `/*__DATA__*/` 占位） |
| `build.py` | 注入数据，生成根目录 `zhigeng-demo.html` |
| `record_video.js` | Playwright 驱动 demo 录像：默认 34 镜头全量版（所有步骤，自适应倍速，约 2:50）；`DEMO_CURATED=1` 为 22 镜头精剪版（1.4×，约 2:10） |
| `out/zhigeng-demo.mp4` | **提交物**：2:50 全量版（34 镜头）+ 配乐；由静音全量版经 `add_audio.cjs --full` 合成 |
| `out/zhigeng-demo-full.mp4` | 静音全量源（34 镜头，供重新配乐） |
| `out/zhigeng-demo-audio-cues.json` / `-credits.txt` | 配乐时间点与 CC BY / CC0 署名 |

## 重建

```powershell
# 在仓库根目录
python demo/build_data.py
python demo/build.py
```

## 重录视频

```powershell
cd demo
npm install              # 首次：playwright + ffmpeg-static（已 skip browser download，使用本机 Chrome）
npx playwright install ffmpeg
node record_video.js               # 全量静音源：34 镜头，自适应倍速，约 2:50 → out/zhigeng-demo-full.mp4
node demo/add_audio.cjs --full     # 配乐合成 → out/zhigeng-demo.mp4（提交物）
DEMO_CURATED=1 node record_video.js # 精剪静音版：22 镜头，1.4×，约 2:10
```

输出：`demo/out/zhigeng-demo.mp4`。脚本使用 `?video=1&focus=1` 的专注模式与页面内字幕；如需改文案/节奏，编辑 `record_video.js` 的 `scenes` 数组。

## 校验

- `zhigeng-demo.html` 不引用任何外部 URL / CDN / 字体。
- 双击打开即可；`?act=1&step=5` 可深链到某一幕某一步，`?role=verifier_a` 切换角色视角（`requester` / `contributor` / `verifier_a` / `handover`），`?overview=1` 打开总览，`?evidence=1` 直接打开证据抽屉。
- 演示数据来源 commit：`8308d89`。原始文件与评分口径见 [../evidence/benchmark-v1/](../evidence/benchmark-v1/)。
