# 英文图标 V23 回交 Claude

## 从这里继续

同机请直接在 `/Users/nate/sdgundam-zh-stray-period` 接手。交接时为 main，HEAD 3d486fb。先读 AGENTS.md、docs/EN.md，检查工作区。V23 已在未提交的 `data/en/icon_glyphs.json` 中，同目录无需套补丁。请保留其它改动，勿重置工作树。旧 EN-ICONS-HANDOFF.md 是最初的绘图任务，旧提案和 JSON 的 what 文案都早于定稿。

```sh
git status --short
git diff HEAD -- data/en/icon_glyphs.json
shasum -a 256 data/en/icon_glyphs.json
```

交接版 SHA-256 为 `92b3c18e175d17a615f722eb87ced5b62fc941e1b1cc8ff723ccb18331a41122`。如已变化请先比较后续修改。

## 定稿和证据

- [日英总览](/Users/nate/sdgundam/outputs/en-icon-brief/jp-en-all-v23.png) 和 [ID 描边修复前后](/Users/nate/sdgundam/outputs/en-icon-brief/id-v23.png) 是静态预览，灰底徽章用灰阶模拟。
- 23 个 glyphs、3 个 badges。保留原版 B，実为竖向黄枪，攻 A，命白十字准星，弾双弹。R1/R3、M1/M3 表示射击或格斗的单体和全体。間用红底白字 M 或 MAP。万定稿为上黄 R3、下红底 MAP，取代 DUAL。原版核对的 189 条两用记录均为 class=4 且 range 非零。
- 回避 E/EVA，待机 W/WT，防 D，他 S。蓝底 ID 下行 Atk、Def、SPC。内部 key 仍为 ID Spc。灰底 ATK、DEF、SPC。
- 与起始稿相比，调整了 src、pad、places 和绘制顺序，并新增整块 ID 徽章匹配。请保留完整 JSON 差异。重点留意万的 14×13 区域、命的右侧留白及 ID 的 pad [0,2]。V23 对比 V22，仅 421、474、496 的 ID 区域增加深棕描边，未改字形。无构建代码改动。

## 待 Claude 验证

1. 如需重画资源预览，在装好项目依赖的 Python 环境执行以下命令。总览为另外排版，脚本输出布局不同。
   ```sh
   python3 build/en/icon_preview.py --jp /Users/nate/sdgundam/rom.nds --muzai /Users/nate/Downloads/MZPXorig.ttf --out /tmp/en-icons-v23-check.png
   ```
2. 确认简中基底 ROM 与字体路径，按 docs/EN.md 的 Build 节执行 build/en/build_rom.py 和 build/en/check_rom.py 全部门槛，核对 en_images、work/en/layout.json 和 summary.json。仅图标变更无需重新导入译文。
3. 用 py-desmume、匹配的存档副本和本次英文 ROM 检查状态页、编成、战前选武器及 ID 面板。可参考 test/live/drive_id_page.py。截图检查 R3/MAP 上下边界、红 M 与格斗 M、准星与弹数旁的数字、k/f/C 右描边、灰底 SPC。无法覆盖的场景明确列出。
4. 分开报告静态预览、成品 ROM 回读、模拟器截图。交接时后两项尚未完成，未提交或推送。

## 换工作区时

仅在另一份干净的同基线检出中使用 `/Users/nate/sdgundam/outputs/en-icon-brief/icons-v23.patch`。先执行 git apply --check，再应用并核对上面的 SHA-256。补丁只含 JSON。
