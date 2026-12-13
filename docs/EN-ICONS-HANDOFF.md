# 交接：英文版像素图标（给 Codex）

## 任务

为《SD 高达 G 世纪 DS》（NDS）英文补丁画一组 **8–13 px 的像素图标**，替换游戏武器表、状态页、
战斗画面里的汉字小图标（実 攻 命 弾 射 近 単 全 間 回 待 防 他 万 避）。目标风格是 SRW64 字库里
那种一眼能认的 1 px 线描小符号。

现在 `data/en/icon_glyphs.json` 里已经有一套能用的提案（Claude 画的，偏粗糙）。你的工作是
**重画这套图标，让它好看、好认**，只交像素数据，不碰构建代码。

先读设计说明 **`docs/EN-ICONS.md`**：每个图标的框尺寸、含义、出现位置和颜色规则都在里面。
本文只讲怎么干活、改哪里、怎么交。

## 已定的决策（不要改）

- 実（实弹属性）= **小手枪**，枪口朝右。
- 間（间接武器）16px = **MAP 标记**（13×11，可以做成 SRW64 那样的红底胶囊加镂空字母）。
  8px 版只有 6 px 宽，放不下三个字母，做成和 MAP 呼应的小符号（现在是地图图钉）。
- B（光束属性）保留日文原图，不画；新图标要和它一样高（9 行）、视觉重量一样。
- 其余图标的“当前提案”都可以推翻，只要含义对、读得清。

## 环境

| 东西 | 路径 |
|---|---|
| 仓库（ZH 汉化分支，英文版在里面） | `/Users/nate/sdgundam-zh-stray-period` |
| 日文原版 ROM（只读） | `/Users/nate/sdgundam/rom.nds` |
| MuzaiPixel 字体（预览脚本需要） | `/Users/nate/Downloads/MZPXorig.ttf` |
| 参考图 | `/Users/nate/sdgundam/outputs/en-icon-brief/`（见下） |

Python 依赖是 `requirements.txt`（ndspy、pillow、numpy）。`.venv/` 已被 gitignore：

```bash
cd /Users/nate/sdgundam-zh-stray-period && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

如果不能联网装包，可以用现成的环境 `/private/tmp/claude-501/s/293021504495/scratchpad/v/bin/python`
（临时目录，重启后可能不在）。

## 改哪里

**只改 `data/en/icon_glyphs.json`**：

- `glyphs[].pict`：每个图标一组字符串，一行一个，从上到下。字符对应颜色：
  `.` 透明、`#` 淡黄主笔画、`+` 琥珀、`*` 橙、`r` 红、`w` 白。
  深棕描边会自动补在外面一圈，**不要画描边**。
- `badges[].pict`：编成页三个灰底小徽章（攻 / 防 / 他，框 12×8）。这里只用 `#`（白字压在灰面上，没有描边）。
- `全`、`単` 两个条目除了 `pict` 还有 `big`（用字体渲染的数字）。只要有 `pict` 就用 `pict`，`big` 可以不管，也可以删掉。

**不要动**：

- 每个条目的 `key`、`src`、`pad`、`places`，以及 `targets`、`captain`、`captions`。
  这些是图标在 ROM 资源里的坐标，改了构建会失败或者画到别处。
- `build/`、`utils/` 下的任何代码；仓库根目录的 `.nds` / `.sav` 文件。
- 不要提交（commit），不要推送（push）。交回后由 Claude 构建、跑 22 项门槛检查、
  在模拟器里截图确认，然后提交。

想试几套方案时，复制一份 JSON 到别处改，用 `--glyphs` 预览，不要动主文件：

```bash
cd /Users/nate/sdgundam-zh-stray-period && .venv/bin/python build/en/icon_preview.py --jp /Users/nate/sdgundam/rom.nds --muzai /Users/nate/Downloads/MZPXorig.ttf --out /tmp/icons.png
```

```bash
cd /Users/nate/sdgundam-zh-stray-period && .venv/bin/python build/en/icon_preview.py --jp /Users/nate/sdgundam/rom.nds --muzai /Users/nate/Downloads/MZPXorig.ttf --glyphs /tmp/alt.json --out /tmp/alt.png
```

预览图用游戏真实调色板，8 倍放大：

- 上半部分每个图标一格，左边日文原图，右边你的图（已经清框、补好描边，和进 ROM 的结果一样）。
- 下半部分是状态页图标表（496.bin）的前后对比，能看到图标并排时的效果。

画得超出框，或者用了未知的颜色字母，脚本会报错并给出图标名，例如 `実: English 6x5 does not fit 5x11`。

## 同图条目

下面几组是同一个图标在不同资源里的副本，要画成一样的：

- `他` 和 `他 (b)`
- `万 (16px)`（11×10）和 `万 (16px b)`（11×11，可以多一行）
- `回 (16px)` 和 `避 (16px)`

8px 的 `回` 和 `待` 是对应 16px 版本的小号，造型要呼应。

## 设计要点（摘要，细则见 EN-ICONS.md）

- 线宽以 1 px 为主。两个部件之间至少空 1 px，不然描边会把它们粘在一起。
- 框内可以贴边画满，描边画在框外。比框小时会自动居中。
- 武器行是 `[実/B] 名字 [攻]威力 [命]命中 [弾]弹数 [射/近][単/全]`。
  图标挨着白色数字，要和数字一眼区分开，尤其是 単 = 1、全 = 3 这两个。
  可以不用数字，换别的“单体 / 全体”符号。
- 射（射击）和近（格斗）并排在単/全左边，读起来是“射击·单体”“格斗·全体”。
- 実（手枪）和弾（弹药）不要像；命（命中）和射（射击）不要像。

## 参考图

在 `/Users/nate/sdgundam/outputs/en-icon-brief/`：

- `ref/srw64-*.png`：SRW64 原版字库的武器标记（8 倍放大）。
  - 格闘：拳头。
  - 射撃：准星。
  - P、B：圆圈字母。
  - MAP：13×10 红底胶囊。
- `ref/ingame-status-page.png`：当前提案在游戏状态页里的截图。
- `current-proposal.png`：当前提案的预览图。

SRW64 的图**只作风格参考**：看它的尺度、线条和“一个图形说一件事”的思路，**不要逐像素照抄**（版权）。

## 交回什么

1. 改好的 `data/en/icon_glyphs.json`（工作区里未提交的改动即可）。
2. 最终预览图，例如 `outputs/en-icon-brief/codex-v1.png`；有备选方案的话另外附图。
3. 一段简短说明：每个图标画的是什么；哪些地方你觉得框太小、需要调整尺寸或位置
   （调尺寸要改 `src`/`pad`，那一步由 Claude 做）。

## 自检清单

- [ ] 预览脚本跑通，没有报错。
- [ ] 20 个 `glyphs` 条目和 3 个 `badges` 都画了，同图条目一致。
- [ ] 8px 图标高度不超过 9 行，和 B 一样高。
- [ ] 状态页前后对比里，一行图标并排时每个都认得出，不会和数字或旁边的图标混淆。
- [ ] `git status` 只显示 `data/en/icon_glyphs.json` 有改动（另外加上你的预览图）。
