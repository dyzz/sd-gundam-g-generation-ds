<p align="center">
  <img src="figs/readme/banner-zh.png" alt="SD高达 G世代 DS 汉化版：标题、剧情、攻击设定与战斗" width="880">
</p>

<p align="center"><b>SD高达 G世代 DS —— 2005 年任天堂 DS 游戏的中文与英文翻译补丁。</b></p>

<p align="center">
  <a href="README.md">English</a> · 简体中文
</p>

<p align="center">
  <a href="https://sdgds.dreamquest.club/zh/">网站</a> ·
  <a href="https://sdgds.dreamquest.club/zh/tools/patch/">在线打补丁</a> ·
  <a href="https://github.com/dyzz/sd-gundam-g-generation-ds/releases">下载</a> ·
  <a href="https://sdgds.dreamquest.club/zh/guide/">攻略</a> ·
  <a href="https://sdgds.dreamquest.club/zh/story/">剧情</a> ·
  <a href="https://sdgds.dreamquest.club/zh/library/people/">图鉴</a> ·
  <a href="https://sdgds.dreamquest.club/zh/tools/save/">存档编辑器</a>
</p>

《SD高达 G世代 DS》（SDガンダム GGENERATION DS，万代，2005）的四个完整译本：简体中文、繁体中文
（台湾用语）、繁体中文（香港用语）和英文。每个版本都是针对日版卡带的补丁：玩家看到的文字全部翻译，
画成图片的菜单与标签逐一重绘，并修正了原版的二十多项 bug。

> **需要自备日版 ROM。** 本仓库和下载包都不含任何游戏数据。补丁适用于未修改的日版卡带（游戏代码
> ASGJ）：33,554,432 字节，CRC32 `F0EF3C40`，SHA-1 `12443b91297a57bcd2ace8da989c26ae635a79fd`。

| 四个版本 | 浏览器里打补丁 | 修正原版 bug | 金手指 |
| --- | --- | --- | --- |
| 简体 · 繁體（台灣）· 繁體（香港）· EN | 不上传任何文件；也可用任意 xdelta 工具 | 二十多项，包括卡死和崩溃 | 默认全关，在「设置」里分三页 |

## 游戏画面

以下均为简体中文版在 melonDS 中的截图。

### 剧情与地图

![剧情对话、单位指令、ID 指令、带「攻略」的 START 菜单与关卡信息](figs/readme/zh-map.png)

### 战斗

![小队指令、武器与 ID 选择、战前对话与战斗台词](figs/readme/zh-battle.png)

### 基地与 MS 开发

![基地菜单、作战简报、索敌、列表、别动队、存档与设置](figs/readme/zh-base.png)

![格纳库各标签与开发树](figs/readme/zh-msdev.png)

### 附加

![附加菜单、人物与机体资料、EV 回顾](figs/readme/zh-gallery.png)

- 剧情对话、作战简报、战斗喊话、必杀技名台词、ID 指令及说明、图鉴传记全部翻译。
- 标题、附加菜单、BackStage 各级菜单、格纳库、设置、存读档、战场 HUD 等图片文字全部重绘，
  不新增 ROM 资源。
- 人名、机体名、武器名跟随《超级机器人大战 64》《超级机器人大战 Z》的通行译名。
- 两个繁体版是各自独立的译本，按台湾、香港用语分别校订，不是简体字形转换。
- 保留日文：音乐鉴赏里的曲名、少数战斗动画里的毛笔字招式名、标题画面的版权行。

### 攻略、对白记录、存档与金手指

![游戏内攻略、对白记录、九个存档位与三页金手指](figs/readme/zh-features.png)

这些是补丁新增的功能，说明见[与原版游戏的差异](#与原版游戏的差异)。

## 与原版游戏的差异

四个版本相同。

**修正原版 bug**

- 补修数量不能再加到付不起，补给点不再变成负数。
- 处分不再卖掉别动队里的机体。
- 索敌敌人等级不再回绕成 50 级。
- 特别演习重打时，敌方名将按我方当前等级重新计算，并恢复开场的觉醒状态。
- 部件库存已满 99 时拒绝分解。
- 20A 关阵营转换不再形成敌我混编格（原版会在收舰时冻结）。
- 通关最终话后驾驶员不再变弱：卡缪保留觉醒版，捷利特保留强化版。
- 读档时清除格纳库里编号超出机体表的机体（这种存档原版一进基地就会崩溃）。
- 过关后不再丢人：13A 练过的特里埃尔、06SP 的夏尼和松永，以及用金手指加入的蕾拉（A 线后段）。11B 后零也不再退回说服前的版本。
- 特列斯反击击坠倒 X、凯反击击坠基连、亚赞主动攻击卡缪、多蒙被攻击，以及另外十一段战斗对话，不再因为
  哪一方先攻而不触发。
- 10SP 杰克斯的事件战斗不再播放错误动画或死机。
- 驾驶员技能「间接攻击命中率 +15%」开始起作用。
- 间接攻击击沉载有机体的战舰后，敌我两队不再站在同一格。
- 10% 的捕获率不再显示成 0%。
- 敌方 AI 按真实的 HP 上限判断要不要用回复类指令；间接攻击之后的第一次普通攻击也不再选错武器。
- 敌方发动间接攻击时，攻守双方各回复一次 HP（原版攻方先回复一次，之后每打一队再回复一次，守方不回复）。
- 间接攻击打多队时，打前几队升的级也会显示升级画面。
- 新驾驶员带来的强化机体，我方已有同型机时照样升到该强化等级（如 21B 的强袭嫣红）。
- 中断存档读回后，封印和禁止移动按原来的阵营回合解除。
- 扎比涅在 SP4 叛变后不再留在队里，SP5 以敌方版本登场，与读过关存档的结果一致。
- SP4 后的金凯度、托比亚和 17A 后的哈利，接着玩也在过关时就按归队等级补级（原版不读过关存档就晚一关才补）。
- X5A 高达X 登场事件的回合条件改为第 2 回合起都成立（原版只认第 2 回合当回合）；卡洛德 HP 低于 66% 时也能触发，这一条不变。
- X6B 与东方不败决斗时，胜败条件总会更新。
- 21B、24B 多蒙在队时，播放写好却从不出现的专属对白。
- 蕾森的专用机认得蕾森。
- 敌方攻来时选了让敌人不能行动的 ID 指令（如基拉的「人不是那样的！！」），在确认画面取消后，敌人恢复原来的武器
  （原版 SP 退回，敌人却仍不能攻击）。
- 11A 姬拉·森的小队补上编队表里有、却从未出场的第三台加撒D。
- 结尾制作名单按中文宽度居中，两栏重新对齐。

**规则调整**

- 空存档也能在标题画面选「特殊模式」，「附加」菜单同时开放（原版要先通关）。
  这样开始的特殊模式按「通关过一次 A 线」处理，06 关后可以选择进 07B。
- SP 关卡只需 1 次索敌即可出现（原版 3～4 次）。
- 永恒号搭载 6 机，与其他战舰相同（原版 2 机）。
- 捕获倒 X 不再要求驾驶员等级 30 以上。
- 诺玛的机体「皇帝」加入时是灰色，强化两次后恢复成敌方时的粉色（原版一直是灰色）。
- 一周目即可关闭我军战斗动画，读档也保留玩家的选择。

**剧情快进**

- 剧情中按住 R＋A：演出 4 倍速，对话自动翻页，松开即恢复。EV 回顾也可以用。

**游戏速度 2 倍**

- 「设置」画面的「游戏速度」选 1 倍（默认）或 2 倍。2 倍时战斗动画、单位移动、敌方回合、剧情和菜单都快一倍，
  音乐和音效照常；随存档保存。剧情中按住 R＋A 仍是 4 倍速。
- 打开文件也更快，1 倍速时读取等待同样缩短。

**跳过战斗动画**

- 战斗动画中按 START 或 B（取消），直接看伤害、经验和气力的结算。间接攻击有多个目标时，按住即可连续跳过。

**不能捕获的原因**

- 捕获条件都已满足，但敌机剧情上不能捕获，或本关已捕获 40 台时，「捕获」显示为灰色，选择后说明原因。

**标题画面的版本号**

- 显示在下屏右下角。

**游戏内攻略**

- 地图 START 菜单新增第五项「攻略」。「本关」页列出当前关卡的路线条件、隐藏角色、觉醒，以及有经验值
  或 EV 登记的剧情事件；内容按存档变化：当前路线、SP 模式、是否继承周目、哪些已达成、哪些已错过。
  L／R 切到「隐藏」页，看全部隐藏角色与机体的进度。左右翻页，B 返回。

**对白记录**（四个版本）

- 剧情对话中按 SELECT，回看最近 128 句：上下逐句滚动，左右（或 L／R）翻页，B 关闭。
  中文版人名用对白大字（英文版与名牌相同），换人时在浅蓝和浅粉之间换色；选项显示当时选的那一行。

**对话姓名大小**（三个中文版）

- 「设置」画面的「对话姓名」选大或小：大是加宽名牌上的 12 像素字（默认），小是日版的 8 像素字和窄名牌。
  剧情对话和战斗台词一起改变，设置在存档时保存。

**九个存档位**（四个版本）

- 读档和存档画面共九个存档位，每页三个、共三页：L／R 或左右翻页，上下键越过首尾一格时接着翻到
  相邻一页。原版三个存档位的存档照常读取；没有打这个补丁的游戏只认 1～3 号，可能覆盖其余存档所占的空间。

**金手指**（默认全部关闭）

在基地或地图 START 菜单进入「设置」，按 SELECT 打开；L／R 翻页。

1. **金手指**：补给点保持最大、全部部件 99 件、我方 SP 不减、我方弹药无限、我方无限行动、经验与收入倍率
   （1／2／3／5 倍）、捕获必定成功、GP02 核弹可用（原作里这把武器始终不能发射）。
2. **隐藏要素**：EV 与资料全开、剧情旗标（SP 模式、各路线通关）、直接进第三路线（过 05 前打开，
   05 过关后就进 06SP，普通模式也可以）、索敌次数。
3. **隐藏角色与觉醒**：30 名隐藏驾驶员与觉醒。已获得的锁定显示；未获得的可以开启，在之后某关结束时加入。

金手指设置随存档保存。

## 如何打补丁

- **在浏览器里**：打开[在线打补丁](https://sdgds.dreamquest.club/zh/tools/patch/)，拖入 ROM，选择版本并保存。
  ROM 不会离开你的电脑。
- **用补丁文件**：在 [Releases](https://github.com/dyzz/sd-gundam-g-generation-ds/releases) 下载所需版本，用
  [Rom Patcher JS](https://www.marcrobledo.com/RomPatcher.js/)、Delta Patcher 或
  `xdelta3 -d -s <日版 ROM> <补丁> <输出>` 应用 `.xdelta`。每个补丁都直接打在原始日版 ROM 上；
  `checksums.txt` 列出每个打好补丁后 ROM 的哈希。

可在 melonDS、DeSmuME 或烧录卡上游玩。

**已知问题**：nds-bootstrap 2.3.0 及以上（TWiLight Menu++ 27.12.3 及以上）读取简报文本时可能令旧版
汉化崩溃；本版已把这部分文本移开。如仍崩溃，请附上加载器版本开 issue。

## 参与改进翻译

[剧情页面](https://sdgds.dreamquest.club/zh/story/)按关卡列出全部台词，日文原文与中英文并排。
译文不顺、译名有误或遇到 bug，请到 [Issues](https://github.com/dyzz/sd-gundam-g-generation-ds/issues) 反馈。

## 从源码构建

仓库只含翻译数据、工具与文档，不含 ROM。需要 Python 3.12 与 `ndspy`：

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python build/build.py <日版 ROM> sd-gundam-g-generation-zh.nds   # 简体中文
.venv/bin/python test/run_static.py sd-gundam-g-generation-zh.nds --jp <日版 ROM>
```

构建会校验输入 ROM 以及 `data/manifest.json` 中记录的每个中间哈希，不符即报错。英文版在中文 ROM
之上构建（`build/en/build_rom.py`，见 [docs/EN.md](docs/EN.md)）；繁体版由各自语料构建
（[docs/ZH_HANT.md](docs/ZH_HANT.md)）。

四个语言版本都保留日版 ASGJ 的 ROM 头 CRC16（`0x77DC`）。构建器在打包后调整头部保留字节
`0xB0–0xB1` 并复核校验值，以保留部分烧录卡菜单使用的识别信息。R4 存档兼容性仍需实卡验证。

当前简中版的 SHA-1 如下。
* 标准镜像 `fefd8442538b58362fa15ed87397874269e6f76d`
* 32 MiB 补齐镜像（`--pad32m`）`94747d5398aba892090f72ab166885ab9d9849c1`

| 文档 | 内容 |
| --- | --- |
| [docs/BUILD_GUIDE.md](docs/BUILD_GUIDE.md) | 构建流程逐步讲解、如何修改一条翻译 |
| [docs/ROM_STRUCTURE.md](docs/ROM_STRUCTURE.md) | NDS 容器、ARM9 布局、自动加载、地址表 |
| [docs/TEXT_SYSTEM.md](docs/TEXT_SYSTEM.md) | 文本编码、字库图集、渲染器、字典 |
| [docs/STAGE_FORMAT.md](docs/STAGE_FORMAT.md) | 关卡文件：对话块、指针、增长 |
| [docs/TRANSLATION_GUIDE.md](docs/TRANSLATION_GUIDE.md) | 翻译规范、术语表、QA |
| [docs/TESTING_APPROACH.md](docs/TESTING_APPROACH.md) | 静态门禁、模拟器测试、截图 |
| [docs/HISTORY.md](docs/HISTORY.md) | v1.6 及之前简体中文版的说明与更新记录 |

## 致谢

- 简体中文译本源自 [cnut1648/sd-gundam-g-generation-ds](https://github.com/cnut1648/sd-gundam-g-generation-ds)，
  本仓库在其基础上继续维护。
- 英文版、繁体中文（台湾、香港）、图片重绘、金手指与 bug 修正：[dyzz](https://github.com/dyzz)。
- 字体均采用 SIL Open Font License 1.1（许可文本见 `data/font/`）：Fusion Pixel 与 GameHanFont（中文）、
  目哉像素 MuzaiPixel（人名与英文）、Chakra Petch（英文横幅）、Noto Sans CJK SC（斜体标题）。
- 姊妹项目：[Marchwind 64](https://srw64.dreamquest.club/zh/)（超级机器人大战 64）与
  [srwz.dreamquest.club](https://srwz.dreamquest.club/)。

本作品为非官方爱好者翻译，与万代南梦宫、Sunrise、创通无关。SD Gundam G Generation DS © 创通 · Sunrise。
请勿出售补丁或已打补丁的 ROM。
