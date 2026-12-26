> 本页是 v2.0 之前的仓库首页（v1.1–v1.6 简体中文版的说明与构建细节），原样保留备查。当前说明见 [README](../README.zh-Hans.md)。

<div align="center">

# SD高达 G世代 DS · 简体中文汉化构建工程

**SD Gundam G Generation DS**（任天堂 DS，日版）完整独立汉化构建系统<br>
一条命令，把日版卡带镜像转换为完整汉化 ROM。

**本地测试版 · v1.6 + EV / TEAM 补译 + TWiLight 常驻区修复候选（2026-10-03）**<br>
补齐 9 处 EV 遗漏，以及特殊 TEAM 攻击 43 条有内容记录（34 组不同台词）；保留 6 条纯省略号记录，并统一两处正文人名。<br>
简报／帮助／关卡标题库迁入退役字库常驻区，移除冲突的高地址自动加载；实际 TWiLight 硬件验收待完成。<br>
<sub>汉化 ROM sha1 <code>7091319a1e50c3ec1403cc923794ce54fcc1180f</code>（30,211,944 字节）</sub>

</div>

<table>
  <tr>
    <td align="center" width="33%">
      <img src="../figs/unit-screen.png" width="250" alt="机体 / 单位界面汉化"><br>
      <sub><b>机体 / 单位界面</b><br>机体名 · 武器 · 特殊防御 · 特殊能力</sub>
    </td>
    <td align="center" width="33%">
      <img src="../figs/battle.png" width="250" alt="战斗界面汉化"><br>
      <sub><b>战斗界面</b><br>武器 · 指令 · 驾驶员信息</sub>
    </td>
    <td align="center" width="33%">
      <img src="../figs/story-dialogue.png" width="250" alt="剧情关卡对话汉化"><br>
      <sub><b>剧情关卡</b><br>过场对话 · 剧情旁白</sub>
    </td>
  </tr>
</table>

> 机体、武器、驾驶员、战斗、剧情、图鉴与界面——**全流程汉化**，构建结果按哈希逐项校验、可复现。

## v1.6 更新（最新）

v1.6 把**界面汉化收了尾**：此前只在文本层汉化的部分，这一版连**图块画面**一起补齐——
标题页、附加菜单、BackStage 全层级、系统设置、战斗中的 START 菜单、章节标题、存读档
界面、战场上的势力与地形标记，以及图鉴标题与 EV 回顾。这些不是字符串而是**图形**，
因此全部在原版 NitroFS 文件与 ARM9 既有压缩块里就地重绘重排：**不新增 ROM 资源、不扩大
原文件**，共享图块按原容量做写时复制与去重。另修掉四处显示问题，其中一处会把战斗直接
打卡死（详见 [v1.6 发布说明](https://github.com/cnut1648/sd-gundam-g-generation-ds/releases/tag/v1.6)）。

### 标题页 · 附加菜单 · BackStage 全层级

<table>
  <tr>
    <td align="center" width="50%">
      <img src="../figs/v1.6-title-menu.png" alt="标题页与附加菜单汉化对比"><br>
      <sub><b>标题 / New Game+ / 附加菜单</b> · <code>按START键！</code>、<code>开始</code>/<code>继续</code>、<code>普通模式</code>/<code>特殊模式</code>、<code>资料</code>/<code>角色</code>/<code>机体</code>/<code>EV回顾</code>/<code>声音</code>（左为 v1.5，右为 v1.6）</sub>
    </td>
    <td align="center" width="50%">
      <img src="../figs/v1.6-backstage.png" alt="BackStage 场景菜单汉化对比"><br>
      <sub><b>BackStage 四个根标签及全部子菜单</b> · <code>作战</code>/<code>编成</code>/<code>MS开发</code>/<code>系统</code>，连同各级说明文字（左为 v1.5，右为 v1.6）</sub>
    </td>
  </tr>
</table>

### 系统设置 · 战斗中 START 菜单

<table>
  <tr>
    <td align="center" width="60%">
      <img src="../figs/v1.6-settings.png" alt="系统设置页日版与汉化对比"><br>
      <sub><b>系统 · 设置</b> · 七个设置项与全部取值（<code>快</code>/<code>慢</code>、<code>开</code>/<code>关</code>、<code>个别</code>/<code>近战</code>/<code>射击</code>、<code>确定</code>）；首周目/二周目的显示条件保持原版判定</sub>
    </td>
    <td align="center" width="40%">
      <img src="../figs/v1.6-turn-end.png" alt="战斗中 START 菜单回合确认"><br>
      <sub><b>战斗 START 菜单</b> · <code>回合结束</code>/<code>保存</code>/<code>读取</code>/<code>设置</code>，以及 <code>结束回合？</code> 与 <code>是</code>/<code>否</code> 的焦点态</sub>
    </td>
  </tr>
</table>

### 章节标题 · 战场 HUD

101 条关卡记录的**两条**标题路径全部汉化（章节卡片、存档列表 / 战斗下屏，共 356 条、
404 个指针位）。标题用到的新字形没有扩容字库：9 个只在图鉴传记里出现的字先挪进日文区
空格，腾出来的中文格才安置下全部标题字形。

<table>
  <tr>
    <td align="center" width="33%">
      <img src="../figs/v1.6-chapter-card.png" width="250" alt="章节卡片"><br>
      <sub><b>章节卡片</b><br><code>章节 00 桑吉巴尔级追击</code></sub>
    </td>
    <td align="center" width="33%">
      <img src="../figs/v1.6-chapter-advance.png" width="250" alt="作战 · 进击"><br>
      <sub><b>作战 · 进击</b><br><code>进入下一章节</code> · 特殊编号（21A/SP/X…）沿用原版紧凑字形</sub>
    </td>
    <td align="center" width="33%">
      <img src="../figs/v1.6-battle-hud.png" width="250" alt="战斗下屏标题栏与地形栏"><br>
      <sub><b>战斗下屏</b><br>章节标题栏 · 势力表 <code>战舰/自军/友军/敌军</code> · 地形栏 <code>回避/万/泛/宇/空/地/水</code></sub>
    </td>
  </tr>
</table>

### 图鉴标题与 EV 回顾

<div align="center">
  <img src="../figs/v1.6-gallery.png" width="620" alt="图鉴：EV 回顾列表、人物与机体图鉴"><br>
  <sub><b>EV 回顾 54 条 · 人物图鉴 274 条 · 机体图鉴 239 条</b>（名称与登场作品名）——
  这六个资源的元数据存的是相对偏移，字符串不能单独替换，故成对确定性重建并逐条回读校验；
  EV 回放脚本尾部文本一并补齐，事件文本 1,267 → <b>1,297</b> 条</sub>
</div>

### 修复

<table>
  <tr>
    <td align="center" width="50%">
      <img src="../figs/v1.6-id-detail.png" width="250" alt="战斗内 ID 指令详情不再被裁切"><br>
      <sub><b>战斗内 ID 指令详情不再裁切</b>（#27）<br>面板一行只画得下 20 格，22 个超宽模板（44 条记录）重新断行，<code>反应+40、装甲+4</code> 完整可见</sub>
    </td>
    <td align="center" width="50%">
      <img src="../figs/v1.6-carrier-frames.png" width="250" alt="永恒号六格配属栏边框"><br>
      <sub><b>永恒号六格配属栏边框</b>（PR #32）<br>搭载数提到 6 后，第四母舰栏仍按原版两格布局画，第 3～6 格缺背景与边框，现补齐</sub>
    </td>
  </tr>
</table>

此外：修复**强夺高达交战卡死**（#29、#31）——第一武器名 108px 超出交战确认画面 96px 的
行宽，越界写进隔壁战斗图形显存打坏后续战斗数据；现改名并给该绘制区加运行时行宽裁剪
（当前武器 96px、当前 ID 64px）。以及 **EV 鉴赏列表首字缺笔**、**章节标题字形槽位冲突**
（本轮自引回归，「逅」曾占用「目」的槽位）。静态门禁由 48 项增至 **57 项**。

> ⚠️ **已知问题**：在 nds-bootstrap ≥ v2.3.0（TWiLight Menu++ ≥ v27.12.3）上，简报文本库与
> loader 的 NitroFS FNT/FAT 缓存重叠，可能 Data Abort（[#26](https://github.com/cnut1648/sd-gundam-g-generation-ds/issues/26)，尚未修复）。
> 受影响的玩家可暂用 TWiLight Menu++ v27.12.2 或模拟器。

## v1.2 更新

v1.2 在 v1.1「全文本审校」的基础上更进一步，两条主线：

* **全角色/机体条目重译 + 提取器优先的数据重构** —— 以游戏本体反解出的
  **日文原文为唯一基准**，对全部 **483 个角色与机体条目** 逐条重译并交叉校对
  （经暂存 → 校验 → 落地的工具链应用）；译文按「提取器优先」重新映射进
  `data/zh`，使构建数据与游戏内数组一一对应。配套完成 **解码器全量审校**：
  补全 renderB 界面字体身份表（578 槽位）、对 1068 个在用图集槽位做逐槽身份
  核对，令 `data/jp` 全文零残留乱码。
* **`攻略.html` 以游戏内数据全面重构** —— 见下节，攻略不再只是路线/开发树，
  而是把游戏本体的**剧情对话、作战简报、角色台词与 ID 效果、机体武器与特殊
  能力、图鉴传记**逐字反解收录，**不玩游戏也能通读全部剧情与数据**。

### `攻略.html`：不玩游戏也能读完全部内容

`build/build_guide.py` 从**游戏 ROM 本体**直接反解，并按游戏的两套字体渲染
管线（12×12 图集 renderA / 8×16 界面字体 renderB）**逐字素还原**——日文原文
与中文实机渲染并列。v1.2 把这些内容织入 `攻略.html` 的对应页签，覆盖游戏的
全部叙事与数值，读者无需启动游戏即可通读：

**每一关卡** —— 追加**剧情对话**（按游戏内演出顺序、含说话人）与**作战简报**：

<table>
  <tr>
    <td align="center" width="50%">
      <img src="../figs/guide-stage-briefing.png" alt="攻略：关卡剧情补充 + 作战简报"><br>
      <sub><b>剧情 / 补充 · 作战简报</b> · 每关的简报正文（作戦内容）逐段还原</sub>
    </td>
    <td align="center" width="50%">
      <img src="../figs/guide-stage-dialogue.png" alt="攻略：关卡剧情对话（含说话人）"><br>
      <sub><b>剧情对话</b> · 按游戏内演出顺序、含说话人（如「相遇的宇宙」220 段）</sub>
    </td>
  </tr>
</table>

**每一角色 / 每一机体** —— 角色的**名台词 · ID 指令与效果**、机体的**武器 ·
特殊能力 / 防御**，中文文本与实机中文位图并列（悬停可比日文位图）：

<table>
  <tr>
    <td align="center" width="50%">
      <img src="../figs/guide-character-id.png" alt="攻略：角色 ID 指令 · 效果 · 名台词"><br>
      <sub><b>角色 · ID/名台词</b> · 指令名 · 效果名 · 效果说明 · 名台词</sub>
    </td>
    <td align="center" width="50%">
      <img src="../figs/guide-unit-weapons.png" alt="攻略：机体武器 · 特殊能力 / 防御"><br>
      <sub><b>机体 · 武器/效果</b> · 各武器名 · 特殊能力 · 特殊防御</sub>
    </td>
  </tr>
</table>

## v1.1 更新

* **全文本审校** —— 对话、战斗喊话、ID 技能名与名台词、机体/武器/人物名、
  图鉴全面复核：名台词恢复社区通行完整台词，清除截断式技能名与残留假名，
  译名按大陆主流用法统一 40 余项（布莱特、格雷米、杜加奇、克莱因、捷多、
  亚洲尊者、零式系统、D·特里埃尔 等）。
* **字库重制与补全** —— 12×12 中文字库由 **zpix（最像素）** 全面更换为
  **文泉驿点阵宋体（WenQuanYi Bitmap Song，WQY）**（两者均为开源字体），
  并新增 60+ 简体字形（桥、楼、渣、滓、榴、薙、爵、畅、嫣、飙、β 等），
  全部文本零改写措辞直译落地；修复名牌/武器页的字形错乱
  （多佛炮、光束薙刀、加里波第β 等）。
* **UI 渲染对齐** —— ID/机体/武器页面的中文字形基线与日版逐像素对齐
  （下移 3px），指挥/NT 等级数字与文字同基线，不再浮字或下沉。

<table>
  <tr>
    <td align="center" width="33%">
      <img src="../figs/v1.1-dialogue.png" width="250" alt="v1.1 新字库：剧情对话"><br>
      <sub><b>剧情对话</b><br>关卡过场对话（WQY 新字库）</sub>
    </td>
    <td align="center" width="33%">
      <img src="../figs/v1.1-id-page.png" width="250" alt="v1.1 新字库：ID指令页面"><br>
      <sub><b>ID指令页面</b><br>指令名 · 使用条件 · 效果</sub>
    </td>
    <td align="center" width="33%">
      <img src="../figs/v1.1-quote.png" width="250" alt="v1.1 新字库：必杀技名台词"><br>
      <sub><b>必杀技名台词</b><br>战斗过场 · 驾驶员名台词</sub>
    </td>
  </tr>
</table>

## 目录结构

```
.
├── 0098 - SD Gundam G Generation DS (Japan).nds   # 日版原始 ROM（输入）
├── sd-gundam-g-generation-zh.nds                  # 汉化 ROM（构建输出）
├── build/          # 构建入口（build.py）、游戏数据提取器（extract_data_from_game.py）
├── data/           # data/jp = 提取的日文原文（机器生成）；data/zh = 汉化映射（人工维护）
│                   # 另含字库（charmap/font）、代码补丁、manifest
├── utils/          # 辅助库（extract/ 提取包、文本编解码、关卡构建、arm9 布局、ROM 读写）
├── test/           # 完整测试套件：静态门禁、模拟器实机、截图、VLM 判图
├── docs/           # 文档：构建指南、数据格式、地址表、经验教训
├── figs/           # README 用截图
└── 攻略.html       # 交互式流程攻略（浏览器打开；隐藏要素/加入条件/开发树）
```

## 快速开始

```bash
# 首次准备
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 构建（输入日版 ROM，输出汉化 ROM）
.venv/bin/python build/build.py "0098 - SD Gundam G Generation DS (Japan).nds" sd-gundam-g-generation-zh.nds
```

本地 EV／TEAM 补译及 TWiLight 内存冲突修复候选的预期输出（尚未实机验收）：

```
[build] final ROM sha1 7091319a1e50c3ec1403cc923794ce54fcc1180f  (MATCHES the shipped translation)
[build] wrote sd-gundam-g-generation-zh.nds  (30,176,616 bytes)
```

追加 `--pad32m 路径` 可同时输出补齐到 32 MiB 的镜像（部分烧录卡要求 2 的幂
大小；sha1 `4982adee0c06c364954ddb23b18ffb0b78e7444e`）。

输入必须是 sha1 为 `12443b91297a57bcd2ace8da989c26ae635a79fd`（33,554,432
字节）的日版卡带镜像——构建会校验它以及 `data/manifest.json` 中记录的每个
中间组件哈希，输入错误或数据损坏都会立刻报错，绝不静默通过。

## 与原版游戏的差异（除汉化外）

在完整汉化之外，本版本相比日版原作有以下 **游戏性改动**（第 4 项为原版 bug 修正，第 5～12 项为 QoL，金手指默认全部关闭）：

1. **SP 关卡解锁条件放宽** —— 通关 24 关（24a/24b）之后进入 SP 系列关卡
   （以及后续各 SP 分支）的条件，由原版的 3～4 次索敌（自由战斗）降低为
   **只需 1 次索敌**（全部 7 处解锁判定统一修改）。
2. **永恒号搭载数提升** —— 战舰「永恒号」的搭载量由原版的 2 机改为标准的
   **6 机**（见下图「编成 · 配属」界面，每艘战舰满载 6 机）。注意该数值为
   默认规格：已入手永恒号的旧存档沿用存档内既有的编组槽位，新入手的才按
   6 机计。
   四艘战舰全部满载时共 28 机，比原版上限多：「作战 → 索敌／进击」确认画面的第 28 个
   机体图标会盖住提示文字的第一个图块（「进入下一章节」的「进」缺左上角，v2.1 及以前），
   现把文字的起始图块后移一格（0x0204AD94：0x1F5 → 0x1F6）。
3. **倒X（ターンX）获得移除等级门槛** —— 第三路线 10SP：先击坠月光蝶形态
   的金卡拉姆使「倒X」变回普通形态，再由 8 名合资格驾驶员（特列斯／杰克斯／
   ゼロ／瑟蕾因／捷利特／松永／莱汀／西玛）之一、不组队击坠普通形态即可
   获得「倒X」。原版额外要求该驾驶员 **等级 30 以上**，本版本移除此门槛——
   **任意等级** 击坠即可获得（8 人共用同一段获取判定，改动一处即对全部
   8 人生效）。
4. **原版 bug 修正** ——
   - 补修（修理）数量不能再加到付不起，补给点数不再变成负数；
   - 处分不再卖掉别动队里的机体；
   - 索敌敌人等级不再回绕成 50 级；
   - 特别演习重打后，客串驾驶员正常复位；
   - 部件库存已满 99 时拒绝分解；
   - 20A 关阵营转换不再形成敌我混编格（原版会导致收舰时冻结）。
   - 读档时清除格纳库里编号超出机体表的机体（这种存档原版一进基地就会崩溃）。
   - 通关最终话后卡缪、捷利特不再退回较弱的版本。
   - 关卡脚本和过关结算表里的笔误（`data/zh/stages/*.json` 中 `kind: "gameplay"` 的条目，每条写明依据）：
     - 10SP 倒X 由特列斯反击击坠时没有剧情、倒X 和新角色；15A 亚赞主动攻击卡缪时不触发觉醒；
       06SP 凯反击击坠基连时没有专属对话和经验；24B 多蒙被攻击时不进入明镜止水；
     - 01、10A、12B、13B、14A、15B、18B 共十一段对话只在其中一方先攻时触发，现在哪方先攻都行；
     - 13A 过关后练过的特里埃尔离队、换成一个新的特里埃尔；21A、22A、24A 等十三关过关后，被零说服的蕾拉离开编队；
       06SP 过关后夏尼和松永不在任何舰上；11B 过关后被蕾拉说服的零退回说服前的版本，下一关才恢复；
   - 10SP 杰克斯的事件战斗指定了陶拉斯没有的第二武器，会播放错误的动画数据或死机；
   - 驾驶员技能「间接攻击命中率 +15%」原本不起作用；
   - 间接攻击击沉载有机体的战舰后，敌我两队可能站在同一格；
   - 捕获率 10% 显示成 0%。

   v2.2 及以前的汉化版自身的错误（不是原版 bug）：第 05 话开场少 8 个敌人。关卡文件的一条
   小队记录（`15 79 7A 00 00`）被当成一句台词翻译了，现已恢复日版数据。
5. **一周目即可关闭我军战斗动画** —— 原版「设置」的「显示我军战斗动画」要
   通关后才出现，且读档时会被强制改回「开」。本版本始终显示该行，读档也保留
   玩家的选择。
6. **金手指**（「设置」画面按 **SELECT** 打开，基地与地图 START 菜单的
   「设置」都可以；画面左下角有提示。共三页，**L／R 翻页**；上下选择，方向键
   左右／A 改值，B 或 SELECT 返回）。第 1 页「金手指」：
   - 补给点保持最大（999999）；全部部件 99 件；
   - 我方 SP 不减（地图上我方驾驶员 SP 保持 99）；我方无限行动（行动后不变为
     已行动，回合需从 START 菜单结束）；
   - 经验值倍率、补给点收入倍率（1／2／3／5 倍；经验只乘我方，含过关基础经验，
     事件经验不乘；收入指过关补给点）；
   - 捕获必定成功（捕获率为 0 的情况仍失败）；
   - GP02核弹可用：原作的「原子火箭筒」数据齐全，但武器表 +04 的停用标志让
     `Unit_CanUseWeapon` 始终拒绝它，也没有攻击动画记录（强行发射会死机）。打开后我方
     GP02（机体 19～21）可以用「间接」指令发射，敌方仍不能。发射用剧情
     「所罗门的噩梦」的画面（精灵 332.bin，左右镜像；驾驶员是卡多时加大头像 330.bin，其他人
     没有），命中借用迪比尼达多的核导弹（`data/zh/files/system/21e.json`，代码
     `data/patches/qol/nuke.c`、`nuke_fx.c`，设置字节 0x0227E2D4）。

   第 2 页「隐藏要素」：
   - EV／资料全开（EV 回顾、人物资料、机体资料全部可看，与 GBA 联动同效，
     不改动已看记录，关掉即恢复）；
   - SP 模式：同时写剧情旗标 0x14 和 `g_StageFlowFlags[0]`（0x0227CC68，敌人等级上限、
     机体改造与敌方 AI 的 ID 指令读它），与标题选「特殊模式」后的状态一致；两者都开才显示「开」。
     打开时同时补上通关过一次的旗标（见下面第 7 项），关掉时不收回，可在本页各行单独关；
     中途打开不会补上 00SP，已出场的敌人也不变；
   - 直接开关剧情旗标：已通关 A 线／B 线／第三路线／SP7／A 或 B 线
     （影响路线分歧与新游戏继承）；索敌次数 0～7（决定 SP 关卡出现）。

   第 3 页「隐藏角色与觉醒」：30 项隐藏驾驶员加入与觉醒类 ID（巴尼·克莉丝、
   施泰纳队……捷度觉醒、希罗 ZERO 系统、罗兰月光蝶等），每 8 行一屏滚动。
   正常游戏中已获得的显示「已获得」并锁定；未获得的可用左右键开成「金手指」，
   即写入该项的剧情旗标，等同达成了加入／觉醒条件：由**之后每关结束时**的
   过关结算表生效（觉醒类同样在下一关结束后换上觉醒版本）；再按一次关掉即撤销。
   多蒙一项是 STG10B 六回合内通关的路线旗标，要在 STG10B 结束前开才会走向
   STGX4B；罗兰月光蝶的旗标游戏本身没有读取（月光蝶由关卡事件直接习得），
   只显示、不能开启。

   金手指设置存放在系统存档记录的空闲区，**存档时一并保存**。注意：全部部件
   99 件会让开发树全部可开发，开发完成记录会被系统存档继承到之后的新游戏（与
   正常全开发相同，不可撤销）。
7. **空存档即可选「特殊模式」** —— 原版标题画面要通关一次才提供「普通模式／特殊模式」
   的选择和「附加」菜单，金手指又要进了游戏才能打开，空存档无法从头玩特殊模式。现在
   标题始终提供两者（`Save_IsCleared` 0x02086D04 恒为 1，只有标题画面调用它；存档里的
   通关记录不改）。特殊模式走原版流程，从 00SP 开始。
   原版能进特殊模式时必定通关过一次，剧本也按此编写；空存档没有这些旗标会成为「假二周目」
   （玩家反馈）：06 关（或 X2）后没有「为西玛说情」，进不了 07B。因此开始特殊模式时补上
   0x53（曾通关 A 或 B）；0x15（A 线）和 0x16（B 线）都没有时再补 0x15，已有其一则不动，
   第三路线仍要两条线都通关。这些旗标会像正常通关一样随存档继承到以后的新游戏。
   挂钩在 Proc_NewGameSpecial 的 0x02001396（`Cheat_NewSpecialGame`）。
8. **剧情快进** —— 剧情中按住 **R＋A**，演出以 4 倍速播放，对话整页显示并自动翻页；
   松开即恢复。地图事件、战前／战后剧情、EV 回顾都可以用；选项菜单、编队与基地画面中
   不生效，剧情之外按住也没有作用。脚本指令一条不跳过，结果与正常看完相同；音乐和音效
   照常播放。
9. **跳过战斗动画** —— 战斗动画中按 **START** 或 **B**（取消），直接到下屏的结算（伤害、经验、气力），与「设置」里关掉战斗动画时
   的结算相同。胜负在动画开始前已经算好，跳过不影响结果。间接攻击每个目标各播一段，按住可连续跳过。
   从战前对话一直按住的 B 不算，要松开再按；台词想立刻显示全文，可按 SELECT 或上键（原版功能）。
   代码 `data/patches/qol/battle.c`。
10. **不能捕获的原因** —— 敌机已受损、单独一格、被 3 队包围，本来可以捕获，但剧情上不能捕获，或本关已捕获 40 台时，
   指令菜单里的「捕获」显示为灰色，选择后在画面下方说明原因。原版前一种情况不列出「捕获」，后一种显示 0%。
   其余情况与原版相同（条件不满足时不列出「捕获」）。代码 `data/patches/qol/capture.c`。
11. **标题画面的版本号** —— 下屏右下角（`data/zh/files/graphics/c43.json`，发布时 `build/make_release.py` 核对）。
12. **新版地图头像** —— 地图上的机体头像默认换成重绘的彩色头像，朝向区分敌我（我方、友军朝左，敌方、第三方朝右），
   行动后变灰。「设置」的「地图头像」可换回原版。代码 `data/patches/qol/map_icons.c`，说明见 `docs/MAP_ICONS_2_3.md`。

<div align="center">
  <img src="../figs/eternal-6units.png" width="360" alt="编成 / 配属界面：战舰满载 6 机"><br>
  <sub><b>编成 · 配属界面</b> —— 每艘战舰可搭载 <b>6 机</b>（永恒号搭载数已由 2 提升至标准的 6）</sub>
</div>

前三处改动均以数据形式收录并有文档记载：索敌次数见
`data/patches/code_patches.json`，永恒号搭载数见 `data/zh/units.json`
（`carrier_capacity` 字段），倒X等级门槛见
`data/zh/stages/_STG10SP.json`（`kind: "gameplay"` 的字节改动，
偏移 `0xcecd`：`PUSH #30`→`PUSH #0`）；详情见 `docs/GAME_NOTES.md` 与
`docs/ROM_STRUCTURE.md`。第 4～8 项为 `data/patches/code_patches.json` 中的代码补丁
（20A 一项是关卡脚本 `data/zh/stages/_STG20A.json` 的 `gameplay` 字节改动）；金手指的
与快进的代码洞（退役字库尾部 `0x0212C3D8` 起）由 `data/patches/qol/cheat.c`、`fastforward.c` 编译生成
（`data/patches/qol/build_cave.py`，不在构建路径上），页面文字在
`data/zh/placements/atlas_tail_labels.json`。

## 校验构建结果

```bash
.venv/bin/python test/run_static.py sd-gundam-g-generation-zh.nds             # 静态门禁，数秒
.venv/bin/python test/live/test_boot_render.py sd-gundam-g-generation-zh.nds  # 模拟器启动测试
```

完整的测试层级（静态 → 模拟器实机 → 截图基准 → VLM 判图）及其依赖见
`test/README.md`。

## 构建流程说明

单次确定性流程（详见 `docs/BUILD_GUIDE.md`）：

1. **代码段（arm9）** —— 将汉化后的名称表（机体、武器、驾驶员、ID指令、
   能力、部件）、界面标签、文本宏字典、字符串池及剧情/作战简报文本写入
   日版镜像；应用约 36 处有文档记载的代码补丁（渲染路径修正与游戏性
   调整）；将简报／帮助／关卡标题库写入退役的原日文字库常驻区；将 12×12
   中文字库图集和界面名称库作为开机自动加载数据追加到镜像尾部。
2. **关卡对话** —— 重建全部 101 个 `_STG*.bin` 关卡文件：植入汉化对话块
   （允许增长）、重定位所有绝对指针、保持文件头各表 4 字节对齐。
3. **数据文件** —— 重建 20 个杂项文件：战斗喊话、必杀技名台词、效果/能力
   文本、图鉴介绍、部件名称，以及少量重绘的界面图块。
4. **容器组装** —— 重新组装 ROM 并校验最终 sha1。

## 文档索引

| 文档 | 内容 |
|---|---|
| `docs/BUILD_GUIDE.md` | 构建流程逐步讲解、组件管线、如何修改一条翻译 |
| `docs/DATA_FORMATS.md` | `data/` 下全部数据的格式说明 |
| `docs/ROM_STRUCTURE.md` | NDS 容器、arm9 内存布局、自动加载机制、**完整地址表** |
| `docs/TEXT_SYSTEM.md` | 文本编码、字库图集、渲染器、字典、宽度预算 |
| `docs/STAGE_FORMAT.md` | 关卡文件格式：对话块、指针、增长、对齐 |
| `docs/GAME_NOTES.md` | 游戏结构，以及每类文本各自存放的位置 |
| `docs/TRANSLATION_GUIDE.md` | 翻译规范、术语表方法、QA 流程 |
| `docs/TESTING_APPROACH.md` | 测试思想：静态门禁、实机测试、VLM 判图 |
| `docs/LESSONS_LEARNED.md` | 弯路目录：被推翻的判断、崩溃案例及对应防护 |
| `data/README.md` | 数据目录布局与格式速览 |
| `test/README.md` | 各测试层级的运行方法 |
| `攻略.html` | 交互式流程攻略（浏览器直接打开，详见下节） |

## 交互式攻略

`攻略.html` 是随工程附带的一份交互式流程攻略，用浏览器直接打开即可（纯离线
单文件、无需联网）。它把三份攻略合并、并依术语库 `term_library` 校订，分为
**路线图 · 关卡 · 角色 · 隐藏要素 · 觉醒/Hyper Burst · 设计图/改造 · 术语库**
等页签：三条路线全关卡分支、事件/经验、隐藏机体与角色的加入条件、觉醒能力，
以及仿游戏内的机体开发/改造系统树（真·像素原图，可交互查看机体名与改造部件
名）；其中也标注了第三路线 10SP 获得倒X（ターンX）的 8 名合资格驾驶员
（已按游戏数据核对）。

<table>
  <tr>
    <td align="center" width="50%">
      <img src="../figs/walkthrough-develop.png" alt="攻略：机体开发/改造系统树"><br>
      <sub><b>机体开发 / 改造系统树</b> · 真·像素原图，可交互</sub>
    </td>
    <td align="center" width="50%">
      <img src="../figs/walkthrough-stage.png" alt="攻略：关卡详情面板"><br>
      <sub><b>关卡详情面板</b> · 我方 / 援军 / 敌方 / 攻略要点 / 隐藏加入条件</sub>
    </td>
  </tr>
</table>

攻略内容以 **日版原作机制** 为准；本汉化版的游戏性改动（见上文「与原版游戏的
差异」）在重合处以本 README 为准——例如获得倒X 在本版本为 **任意等级**，
攻略中标注的「LV30 以上」是原版条件。

### 译文审校页签（由游戏本体反解生成）

`攻略.html` 另含 **ID/名台词 · 机体/武器 · 资料库 · 剧情/结局** 等页签，以及在「关卡」
页签每关追加的**作战简报**与**剧情对话**——这些内容并非人工撰写，而是由
`build/build_guide.py` 从 **游戏 ROM 本体** 直接反解、并按游戏的两套字体渲染管线
（12×12 图集 renderA / 8×16 界面字体 renderB）**逐字素还原**，日文原文与中文实机
渲染并列，用于**离线核对翻译质量**（能直接暴露编码/串字问题，而非复述我们的源
文本）。数据取自游戏内数组：角色表 `0xDCF18`、机体主表 `0xB94BC`、ID 指令表
`0xEC994`、名台词链表 `0x16FD64→1dc.bin`、喊话 `0/1/1dd/1de/c4f.bin`、特殊能力/
防御 `1df/1e0.bin`、简报 `0x1985A4→pool B`——不读取 `charmap`/译名标注，纯游戏。
每个人物名并列**两处名牌**（后台一览 renderB 与战斗中 renderA）以便发现两条渲染
路径不一致的串字。

```bash
# 重新生成（读取日版 ROM 与已构建的汉化 ROM，就地增强 攻略.html）
.venv/bin/python build/build_guide.py \
    --jp "0098 - SD Gundam G Generation DS (Japan).nds" \
    --zh sd-gundam-g-generation-zh.nds
```

脚本为确定性纯逻辑（无 VLM / 无联网 / 无外部字体）；文本以浏览器 canvas 按图集
像素绘制，故需支持 `DecompressionStream` 的现代浏览器（Chrome/Edge/Firefox/Safari
新版）。

## 环境要求

* Python ≥ 3.12，构建仅需 `ndspy`；测试另需 `Pillow`/`numpy`。
* 实机测试还需 melonDS、Xvfb 与 xdotool —— 见 `test/README.md`。

## 版权说明

请自行转储持有的日版卡带作为输入。本仓库仅包含汉化数据、工具与文档。

所用字体均为 SIL OFL 1.1 开源字体，仓库只收录由其生成的点阵数据：12×12 中文字形取自
GameHanFont 12px（其汉字即 Fusion Pixel 12px；`data/font/OFL-GameHanFont.txt`、
`data/font/OFL-FusionPixel.txt`），人名／机体名等 8×12 字形取自目哉像素 MuzaiPixel
（`data/font/OFL-MuzaiPixel.txt`），斜体标题取自 Noto Sans CJK SC。
