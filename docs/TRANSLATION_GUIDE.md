# TRANSLATION_GUIDE — how the translation content is organized and QA'd

This is the *content* side of the project: how translated text is stored, the terminology
system, the style rules the font imposes, and the QA pipeline that actually caught defects.
The byte-level mechanics live in `TEXT_SYSTEM.md`; build mechanics in the build docs.
The Traditional Chinese (Taiwan) text and its tools are described in `ZH_HANT.md`.

---

## 1. Organizing principle: semantic tables keyed by meaning

Translation data lives as **JP→ZH tables keyed by stable game identities**, never as loose
byte patches:

* **Names** (units, weapons, pilots, ID commands, abilities, parts…) are keyed by their
  record identity (unit-type id, char-DB record, command index). This is non-negotiable —
  early name data was keyed by *string position* and a record→name mis-keying shipped
  wrong-name-on-wrong-character bugs across the whole roster (Athrun labeled as Cima, ∀
  labeled 精神感应高达) that survived until an all-unlocked playtest exposed them. A
  name-identity gate now checks "ZH == canonical translation of THIS record's real JP".
* **Dialogue** is keyed per stage file + block (JP offset & JP text as identity), with the
  authored ZH and its encoded payload stored together.
* **Variants are their own rows**: a renamed unit's `／BWS`-style loadout/transform
  siblings are separate master strings with their own JP keys — rename passes must sweep
  them (a base-name-only rename left the BWS form on the old name).
* **Growth budgets travel with the data**: every surface has a byte and/or pixel budget
  (see TEXT_SYSTEM §6); rows record the budget so re-translation respects it up front.
  Where budgets forced compaction (`完全回避→完回避`) and capacity later appeared, rows
  were re-expanded to natural phrasing — the compact form is a *fit artifact*, not the
  translation of record.

## 2. Terminology: the term library

A single terminology library (JP → 简体中文, with per-row provenance) governs every name and
recurring term. Its working rules, distilled:

* **Mainland-Simplified conventions**, verified against mainland sources (百度百科, 萌娘百科,
  灰机wiki, biligame, B站 usage); ≥2 independent signals required to change an entry.
  Taiwan/HK forms are explicitly avoided (e.g. 光束军刀 not 光束剑; 高达 not 鋼彈).
* **Unified transliterations** for characters — one canonical form per person, e.g.
  夏亚·阿兹纳布尔 (Char), 阿姆罗·雷 (Amuro), 布莱德·诺亚 (Bright), 卡缪·维丹 (Kamille),
  捷多·亚西塔 (Judau), 基拉·大和 (Kira), 哈曼·卡恩 (Haman), 阿纳贝尔·卡多 (Gato),
  强尼莱汀 (Johnny Ridden), 深村玲 (Rain Mikamura — official kanji), 迪安娜·索雷尔 (Dianna).
  Japanese-name characters use CJK surname+given order with **no** separator dot
  (浦木宏, 小林隼人, 天田士郎); non-Japanese names use `·` (U+00B7).
* **Faction/series canon**: 吉翁 (Zeon), 联邦 (Federation), 提坦斯 (Titans), 奥古 (AEUG),
  新吉翁, 隆德·贝尔, 预防者 (Preventer — 预防者·风 = Wind), 大天使号/主天使号 pairing.
* **Unit canon** examples: ドム→大魔 (cascades 里克·大魔), ゲルググ→勇士, ハイザック→高扎古,
  リ・ガズィ→灵格斯, イージス→圣盾高达, トールギス→多鲁基斯, ザク・ウォーリア→扎古勇士,
  セイバー→救世主高达, インコム→线控炮, サイコフレーム→精神感应框架.
* **Military ranks stay in the Japanese 佐/尉 system** (夏亚大佐, not 夏亚上校) — an owner
  decision after both styles shipped.
* **Owner-decided exceptions**: PLANT stays Latin "PLANT"; 穆 for Mu where the JP says ムウ
  (the pilot nameplate is the full 穆·拉·弗拉格, owner rulings 2026-12-10 / 2026-12-11);
  マスターユニット = MASTER机; a few NPC transliteration variants left as-is where mainland
  sources genuinely split.
* The library also carries a **decoder-noise appendix** (known misread JP forms → intended
  words, e.g. 副郷→復興, 搭降→投降) from the era when the decode map was homophone-garbled —
  when source JP looks weird, translate the *intent* and check that appendix.

## 2b. The canonical decision record (transcribed from the audit)

The audit campaign's terminology rulings, so they survive `audit/` removal. When a
name has drifted, THE ruling below wins; re-litigate only with new mainland-wiki
evidence AND owner sign-off.

**Global sweeps (applied corpus-wide; keep enforced):**
莫阿→玛雅(·法拉奥) · 吉恩→吉翁 · 普兰特→PLANT · 多米尼恩→主天使号 · 德拉兹→迪拉兹 ·
吉姆·吉嘉那姆→基姆·金卡拉姆 / 金加纳姆→金卡拉姆 · 玛丽美亚/玛丽梅亚→玛莉梅亚 ·
玛修玛·切洛→马修玛·塞罗 · 莎克蒂/莎克缇→夏克蒂 ·
史汀→斯汀 · 基灵→基林 · 迪基姆→德基姆(·巴顿) · 贝纳黛特→贝尔纳黛特 ·
玛丽贝尔→梅莉贝儿 · 杜卡奇/德卡契→杜加奇 ·
格雷米·普露2/普露二→格雷米+普露兹 · 托鲁基斯→多鲁基斯 · 格瓦典→格瓦丹 ·
塞莱茵→塞蕾茵 · 阿尔斯特→阿尔斯塔 · 西罗科→西罗克 · 加拉霍→卡拉豪 ·
葛雷米→格雷米 · 威尔基姆→威尔盖姆 ·
大师亚洲→亚洲尊者 · 朱多→捷度 · 萨比尼→扎比涅 ·
精神感应骨架→精神感应框架 · 先锋女王号→先锋母舰 · 位相变移装甲→相位转移装甲 ·
此乃/正是月光蝶→这就是月光蝶 · 迪·特里埃尔→D·特里埃尔 · 钱恩→倩恩 ·
玫红强袭→强袭嫣红 · 月之宫殿→冬之宫殿 (冬の宮殿) ·
盖卡纳姆/万加纳姆→肯加纳姆 (ゲンガナム) · 基迈拉队→奇美拉队 · 泽诺→芝诺 · 星历→正历 ·
米哈拉→米哈尔 · 红色角马→嘉贝拉·泰特拉 (2026-12-09 audit).

**Names follow srw64 / srwz (OWNER RULING 2026-12-11):** person, unit and weapon names
take the translation of the owner's srw64 (`content/locales/terms/zh-Hans.json`) and srwz
(`corpus/zh` by JP-text hash, `corpus/glossary` by source term) projects, srwz first where
the two differ; this overrides every earlier ruling above that it contradicts.  Names neither
project has keep the forms here.  Applied (each old form checked against the JP of every hit):
布莱特→布莱德 · 加洛德→卡洛德 · 格温→高安 · 捷多→捷度 · 瑟蕾因→塞蕾茵 · 索希耶→苏茜亚 ·
倩恩·阿基→倩恩·亚奇 · 蒂法→蒂珐 · 亚迪尔→阿迪尔 · 希罗·尤尔→希罗·唯 · 凤·村雨→村雨凤 ·
汉肯→亨肯 · 米沙→米莎 · 弗拉加→弗拉格 · 克莱因→克莱茵 · 朗德→朗特 · 赛亚克→瑟亚克 ·
路歇→鲁西耶 · 米哈埃尔→迈克尔 · 卡恩兹→坎斯 · 凯拉·辛→姬拉·森 · 邱尼·加斯→邱尼·盖斯 ·
奎丝→葵丝 · 苏埃森→史瓦特森 · 斯特罗→史特洛 · 玛修曼→马修玛 · 梅丽贝尔→梅莉贝儿 ·
拉姆萨斯→拉姆瑟斯 · 蕾珍→蕾森 · 欧姆→奥姆 · 奥古兵/扎夫特兵/DC兵→…士兵 · 扎夫特士官→扎夫特军官;
units 阿列克斯→亚历克斯 · 沃德姆→瓦多姆 · 卡普斯利→加布斯雷 · 基拉·多加→吉拉·德卡 ·
飙狼→杜宾狼 · 金牛座→陶拉斯 · 龙飞→巴乌 · 乍得·多加→亚克托·德卡 · 灵格斯→灵·格斯 ·
嫣红强袭→强袭嫣红 · 威力型脉冲→强攻型脉冲 · 加鲁达→迦楼罗 · 拟·阿伽玛(号)→新阿伽玛号 ·
和平百万号→万年和平号 · 拉迪修号→拉迪修 · 略留拉→雷乌鲁拉 · 阿尔玛雅→阿麦雅级 (srwz unit name); weapons 线控炮→有线感应炮 ·
火箭炮→火箭筒 · 米加光束加农炮→米加光束加农 · 飞翼浮游炮→翼状浮游炮 · 导弹舱→导弹荚舱 ·
指节破坏炮→铁拳破坏炮 · 菲达因→费达因 · 长射程步枪→长程步枪 · 卫星炮→卫星加农炮 ·
闪光手指→闪光指 · 黑暗手指→暗黑指 · 金棒→狼牙棒 · 三翼旋刃→三刃镖 · 尊者光束布→尊者布带 ·
臂光束枪→臂部光束枪 · 王者之剑→光束斩舰刀 · 格里芬→狮鹫 · 等离子收束光束炮→安福塔斯收束炮 ·
阳电子破城炮→罗恩格林 · 近防炮→豪猪阵.  By JP name only (the old form also translates other
JP): 機関砲 机炮→机关炮 (マシンキャノン stays 机炮), ビーム砲 光束加农炮→光束炮, クロー
有线爪/利爪→钩爪, ゴットフリート 光束加农炮→哥德菲尔特.  Roman numerals follow JP and srw64 (扎古Ⅲ改,
比尔哥Ⅱ; the name format below), but Mk keeps the JP spelling without srw64's hyphen (高达MkⅡ,
not 高达Mk-Ⅱ); ヴェスバー stays VSBR (as srw64).

**Machine-readable and gated (2026-12-07):** `data/term_sweeps.json` holds the sweeps
above plus the name-variant rulings below; `build/sweep_terms.py` applies them (text
fields and the decoded text of every `zh_hex` / `payload_hex` payload; stage edits may
change length, other payloads only in place) and gate `term_sweeps` fails on any
remaining `old` form. Add a ruling there, run the sweep, rebuild. Name variants follow
the pilot table (`characters.json`) and unit table (`units.json`): 古恩→高安 ·
蜜安·法琳→蜜安·法伦 · 杰利德→捷利特 · 阿格里巴→阿格里帕 ·
凯丝→葵丝 · 萨达兰→萨达朗 · 奥德姆拉→奥多姆拉 · 索蕾尤号→太阳号 · 涅尔·阿伽玛→新阿伽玛号 ·
精神力高达→精神感应高达 · 太阳能系统→太阳系统 · 斯埃森→史瓦特森 · 辛纳普斯→西纳普斯 ·
(汉格尔格·)埃文→艾宾 · 福·村雨→村雨凤 · 卡拉·苏恩/猫眼卡拉→姬拉·森/猫眼姬拉 ·
Mk-Ⅱ→MkⅡ, the digit forms back to JP Roman numerals (扎古3→扎古Ⅲ, Mk2→MkⅡ, 第1种兵装→第Ⅰ种兵装 …; 2026-12-11). Kept out of the file: 吉恩 (also ZAFT's GINN ジン), 肯加纳姆
(ゲンガナム the city).  ドゥガチ = 杜加奇 everywhere (owner confirmed 2026-12-07; the bios' 德卡契 swept).

**Hangar tab names (owner ruling 2026-12-08):** 補給 = 补给 · 処分 = 出售 · 補修 = 修理
(tabs `3b6`, the BackStage help line, the over-250-units warning). UI only: 処分 in dialogue
keeps its contextual sense (处分/处理掉), and 补给点 stays. 售 was added to the atlas for this
(ZH-band slot 2626, the cell vacated by the mode1 move of 抓).

**Refined-translation rulings (2026-12-07, from the sdgundam-recomp zh-Hans worksheets;
each checked against the JP of every hit):** 蓝色宇宙→蓝色波斯菊 (ブルーコスモス) ·
格拉克斯→克拉克斯 (クラックス) · 提提妮斯→迪妮丝 · 十字先锋→死亡先锋 (クロスボーン·バンガード) ·
泽诺比亚→芝诺比娅 · 银色女王→白银女王 · 隼人舰长/隼人队长→隼人馆长 (ハヤト館長) ·
蕾蒂·安大佐→蕾蒂·安特佐 (OZ 特佐) · 穆少佐→弗拉格少佐 (where the JP says フラガ少佐;
ムウ stays 穆) · ∀系统→倒A系统 (JP katakana システム·ターンA, not the ∀ glyph) ·
冯·西蒂/冯城→冯市 · 米斯尔托→槲寄生 · 生体头脑→生体脑 · 刺激性气体→催泪瓦斯 ·
罗兰·瑟阿克→罗兰·瑟亚克 · 奥德穆拉→奥多姆拉 · 赤色彗星→红色彗星.
Owner ruling 2026-12-10: the worksheets' 闪电伯爵→闪电男爵 was NOT kept as a global sweep —
ライトニング·バロン is 闪电男爵, ライトニング·カウント (his title after promotion to 特佐) is
闪电伯爵 (STG14B / 14B_2, cut-in cid 116, the second title in bio 85).
Superseded 2026-12-11: ヒイロ·ユイ is 希罗·唯 (srw64 form; see the srw64 / srwz ruling below);
`term_sweeps.json` enforces 希罗·尤尔 / 希罗·尤伊 → 希罗·唯.  ID-command names
whose JP is a span of a cut-in line were realigned with the cut-in (idn 185 就来展现一次奇迹吧！,
305 我会守护的……守护大家, 476 我已找到葬身之地).

**Not sweeps (context-dependent):** 特殊演習 and 特別演習 are TWO DIFFERENT JP menu
items (hidden vs-Archangel exercise vs free-battle special exercise) — each line
follows ITS OWN jp reference. 零/零式: Heero's ZERO(-System) lines are 零式; the
person 零·村雨 stays 零. Bare surname 特里埃尔 mid-sentence is fine; the full name
is D·特里埃尔 (boost plate 特里埃尔(强化) — D· does not fit the
cross-surface name budget).

**Owner rejections (do NOT "fix" these):** 强尼莱汀 has no dot; 劳·鲁·克鲁泽 keeps
the short mainland form.
Superseded 2026-12-10 (owner ruling: the 12px / pool budgets behind them are gone —
names are 8px renderB codes and grown names relocate through the ledger):
MD（ゼロシステム） is MD（零式系统） (beside MD系统 / 强化型MD系统), and ドゥガチ's
full name is 克拉克斯·杜加奇 everywhere (nameplate, dialogue, barks, bios).

**Full names, no short forms (OWNER RULING 2026-12-10):** a JP full name is a full
Chinese name — on nameplates (10 codes), in dialogue, barks, briefings and bios
(穆·拉·弗拉格, 夏亚·阿兹纳布尔, 帕普提马斯·西罗克 …). Spellings: 娜塔尔·巴基露露,
塞蕾茵·伊克斯贝利, 穆尔塔·阿兹拉埃尔; surnames first fixed then: 史黛拉·鲁西耶 (srwz, 2026-12-11),
德托洛夫·科塞尔, 卡库利康·卡库拉, 米莉亚莉亚·哈乌, 阿迪纳瓦·帕拉亚,
奥尔加·萨布纳克, 夏尼·安德拉斯, 诺里斯·帕卡德. Kept by the same ruling:
S高达 (スペリオルガンダム), TP装甲 in bios, EV回顾 (イベント鑑賞 title + menu),
石破LOVELOVE天惊拳. Staff credits carry roles, personal names and companies. Hangar conversion part names end in 系变换 without 部件 (owner ruling 2026-12-10: 系変換パーツ → 扎古系变换); series names stay full, and the JP's own abbreviations are kept, never a new one: サイコG → 精神感应G, R・ディアス → R·迪亚斯. グリーン·オアシス → 青色绿洲 (owner ruling 2026-12-10; terrain オアシス stays 绿洲); the unit GP01フルバーニアン keeps GP01Fb玉帘 (owner ruling 2026-12-10).

**Burst-variant pilot names (OWNER RULING 2026-07-18; glyph part superseded
2026-12-06):** keep the full JP-faithful forms — 阿斯兰（SEED）, 基拉（SEED）,
卡嘉莉（SEED）, 拉克丝（SEED）, 真（SEED）, 希罗（零式系统）, 米利亚尔特（零式）,
多蒙（明镜止水）, 特里埃尔（强化）. Names draw in the 8×12 renderB name face on every
surface (name pointers, speaker plate; docs/TEXT_SYSTEM.md §3) —
except the character and unit profile-page headers, which the owner moved to the 12×12
font (2026-12-06; brackets become the narrow `( )` cells, `gallery_zh` = 米利亚尔特零式
because 米利亚尔特(零式) exceeds its 88px) — where
（ ） and ASCII ( ) are the same JP renderB paren cells — the shape and width the JP
names use — so the old narrow-paren atlas cells and the 12px "long ()" problem no
longer apply. Write names with fullwidth （ ） in the data. Every code is 8px; the
tightest surface is the JP dialogue speaker plate (10 tiles, 80px — the old 9-cell
widen is retired), so the cross-surface budget `PILOT_NAME_BUDGET_PX` is 80px =
10 codes; 米利亚尔特（零式） (9 codes) got its parentheses back. `gate_glyph_width`'s `PILOT_WIDTH_ALLOW` remains
empty.

**Name format (pilot / unit / weapon):** follow the JP name's Latin spelling and case
(Ex-S, Mk, Jr); `·` (U+00B7) between name parts, drawn as the JP ・ cell;
Greek and ∀ stay as in JP (ν α β ∀). JP Roman numerals stay Roman in every text
(扎古Ⅱ, 高达MkⅡ, 吉姆Ⅲ, 高达MkⅤ — OWNER RULING 2026-12-11, reversing the 2026-12-06
Arabic-digit ruling; JP Arabic digits such as 2号机 stay digits). Dialogue draws Ⅰ Ⅱ Ⅲ with the
JP atlas's own cells and Ⅴ with its V; the 8px name face draws Ⅱ from a copy of the JP cell
(its own slot's token is unsafe) and Ⅴ as V (the JP Ⅴ cell is Y-shaped). All Latin letters, digits and symbols are the JP
renderB cells, redrawn 11 rows tall to sit on the hanzi rows (docs/TEXT_SYSTEM.md §5, ID-command names).

**Kept in the 12px font (OWNER RULING 2026-12-06):** terrain names, stage titles
(save card, map-overview header, chapter card), the save-card labels 章节 / 游戏时间
and the SP badge, the header's 回, and the EV-gallery titles stay ZH-band 12×12 even
though JP draws them in renderB. Do not migrate them to the 8×12 name face. The
tutorial stages' chapter code is the JP −−, not TU / TL.

**Sound mode (OWNER RULING 2026-12-06):** BGM-mode song titles are not translated —
`data/zh/files/system/1ea.json` keeps every entry's JP bytes. SE-mode names are
translated but draw in the 8×12 renderB name face (5 codes in a 48px column), so
JP-faithful forms such as 对空机枪 / BS架势小 / 推进器大 fit.

**ID skills & 名台词 (binding style):** a cut-in quote is ALWAYS the full famous
line in mainland-community wording (websearch 萌娘百科/biligame/百度百科).  The skill
NAME (`characters.json` `ids[].name.zh`) is the FULL JP ID-command line, not a
condensed phrase: names draw in the 8×12 renderB name face where every character,
punctuation mark and letter is one 8px code, and each screen truncates on its own
(map ID menu 15 codes, 配属/detail/BackStage/pilot page 9 → 8 + ～, pre-battle 8;
docs/TEXT_SYSTEM.md §5).  Rules: at most max(15, JP codes) codes; when the JP name is
a span of a famous cut-in line, take that span from the cut-in Chinese so the two
read the same; pauses `、`, ellipsis `……`, `——` for ーー, `·` in names; no `，`
`～` or spaces.  A name that adds a character not yet drawn needs
`build/generate_idname_glyphs.py` (the build refuses it otherwise).
Effect/detail text is never truncated. G-Gundam techniques use community canon
(石破天惊拳, 爆热神指 for God Gundam's ゴッドフィンガー, 黑暗手指, 十二王方牌大车轮).
Weapon-name canon follows biligame unit pages (光束薙刀, 榴弹发射器, 超级火箭炮,
龙骑兵系统, 福提斯加农炮, 等离子收束光束炮, 艾克札恩铁道炮/尼德霍格重镰/
弗雷斯贝尔诱导炮 for 禁断, 多佛炮, 鲸鱼=バラエーナ, 加里波第β).

## 3. Style rules (font-imposed + editorial)

Hard constraints (unrenderable if violated — the encoder rejects them):
* `、` for every pause — **the font has no `，`**; no `～`; `……` in even pairs, never split
  across a line break (2026-12-07: 202 split pairs re-broken); full-width
  `！？`; `·` between name parts; no spaces (use a blank cell only where a gap is required).
* Every character must exist in the glyph atlas; missing hanzi are added as new atlas glyphs
  (Noto Sans CJK SC, size 13, alpha 110 — the matched raster style) into verified-free
  slots, or the wording is changed. Translators may not assume a glyph exists — validation
  encodes every row.

Editorial:
* Boxes are 2 lines × 18 cells; write full natural lines to that budget — no telegraphic
  compaction, no forced JP line structure. `▼` marks page waits. A stage record is not
  bound to its old byte length: `build/rewrite_dialogue.py check "…"` tests a line (glyphs,
  two rows of 18 codes) and `apply rewrites.json --jp JP.nds` encodes it, growing the
  record and the file's `built_size` up to the 0x13400 cap. 2026-12-12: 354 lines that the
  old budget had compressed were rewritten from the JP this way (found by comparing each
  line with the recomp's unconstrained zh-Hans: 783 at ≤70% of its length, the rest kept).
  Second pass the same day: 715 more candidates (<75% of the recomp, or <85% with an old
  budget slack of ≤3 B and <55% of the JP's length; credit cards excluded), 186 rewritten.
  `_STG21A` is left with 70 B under the cap.
* Barks and cut-in quotes are not byte-bound either: `build/rewrite_lines.py check "…"`
  tests a line (glyphs, pages of 2 × 18 codes split by `{00}。` / `{00}{02}`, the old
  line's other escapes such as the weapon insert kept) and `apply rewrites.json` writes
  the bark edits' `zh` (the record grows at build time, `utils/data_files.bark_layout`)
  or a cut-in group's `zh` + `zh_hex`. Briefing / event rows keep their row count:
  `build/rewrite_briefing.py check "row1 / row2"` tests a row (18 codes, two-byte
  hanzi, no NUL byte) and `apply rewrites.json --rom ZH.nds` rewrites a pointer row's
  briefing-bank string in place when only that row draws it and it fits, otherwise
  places the string in free bank space and re-aims the row (an inline row of ≥4 B
  becomes a pointer row). 2026-12-12: 60 barks (80 slots), 25 cut-in quotes (28
  groups) and 14 event rows rewritten from the JP (candidates: barks ≤45% of the JP's
  length, cut-ins ≤80% and event rows ≤75% of the recomp zh-Hans; the rest kept).
* Speech-register: drop Japanese politeness suffixes; person names without honorifics;
  standard renderings for battle idioms (くらえ！→接招！/看招！; 行くぞ！→上！),
  onomatopoeia conventions (くっ→唔).
* Library bios (人物/机体图鉴, `data/zh/files/library/*_bios.json`) were re-translated sentence by sentence from the JP (2026-12-06): plain encyclopedia prose, no 翻译腔; full names where the JP uses full names (夏亚·阿兹纳布尔, 帕普提马斯·西罗克), short roster names otherwise; マウンテン·サイクル = 山脉循环, グリプス戦争/戦役 = 格里普斯战役, トランスフェイズ装甲 = TP装甲, the game series is G世代. The JP decode still shows a few codebook confusions (愛→受, 請→議, 超→頂, ヨ→ョ); translate the intended word. Edit bios through `build/reflow_bios.py` (draft JSON → `check` → `apply`), never by hand-placing breaks. A character missing from the font is minted rather than paraphrased (2026-12-06: 版 馆 拷 讽 笔 邮 蜘蛛 裙 叉 龟 渔 魄 肤 绊 羁 鸣): add it to `data/font/bio_glyphs.json` on a free token-safe JP-band cell, register it in `charmap.json`, run `build/regenerate_gamehanfont_atlas.py`; a bio mint may also serve other renderA-direct sources (`utils.capacity.MODE1_ONLY`: stage / EV / briefing text, 2026-12-07) once listed in its `allowed_text_sources`, never a trampoline surface.
* Famous quotes (cut-ins) use the community-canonical Chinese renderings — they were
  individually web-verified rather than freshly translated.
* Consistency sweeps run *across* surfaces: a name fixed in dialogue must also be fixed in
  nameplates, rosters, ID commands, encyclopedia and the guide (they are different stores).

## 4. The QA process that worked

Four escalating layers (details in `TESTING_APPROACH.md`):

1. **Static gates** — byte-level invariants over the built ROM: audio header, combat-byte
   safety, dialogue-block integrity, script-pointer & CFG checks, alignment, coverage
   ratchets, width budgets, name-identity vs. canonical terms, bark framing, charmap/font
   consistency. Fast, deterministic, run on every build (`test/run_static.py`).
2. **Emulator smoke + freeze grinds** — fresh-boot to title/new-game/first stage; scripted
   combat grinds through deploy→combat→cut-in; scenario drives on owner saves (NG+ entries,
   ending scenes). Frame-identity + abort-PC oracles.
3. **Screenshot + VLM judging** — every render-affecting change is verified by a vision
   judge on actual upscaled crops (full-screen + per-field) against an explicit defect
   vocabulary (overflow, clip, overlap, overpaint, baseline/size mismatch, stray glyphs,
   wrong script). Pixel metrics are pre-filters only.
4. **Owner live playtest** — the ultimate oracle. Owner reports arrive as screenshots +
   saves; each becomes (a) a root-cause investigation, (b) a fix, and (c) a **new gate**
   with a proven RED→GREEN self-test so the class never ships again.

Translation-specific QA within that frame:
* **JP-sanity passes before translating**: re-decode the source corpus and run a Japanese
  tokenizer over it (zero non-words) so no one translates decoder garble.
* **Budget/encodability validation per row**: every ZH row must encode all-atlas, fit its
  box/budget, and contain no forbidden punctuation — enforced by a validator, not by trust
  (fleet-translated rows routinely contained an unencodable char).
* **Untranslated-text audits by reachability**: the gate walks every reachable display
  block and flags JP tokens; the intentional-JP allowlist is explicit and audited.
* **Cross-checking numbers/effects against the engine tables** (the effect coefficient
  table is the source of truth — an intermediate JSON once mislabeled a stat and the wrong
  label shipped).

## 5. Working with translator fleets (if you regenerate content)

The content was produced by many parallel translation agents against shared instruction
files. Process learnings: give each agent the hard constraints (charset, budgets, canonical
names) *in the brief*; centralize validation (never trust agent output — validate encode +
budget + style per row); split large slices per stage with a merger; and keep the term
library authoritative — agents propose, the library disposes.
