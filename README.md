# 妍 · 单文件 WebGL2 互动角色 artifact（character study）

> **线上地址**：https://yan-character-study.vercel.app/
> **产物**：`character-study.html`（1.05 MB / 1,100,212 字节，单文件，无外部请求；`dist/index.html` 与其逐字节一致）
> 本页是真正的单文件 WebGL2 互动角色 artifact（**无 Live2D / 无 moc3 / 无 Cubism**），由妍的生成管线产出。

---

## 1. 这是什么

按 Sumus 真实生成产物的架构，用**自己的代码、自己的角色素材**重做的一套「单文件 WebGL2 Live2D-style 角色」：

- 1 个 HTML 文件内联 **1 个 WebGL2 程序**（顶点 + 片元 shader）
- 4 张 1024×1536 整身服装图（WebP base64）
- 6 张特征贴图（eyes / white / closed / smile / lips / flow，PNG base64）
- 一个中文 UI：换装、眨眼/wink、微笑、动作、yaw 滑块、缩放/平移/线框/重置、浅/深色、手机适配

角色是**妍**：墨绿双丸子头 + 橙色蝴蝶结 + 橙色连帽衫（原版立绘），另有 3 套对齐的换装：
女仆装 / 星月睡衣 / 水手服。

## 2. 架构（与 Sumus 产物的对应关系）

| 模块 | Sumus 角色 artifact | 本产物（妍） |
|---|---|---|
| 打包 | 单 HTML，内联 shader + base64 图 + UI | 同架构；4 套服装 WebP + 6 特征图 base64（总计 1.05 MB） |
| rig 数据 | `title/outfits/face/neck/size/views/textures.front/flowRange` + 6 特征图 | 同字段；`face:[346,338,318,186]`、`neck:[515,560]`、`size:[1024,1536]`、`views:1`、`flowRange:[0.0456,0.3971]` |
| 网格 | 64×96 四边形 = 65×97 顶点，`gl_VertexID` 在顶点 shader 里算 uv | 同网格与思路（自己重写），三角形 + 线框两套索引 |
| 顶点形变 | 颈枢轴 turn/tilt/breath；双链 6 节点头发弹簧 120Hz | 同思路、自写 `HairChain` 类：k=96-7i、阻尼 6.2、风力 + 怠速飘动 → `flow.r` 加权位移，夹紧 ±0.05 uv |
| eyes 贴图 | RGB：R=虹膜可位移区，G=眼区覆盖，B=闭眼覆盖 | 同语义；虹膜/眼白/闭眼区由立绘自动分割 + 人工校核 |
| 换装 | 1.5s 波浪扫光从下往上 `mix(base,next,wipeW)` + 发光带 + 余辉；过渡自动闭眼；中途点击排队 | 同体验、自写 `makeWardrobe()`：edge 1620→-100px，半宽 24px，光带+余辉，`aria-pressed`，队列 |
| 眨眼/表情 | 随机眨眼 2–5s（0.24s）、wink 单眼 0.48s、smile 贴图按 lips 遮罩混合 | 同参数；另加闭眼睫毛弧线重绘（上睫毛线 + 外侧小睫毛）、张嘴微笑（口腔+舌头+描边） |
| 眼神 | gaze 错位采样虹膜（R 通道）+ 眼白打底 | 同；`shift = gaze*(0.026,0.017)` 脸归一化坐标，ink 从当前身体贴图取 |
| 交互 | 鼠标 gaze/turn/tilt 阻尼、拖动转头、滚轮缩放、动作（点头/歪头/微风）、yaw 滑块、mesh、重置 | 同 + 拖动模式切换（转头/平移）、双指捏合缩放平移、主题切换、可暂停调试钩子 |
| 材质 | 皮肤/配饰为各自角色 | 妍：墨绿发、琥珀眼、橙色连帽衫；换装图保留同一脸/姿势/构图 |

**Shader 要点（`src/template.html`）**
- 顶点：`p += uTurn*head*(0.55+0.45*core)*vec2(0.046,0.024)`、`p += vec2(-d.y,d.x)*uTilt*head`、呼吸 `p.y -= uBreath*0.0045*torso`、发丝 `drift = mix(chainL(y),chainR(y),smoothstep(.42,.58,x)) * flow.r * uSway`。
- 片元：脸区 `f=(uv-uFace.xy)/uFace.zw`；`eye = mix(white(f), ink(f - gaze*amp), eyes(f - gaze*amp).r)`；`mix(c, closed, eyes.b*lid)`；`mix(c, smile, lips.r * smileMix)`；扫光 `revealed = smoothstep(edge-24, edge+24, y)` + 高斯光带 + 余辉；`uWire` 输出线框色。

## 3. 目录结构

```
sumus-style-artifact/
├── character-study.html      ← 交付单文件（1.05 MB）
├── dist/index.html           ← Vercel 部署目录（= character-study.html 的拷贝）
├── README.md
├── assets/
│   ├── body/{hoodie,maid,pajama,school}.webp   4 套对齐整身图（各 123–142 KB）
│   ├── face/{eyes,white,closed,smile,lips}.png 脸区特征贴图（318×186）
│   ├── flow.png                                 发丝权重图（384×576 灰度）
│   └── meta.json                                face/neck/flowRange
├── src/template.html         ← 页面源码（shader + JS + CSS，含 __RIG_JSON__ 占位符）
├── tools/
│   ├── build_assets.py       ← 服装压缩 + 特征图制作 + 调试合成图
│   ├── build_html.py         ← 内联 base64 → character-study.html
│   └── verify.mjs            ← Playwright/SwiftShader 自动化验证 + 截图
└── docs/
    ├── preview-*.png, stage-*.png               验证截图
    ├── verify-report.json                       验证报告
    └── _debug_face.png / _debug_flow.png        特征图调试合成
```

## 4. 素材来源

- **主角立绘**：`../live2d-yan/input/yan_fullbody.png`（1024×1536 RGBA，橙色连帽衫）
- **换装变体（复用已有）**：`../sumus-live2d-clone/pipeline/clean/yan-{maid,pajama,school}.png`（1024×1536 RGBA，同一角色/姿态/构图，轮廓 IoU 0.88–0.95，脸区 RGB 均值差 ~6–8）
  → 本次**未新生成图片**（0 次 gen-image 调用）。
- **特征图制作**（`tools/build_assets.py`，PIL + numpy + OpenCV，程序化）：
  - `eyes.png` RGB：R=虹膜（颜色分割+闭运算+填洞+膨胀 1px，软边），G=眼区（眼白+虹膜连通域），B=闭眼覆盖区（圆角矩形眼区 ∪ 减去发丝保护后的软遮罩）。
  - `white.png`：虹膜区用眼白竖向渐变（上略暗 238,228,218 → 下 254,248,239）替换，静止时与原图一致。
  - `closed.png`：归一化卷积求皮肤场（σ=16px）填平眼区（保护发丝/眉毛），再 4× 超采样绘制闭眼睫毛弧线（左：内(476,416)→外(378,411)；右：内(558,415)→外(651,413)）+ 外侧两根小睫毛。
  - `smile.png` + `lips.png`：嘴角 (481,465)–(553,465) 的张嘴微笑（上/下贝塞尔轮廓、口腔深红、舌头粉色、描边），`lips` 为嘴区椭圆软遮罩（σ=4.5px）。
  - `flow.png`：发色/发饰掩码，侧发权重 smoothstep(110→555px)，刘海权重 smoothstep(110→385px)×0.45，中间按 x 平滑过渡，最后 σ=5px 高斯模糊。
- 角色「妍」及服装图为此前项目中已生成的原创素材；**未使用 Sumus 的任何图片、品牌、文案或代码文本**（shader/JS/CSS 全部重写）。

## 5. 如何重建

环境：`python` 需 PIL、numpy、opencv（用 `../live2d-yan/.venv/bin/python`）；Node 20+；Playwright core 在 `/tmp/pwtest`。

```bash
cd /root/.pots/bots/xiaoguo/workspace/sumus-style-artifact
PY=../live2d-yan/.venv/bin/python
$PY tools/build_assets.py     # 生成 assets/（服装 WebP、6 特征贴图、meta.json、docs/_debug_*.png）
$PY tools/build_html.py       # 生成 character-study.html
export PATH=/root/.pots/node/bin:$PATH
node tools/verify.mjs         # 本地起 http 服务 + 无头 Chromium 验证，输出 docs/verify-report.json 与截图
node tools/verify.mjs https://yan-character-study.vercel.app/   # 或验证线上

# 部署
mkdir -p dist && cp character-study.html dist/index.html
set -a; . /root/.pots/secrets/vercel-pots.env; set +a
(cd dist && vercel deploy . --project yan-character-study --create-if-missing --yes --prod --token "$VERCEL_TOKEN")
```

依赖的源文件：`../live2d-yan/input/yan_fullbody.png`、`../sumus-live2d-clone/pipeline/clean/yan-{maid,pajama,school}.png`（若移动工作区需同步改 `tools/build_assets.py` 顶部路径）。

## 6. 交互说明

| 操作 | 效果 |
|---|---|
| 鼠标在画布上移动 | 眼神跟随（虹膜错位采样）+ 轻微转头（gaze 阻尼 k=10，head 阻尼 k=5） |
| 画布上按住拖动（默认「转头」模式） | 大幅转头/点头 + 歪头 + 发丝弹簧惯性 |
| 右侧「拖动：平移」 | 拖动画布平移视角（带边界限制） |
| 滚轮 / ＋－ 按钮 / 双指捏合 | 以光标/双指中心为锚点缩放 0.6×–4× |
| 服装 4 按钮 | 1.5s 扫光换装，过渡时自动闭眼；过渡中再点会排队执行最后一次 |
| 😉 眨眼 / 😊 微笑 | 单眼 wink（0.48s）；微笑开关（`lips` mask 混合 `smile` 贴图） |
| 点头 / 歪头 / 微风 | 动作动画（1.6s / 2.2s / 5s，微风驱动发丝弹簧 + 风力） |
| 转头 yaw 滑块 | 手动左右转头（-100…100）；未手动时同步显示鼠标转头值 |
| 发丝摆动滑块 | 发丝弹簧强度 0–100%（默认 75%） |
| 线框 | 叠加显示变形后的 65×97 网格线框（随转头/发丝实时形变） |
| 🌙/☀️ | 浅色/深色主题（localStorage 记忆，失败则忽略） |
| ↺ 重置全部 | 复位服装、缩放、平移、表情、动作、滑块、线框、拖动模式 |
| 说明 | 打开架构说明弹窗 |

## 7. 验证

`tools/verify.mjs`（无头 Chromium + SwiftShader，1440×900 与 390×844 dpr2；**最终一轮直接验证线上 URL** `https://yan-character-study.vercel.app/`，31 项检查全部 PASS，报告见 `docs/verify-report.json`）：

- 无控制台错误 / 无页面异常 / 无外部网络请求（仅文档本身 1 个请求，所有贴图为 data URI；页面内联 SVG favicon，无 404）
- canvas 非透明像素：桌面 131411 px（19.4%，bbox 218,62–623,754）；缩放后 225704 px（33.3%）；移动端 219728 px（29%，bbox 101,80–626,975）
- 换装：点击女仆装后冻结在扫光中段（edge≈902–1042，glow=1，双眼闭合 blink=[1,1]），`aria-pressed` 正确；中途点水手服进入队列（queued=3），结束后 outfit=3
- 表情：wink 左眼 0.933 / 右眼 0；自然眨眼双眼 [1,1]；smile=0.957 且 `aria-pressed=true`
- 动作：点头 turn.y=0.165；歪头 tilt=0.052；微风发丝最大位移 >10px（实测约 11px，取决于初相位）
- 转头：yaw=70 → turn.x≈0.63、tilt≈-0.026；拖动转头 turn=(0.551,-0.068)、tilt≈-0.023；拖动平移 pan=(90,50)
- 视角：按钮缩放 zoom=1.488、滚轮缩放 1.716、mesh 开关、重置回初始态
- 主题切换（浅→深→浅）、说明弹窗、移动端 390px 无横向溢出（scrollWidth=390，交互后仍为 390）

> 注：无头软件渲染（SwiftShader）约 10 fps，验证脚本因此基于模拟时间状态等待、并用 `window.__yan.pause(true)` 冻结画面截图；真实 GPU 浏览器 60 fps 下 1.5s 换装等时长按真实时间进行。

截图清单见 `docs/`（共 23 张，均由线上页面验证脚本产出）：`preview-desktop.png`、`preview-wipe.png`、`preview-smile.png`、`preview-wink.png`、`preview-blink.png`、`preview-breeze.png`、`preview-mesh.png`、`preview-dark.png`、`preview-mobile.png`、`preview-mobile-wipe.png`、`preview-gaze.png`、`preview-about.png`，以及对应的 `stage-*.png` 舞台特写；特征图调试图 `_debug_face.png`、`_debug_flow.png`、`_debug_masks.png`。
预览重点图：`docs/preview-desktop.png`、`docs/preview-wipe.png`（换装扫光中段+闭眼）、`docs/preview-smile.png`、`docs/preview-mobile.png`、`docs/preview-dark.png`。

## 8. 边界与已知限制

- **只做了正面视角（views=1）**：没有 Sumus 的多角度 turntable（侧面/背面切换）——妍只有一套正面立绘+3 套正面换装。
- **头发不是独立图层**：发丝位移通过 `flow` 权重图作用在整身贴图的顶点上（与 Sumus 同思路），大角度转头时发丝与脸部的遮挡关系不会重建（无分区/深度）。
- **转头是 2.5D 网格形变**，不是真正的 3D 转动：yaw 越大脸部横向拉伸越明显；yaw 滑块限制在 ±100%（约 ±0.05 uv 位移）。
- **表情贴图为 2D 贴图替换**：闭眼/微笑由脚本程序化绘制（非 AI 重绘），在 1:1 分辨率下清晰自然，极端放大（>3×）会看到贴图分辨率上限（特征图 318×186）。
- **眨眼随机**（2–5s）在页面切到后台时由浏览器暂停 rAF 而暂停，属浏览器行为。
- 特征图基于橙色连帽衫原图生成，其他 3 套服装的脸区直接复用（各服装脸区与基准存在约 6–8 级 RGB 的 AI 重绘微差，肉眼不可辨）。
- 无声音、无 Live2D 口型同步、无 LipSync/TTS；无后端，纯静态。
