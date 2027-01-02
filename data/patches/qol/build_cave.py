"""Compile the QoL cave (cheat.c, the cheat page; nuke.c, one cheat linked apart into pool A; fastforward.c, the event fast-forward; nameplate.c,
the speaker plate), the dialogue log (chatlog.c, linked apart into pool A) and the in-game guide (guide.c in
pool A, guide_page.c for guide.bin) and write them, with their labels and trampolines, into the data.

Not part of the ROM build: build/build.py reads only the JSON this writes. Run it after editing a source or a
label below, then build/refresh_manifest.py (needs LLVM clang / ld.lld / llvm-objcopy / llvm-nm; paths
overridable with $LLVM_BIN / $LLD):

    python data/patches/qol/build_cave.py /path/to/jp-rom.nds

settings.c (the 設定 screen's rows) is linked over the original functions it replaces, and with it what the cave has no
room for: the frame wait of fastforward.c and fileid.c (files opened by their number).

Writes:
  * data/zh/placements/atlas_tail_labels.json: the page labels, one entry each with key "cheat_page"
    (surface bank, so every text tool -- term sweeps, glyph moves, coverage -- sees them);
  * data/patches/code_patches.json: the cave body at QOL_CAVE and one entry per trampoline;
  * data/patches/chat_log.json: the dialogue log's code for L.LOG_CODE_RAM (utils/arm9_layout.py puts it in the
    UI bank's autoload copy, after the speaker-plate table);
  * data/patches/guide.json: the guide's resident part for L.GUIDE_CODE_RAM (the same autoload copy) and the page
    code and the GP02's fire scene (nuke_fx.c) utils/guide.py puts into guide.bin;
  * data/patches/battle.json, capture.json, repair.json: battle.c for L.BATTLE_CODE_RAM, capture.c for L.CAPTURE_CODE_RAM
    and repair.c for L.REPAIR_CODE_RAM, the same autoload copy;
  * test/golden/arm9_allowed_regions.json: the trampoline sites.
The cave entry carries "string_refs" {name: RAM address}; gate cheat_page checks them against the labels.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))

from utils import guide, renderb_names as RN  # noqa: E402
from utils.extract import layout as L  # noqa: E402

LLVM = Path(os.environ.get('LLVM_BIN', '/opt/homebrew/opt/llvm/bin'))
LLD = os.environ.get('LLD', '/opt/homebrew/bin/ld.lld')
CAVE_LO, CAVE_HI = L.QOL_CAVE
CAVE = 0x02000000 + CAVE_LO

SOURCES = ('cheat.c', 'fastforward.c', 'nameplate.c', 'chatlog.c', 'guide.c', 'guide_page.c', 'nuke.c', 'nuke_fx.c', 'saveslots.c',
           'settings.c', 'fileid.c', 'battle.c', 'capture.c', 'repair.c')

LABELS = {
    'TITLE': '金手指',
    'HINT': 'SELECT键打开金手指',
    'L0': '补给点保持最大', 'L1': '全部部件99件', 'L2': '我方SP不减', 'L8': '我方弹药无限', 'L3': '我方无限行动',
    'L4': '经验值倍率', 'L5': '补给点收入倍率', 'L6': '捕获必定成功', 'L7': 'GP02核弹可用',      # page 1 rows, in this order (s_cheats)
    'OFF': '关', 'ON': '开',                                              # OFF, ON: indexed by the toggle
    'M1': '1倍', 'M2': '2倍', 'M3': '3倍', 'M5': '5倍',                   # indexed by the multiplier choice
    'FOOT': 'B键返回', 'FOOT2': '存档时保存', 'FOOT3': '方向键更改',
    'TITLE2': '隐藏要素',
    'PG1': '（LR）1／3', 'PG2': '（LR）2／3', 'PG3': '（LR）3／3',          # indexed by the page
    'G0': 'EV／资料全开', 'G1': 'SP模式', 'G8': '直接进第三路线',                # page 2 rows, in this order
    'G2': '已通关A线', 'G3': '已通关B线',
    'G4': '已通关第三路线', 'G5': '已通关SP7', 'G6': '已通关A或B线', 'G7': '索敌次数',
    'N0': '0', 'N1': '1', 'N2': '2', 'N3': '3', 'N4': '4', 'N5': '5', 'N6': '6', 'N7': '7',  # search count
    'TITLE3': '隐藏角色与觉醒',
    'P0': '巴尼·克莉丝', 'P1': '施泰纳队', 'P2': '天田士郎·爱娜', 'P3': '零·蕾拉',
    'P4': '西玛', 'P5': '西格·蜜安', 'P6': '爱玛', 'P7': '普露',
    'P8': '卡多·凯利', 'P9': '村雨凤', 'P10': '瑟拉', 'P11': '普露兹',
    'P12': '蒙夏等三人', 'P13': '迪安娜', 'P14': '菲尔', 'P15': '哈曼',
    'P16': '夏亚', 'P17': '多蒙', 'P18': '卡洛德', 'P19': '蒂珐',
    'P20': '奥尔加等四人', 'P21': '东方不败', 'P22': '倒X', 'P23': '捷度觉醒',
    'P24': '卡缪觉醒', 'P25': '卡缪真觉醒', 'P26': '西格攻击模式', 'P27': '希罗ZERO系统',
    'P28': '卡洛德卫星加农炮', 'P29': '罗兰月光蝶',                                     # P0..P29: page 3 rows (s_done order)
    'NO': '未获得', 'CHT': '金手指', 'YES': '已获得',                       # page 3 values: I_NO + cheated, I_YES
    'C1': '该敌机不能捕获', 'C2': '不能捕获：本关已达40台',                      # C1, C2: capture.c's reasons
}

CHEAT_WHY = ('QoL cheat (金手指 page row, off by default; the cave reads its toggle byte at 0x0227E2C8+n on every '
             'call, so with the toggle off the original behaviour is unchanged). ')

# (file offset, cave symbol, what, why): each replaces one 4-byte Thumb `bl` (or two 16-bit instructions)
TRAMPOLINES = [
    (0x16DEC, 'Qol_Frame',
     "金手指: Sys_WaitVBlank's NNS_SndMain call -> Qol_Frame (sound, then the per-frame cheat effects)",
     CHEAT_WHY + "Sys_WaitVBlank (0x02016DE0) runs once per frame on the main thread. Qol_Frame makes the replaced "
     "NNS_SndMain call, then: 补给点保持最大 writes 999999 to 0x0227CCBC; 全部部件99件 writes 99 to the 40 part "
     "counters at 0x0227CDDC; 我方SP不减 (map only, g_InBackstage == 0) sets tension 99 for the pilot of every "
     "placed army-0 map unit; 我方弹药无限 (same units) keeps the ammo of all six weapons at the weapon's maximum."),
    (0x50910, 'Qol_ConfigFrame',
     "設定: loop-end Cursor_PalFlashMain call -> Qol_ConfigFrame: hint on BG3, SELECT opens the 金手指 page",
     "QoL cheat page (user request 2026-12-07 「做第二页」: a second settings page). BstgConfig_Main (0x020506D8) "
     "serves the base and the map START menu; its BG3 (screen base 0x1E) stays empty. The detour makes the "
     "replaced Cursor_PalFlashMain(r0) call, draws the hint 「SELECT键打开金手指」 on BG3 when its first cell is "
     "empty, and on a SELECT press runs its own page loop (BG3 text, chars from tile 0x200; BG2 option rows 3-23 "
     "saved, blanked and restored; cursor OBJ hidden), then returns to the 設定 loop. Settings are bytes in the "
     "system save record padding (0x0227E2C8 = g_SaveSystem+0xB0): the loader reads the record raw and "
     "Save_BuildSystemRecord rebuilds it in place, so they persist with the next save."),
    (0x5091C, 'Qol_ConfigExit',
     "設定: exit Fade_OutType(2) call -> Qol_ConfigExit (clears the hint layer)",
     "The 設定 hint lives on BG3 map 0x0600F000; the next screen may not rewrite that block, so the exit detour "
     "makes the replaced Fade_OutType(2) call and then clears the 2 KB map."),
    (0x19088, 'Cheat_EndActionMapStat',
     "金手指 我方无限行动: Unit_TeamEndAction's Unit_GetMapStat call -> cave",
     CHEAT_WHY + "Unit_TeamEndAction (0x02019074) is the only writer of MapUnit.flags bit1 (acted); it sets the bit "
     "only when Unit_GetMapStat(uid) == 1. The cave returns 0 for army-0 units, so they stay ready; icon refresh, "
     "trigger 3 and the awakening check run as before. The phase never auto-ends (START menu only)."),
    (0x198C4, 'Cheat_CaptureRoll',
     "金手指 捕获必定成功: MapS_CaptureExecute's Rand_Range(100) call -> cave",
     CHEAT_WHY + "MapS_CaptureExecute (0x02019890) fails when rate == 0 or roll >= rate. The cave still draws the "
     "random number, then returns 0, so every capture with rate >= 1 succeeds; rate 0 (flag 0x40, 40 captures) "
     "still fails and Unit_CanBeCaptured's eligibility rules are untouched."),
    (0x5E428, 'Cheat_ExpBattleHook',
     "金手指 经验值倍率 (battle): BtlSim_DistributeExp's Pilot_GetClass call -> cave",
     CHEAT_WHY + "At 0x0205E428 r4 holds this pilot's battle EXP (after the /10 and long-range 7/10 steps) and r0 = "
     "r6 = pilot; the commander x2 and the 1..9999 clamp follow. The cave multiplies r4 by 1/2/3/5 for army-0 "
     "pilots, then makes the replaced Pilot_GetClass call."),
    (0x187D2, 'Cheat_ExpClearHook',
     "金手指 经验值倍率 (stage clear): Stage_GiveClearRewards' Pilot_GetClass call -> cave",
     CHEAT_WHY + "At 0x020187D2 r6 holds the stage's base clear EXP (StageInfo +4) before the commander x2 and the "
     "event-EXP pool are added, r0 = pilot. The cave multiplies r6 (event EXP stays x1), then makes the replaced "
     "call; the 9999 clamp follows."),
    (0x1885C, 'Cheat_IncomeHook',
     "金手指 补给点收入倍率: Stage_GiveClearRewards' `ldr r1,[r7,#8]; adds r0,r0,r1` -> cave",
     CHEAT_WHY + "Stage-clear supply income (StageInfo +8) is the only battle-side income (no code pays per kill). "
     "The cave returns points + income x 1/2/3/5 in r0; r1 is reloaded by the next instruction and the original "
     "999999 clamp follows. Script 14:4B and 処分 sales are not multiplied."),
    (0x106DC, 'Nuke_DisabledHook',
     "金手指 GP02核弹可用: Unit_CanUseWeapon's Weapon_IsDisabled call -> pool A (nuke.c)",
     CHEAT_WHY + "User request 2026-12-20 「我们能否加到金手指打开」. The atomic bazooka of the GP02 (mecha 19..21, weapon slot "
     "2) has the weapon table's disabled byte set, which this call alone reads. With the row on, the hook reports it "
     "enabled for units of army 0; enemies keep it disabled. Every other weapon goes through the replaced call. The "
     "weapon had no animation record either: data/zh/files/system/21e.json."),
    (0x69222, 'Nuke_Fire',
     "金手指 GP02核弹可用: fire effect 0x3D's call -> pool A (nuke.c)",
     CHEAT_WHY + "User request 2026-12-22 「先试改动画」「机体朝向不对」「我们仅当是卡多时才有cut-in」. The atomic bazooka borrows the "
     "record of Divinidad's nuclear missile, effect 0x3D. When the player's GP02 fires, Nuke_Fire loads the story "
     "event's scene (nuke_fx.c) out of guide.bin and runs it; every other unit gets the replaced call."),
    (0x1396, 'Cheat_NewSpecialGame',
     "特殊模式: Proc_NewGameSpecial's Flag_SetGlobal(0x14, 1) call -> cave (marks of a first ending)",
     "QoL (user request 2026-12-16, player report of a \"false second playthrough\"). The title offers the special "
     "game on an empty save (0x86D04), but the original reaches it only after an ending, with story flags 0x15 or "
     "0x16 and 0x53 set. Without 0x53 the choice to 07B (STG06 / STGX2) never appears. The cave makes the replaced "
     "call, sets 0x15 when neither 0x15 nor 0x16 was inherited, and sets 0x53. The 金手指 SP模式 row does the same "
     "when it is turned on; turning it off leaves the marks (they have their own rows)."),
    (0x8604E, 'Fix_ApplyFormation',
     "读档: Save_ApplyCommonBody's Save_ApplyFormation call -> cave (drop owned slots with a bad mecha id)",
     "Game/save bug guard (user request 2026-12-11 「加上检查」). A player save carried owned slot 21 = mecha "
     "0x97EF (CRC valid, re-saved ever since; origin not reproducible from the save). BackStage_Main then calls "
     "Mecha_GetVariant(0x97EF), which reads g_Mecha (0x020B94BC, stride 0xD8, ids 1..0x2A3) ~8 MB past RAM: a "
     "data abort on accurate emulators, likely on hardware. Save_ApplyCommonBody (0x02085FFC, shared by the "
     "BackStage and map records) applies the owned slots, then the formation rows. The cave makes the replaced "
     "Save_ApplyFormation call, then empties every owned slot whose mecha id is above 0x2A3 and removes it from "
     "the formation rows (members closed up; a battleship slot clears its row), as Formation_RemoveSlot / "
     "Roster_RemoveShip do. Valid saves are untouched."),
]

FAST_WHY = ('QoL event fast-forward (user request 2026-12-16 「先暂时只做快进，放到2.1」): while R + A are held during an '
            'event the script plays at 4x speed and the text pages turn by themselves; no instruction is skipped. ')
FAST_RUN = FAST_WHY + ('The cave notes that an event script is running, makes the replaced VM_Run call and clears the '
                       'note; outside events R + A do nothing.')
FAST_TALK = FAST_WHY + ('Talk window of the {0}. While the keys are held the page is drawn at once and is not held; '
                        'otherwise the replaced call is made. The choice menu runs with fast-forward off.')
TRAMPOLINES += [
    (0x16DE8, 'Fast_WaitVBlank',
     "快进: Sys_WaitVBlank's OS_WaitIrq call -> cave",
     FAST_WHY + "Sys_WaitVBlank (0x02016DE0) is where every frame of the game waits. Three frames out of four (with "
     "游戏速度 2 倍, settings.c: every second frame, everywhere) do the VBlank handler's work at once instead of waiting; Qol_Frame leaves those out, so the sound driver keeps its "
     "60 calls a second. The event VM stack (0x022923F0, 0x4000 bytes, unchecked) is kept below its half: the "
     "scripts' wait-for-SE loop leaves words on it every turn."),
    (0x2D69C, 'Fast_RunEvent', "快进: Stage_RunVMScript's VM_Run call -> cave", FAST_RUN),
    (0x2D6FA, 'Fast_RunEvent', "快进: EvView_RunScript's VM_Run call -> cave", FAST_RUN),
    (0x2D774, 'Fast_RunEvent', "快进: EvView_RunMapEventScript's VM_Run call -> cave", FAST_RUN),
    (0x2D7EE, 'Fast_RunEvent', "快进: Event_RunBackStageScript's VM_Run call -> cave", FAST_RUN),
    (0x2D988, 'Fast_RunEvent', "快进: Event_Run's VM_Run call -> cave", FAST_RUN),
]
for _base, _speed, _choice, _key, _wait in (('map events', 0x2BB8A, 0x2BC1C, 0x2BC38, 0x2BC48),
                                            ('BackStage events', 0x651B8, 0x6525A, 0x65276, 0x65286)):
    TRAMPOLINES += [
        (_speed, 'Fast_TextSpeed', f"快进: {_base}, Config_GetTextSpeed call -> cave", FAST_TALK.format(_base)),
        (_choice, 'Fast_Choice', f"快进: {_base}, choice menu call -> cave", FAST_TALK.format(_base)),
        (_key, 'Fast_WaitKey', f"快进: {_base}, page key wait call -> cave", FAST_TALK.format(_base)),
        (_wait, 'Fast_WaitFrames', f"快进: {_base}, timed page wait call -> cave", FAST_TALK.format(_base)),
    ]


PLATE_WHY = ('Speaker plate of the story dialogue and the battle quotes in the 12x12 dialogue font (user request 2026-12-17 「人名我们也回归'
             '原来的大字，加宽那个条，只改中文」；战斗台词 2026-12-22 「改成大字」): 9 characters of 12 px on a 14-cell plate. '
             'Chinese editions only; build/en/build_rom.py restores the JP plate. ')
PLATE = [
    (0x2BDCC, 'Plate_CommitName', "对白名牌: MsgWin_DrawText's TextWork_CommitMain(&name) call -> cave",
     PLATE_WHY + "The window draws the name in the 8 px font on a 10-cell surface as before; the cave draws the same "
     "name again from the atlas cells of the table at L.PLATE_MAP_RAM and sends a 14-cell surface to OBJ VRAM."),
] + [(off, 'Plate_DrawFrame', f"对白名牌: {where} plate frame BgMap_CopyRectAttr call -> cave",
      PLATE_WHY + "The cave makes the replaced call, then moves the frame's right edge 4 cells to the right.")
     for off, where in ((0x2BB7C, 'Talk_Open'), (0x2C034, 'window style 6'), (0x2C1CE, 'window style 3'),
                        (0x2C29C, 'window style 2'), (0x2C38E, 'window style 1'), (0x651AA, 'BtlTalk_Open'),
                        (0x65404, 'BtlMsgWin_Open'))]
TRAMPOLINES += PLATE
PLATE_TILES = ('The 14-cell name surface takes 28 OBJ tiles from the window base 780 instead of 20, so the body text '
               'moves from 800..907 to 808..915 and the page / choice cursor from 912 to 916. ')
# (file offset, new bytes, what, why): data edits that go with the two caves
PLATE_EDITS = [
    (0x2BD2E, '1c31', '对白名牌: body text tile base +0x14 -> +0x1C (MsgWin_DrawText)', PLATE_TILES),
    (0x2BED2, '0e22', '对白名牌: name sprite width 10 -> 14 cells (MsgWin_Open)', PLATE_TILES),
    (0x2BEF6, '1c30', '对白名牌: body sprite tile base +0x14 -> +0x1C (MsgWin_Open)', PLATE_TILES),
    (0x652E4, '0e22', '对白名牌: name sprite width 10 -> 14 cells (BtlMsgWin_Open)', PLATE_TILES),
    (0x65308, '1c30', '对白名牌: body sprite tile base +0x14 -> +0x1C (BtlMsgWin_Open)', PLATE_TILES),
    (0x2BA38, '94030000', '对白名牌: choice cursor OBJ tile 912 -> 916', PLATE_TILES),
    (0x2BB00, '94030000', '对白名牌: page cursor OBJ tile 912 -> 916', PLATE_TILES),
]
PLATE_SITES = {p[0] for p in PLATE + PLATE_EDITS}

SET_WHY = ('設定 row 对话姓名 大 / 小 (user request 2026-12-24 「能否给姓名版的大/小字增加选项切换」, 「放进設定主画面」): the speaker '
           'plate in 12 px or as the JP one (nameplate.c), kept in the system record\'s byte 0x0227E2D5. '
           'data/patches/qol/settings.c. Chinese editions only. Row 游戏速度 1 倍 / 2 倍 (user request 2027-01-02 「做进四个版本」), '
           'every edition: byte 0x0227E2D7, fastforward.c. English has one row less (Set_English, "en_hex"). ')
SET_CODE = (0x509C8, 0x51370)   # BstgConfig_ChangeValue, _DrawRowCursor, _DrawValues: dead once these calls are moved
SETTINGS = [
    (0x50788, 'Set_InitBg', '設定姓名大小: BstgConfig_InitBg call -> Set_InitBg', SET_WHY + 'Notes the value on entry.'),
    (0x50806, 'Set_Cancel', "設定姓名大小: B's last restore, Config_SetOwnBattleAnim call -> Set_Cancel",
     SET_WHY + 'Gives back the value on entry too; takes the work in r0 (0x50804).'),
] + [(off, sym, f'設定姓名大小: {old} call -> {sym}', SET_WHY + 'The table-driven copy of the replaced function.')
     for off, sym, old in ((0x5078E, 'Set_DrawValues', 'BstgConfig_DrawValues'),
                           (0x508DA, 'Set_DrawValues', 'BstgConfig_DrawValues'),
                           (0x50794, 'Set_DrawRowCursor', 'BstgConfig_DrawRowCursor'),
                           (0x508E0, 'Set_DrawRowCursor', 'BstgConfig_DrawRowCursor'),
                           (0x508FA, 'Set_DrawRowCursor', 'BstgConfig_DrawRowCursor'),
                           (0x5081A, 'Set_ChangeValue', 'BstgConfig_ChangeValue'),
                           (0x5086A, 'Set_ChangeValue', 'BstgConfig_ChangeValue'))]
TRAMPOLINES += SETTINGS
SET_LAST = 'BstgConfig_Main: 決定 is row 9 (English: 8), not 7. '
SET_EDITS = [
    (0x50804, 'c046', '設定姓名大小: the load of the saved own-battles value left to Set_Cancel (nop)', SET_WHY),
    (0x5082E, '0929', '設定姓名大小: A on row 9 decides', SET_WHY + SET_LAST),
    (0x5083C, '0929', '設定姓名大小: A wraps after row 9', SET_WHY + SET_LAST),
    (0x5089C, '0920', '設定姓名大小: up from the first row goes to row 9', SET_WHY + SET_LAST),
    (0x508AE, '0929', '設定姓名大小: down wraps after row 9', SET_WHY + SET_LAST),
]
SET_SITES = {p[0] for p in SETTINGS + SET_EDITS} | {SET_CODE[0]}
SET_EN = {off: '08' + new[2:] for off, new, *_ in SET_EDITS[1:]}     # the English screen's row count
FILE_WHY = ('FS_OpenFile searches the directory by name, entry by entry; File_Find (data/patches/qol/fileid.c) gives the id of a '
            '"%x.bin" from its number, other names go to the replaced function. Gate file_id_lookup. ')
TRAMPOLINES += [(0xA2580, 'File_Find', '文件查找: FS_ConvertPathToFileID call -> File_Find', FILE_WHY)]


LOG_WHY = ('Dialogue log (user request 2026-12-17 「对白记录」, keys 「用 SELECT」): SELECT during a story message opens '
           'the last 128 messages, names (12 px in Chinese, as the plate draws them) in light blue / pink by speaker change, B closes '
           '(data/patches/qol/chatlog.c, code at L.LOG_CODE_RAM, state at L.LOG_STATE_RAM). All editions (English '
           '2026-12-21 「按 SELECT 可以回看要补其他语言」: the English names as its JP plate draws them). ')
LOG = [
    (0x2BB82, 'Log_Message', "对白记录: Talk_Open's Text_LoadFontPalObj(15) call -> pool A",
     LOG_WHY + "Made once per message right before the text is typed, with g_VMContext.pc at the text: the log notes "
     "the address, the speaker and whether a choice follows, then makes the replaced call."),
    (0x651B0, 'Log_Message', "对白记录: BtlTalk_Open's Text_LoadFontPalObj(15) call -> pool A",
     LOG_WHY + "The BackStage / battle-scene copy of Talk_Open; as above."),
    (0x2BB3C, 'Log_Block', "对白记录: Talk_Open's Talk_DrawBlock call -> pool A",
     LOG_WHY + "Frameless text (flags bit 1): one log entry per two lines, then the replaced call."),
    (0x6516A, 'Log_BtlBlock', "对白记录: BtlTalk_Open's BtlTalk_DrawBlock call -> pool A",
     LOG_WHY + "The BackStage / battle-scene copy; as above."),
] + [(off, 'Log_FrameEnd', f"对白记录: {where} Event_FrameEnd call -> pool A",
      LOG_WHY + "The replaced call ends the frame; then SELECT opens the log (none of these callers reads SELECT). "
      "Not while the message goes on by itself (flags bit 2).")
     for off, where in ((0x2BA0C, "MsgWin_ChoiceMenu's"), (0x2BA80, "MsgWin_AutoWait's"),
                        (0x2BAC2, "MsgWin_WaitKey's"), (0x2BBD2, "Talk_Open's typing loop"))] + [
    (0x651EE, 'Log_BtlFrameEnd', "对白记录: BtlTalk_Open's typing loop BtlMsg_FrameEnd call -> pool A",
     LOG_WHY + "As Log_FrameEnd. Here SELECT (like Up) also shows the rest of the line at once, as it always did."),
]
TRAMPOLINES += LOG
LOG_SITES = {p[0] for p in LOG}

GUIDE_WHY = ('In-game guide (user request 2026-12-20 「把内置攻略正式合入 fork，四个版本都做」): 攻略, the fifth item of '
             'the map START menu, shows what the running stage and route still offer. The menu art has a drawn but '
             'unused fifth item (full map, layouts 9 / 16), now labelled 攻略 (battle_system_menu.json). Resident part '
             'data/patches/qol/guide.c at L.GUIDE_CODE_RAM; the page itself is in the ROM file guide.bin. All editions. ')
TRAMPOLINES += [(off, 'Guide_MenuDraw', '攻略: MapSysMenu_Draw call -> pool A',
                 GUIDE_WHY + 'Makes the replaced call, then draws the START page again with five items.')
                for off in (0x1712A, 0x17178, 0x171CC, 0x17244, 0x17298, 0x176C8)]
# (file offset, new bytes, what, why)
GUIDE_EDITS = [
    (0x17102, '0521', '攻略: START menu wraps over 5 items (up)', GUIDE_WHY),
    (0x17152, '0521', '攻略: START menu wraps over 5 items (down)', GUIDE_WHY),
    (0x171E4, '0520', '攻略: the SELECT page\'s handlers start at index 5', GUIDE_WHY),
]
GUIDE_TABLE = 0x17300       # MapSysMenu_Proc's literal: the handler table (JP 0x0216B8B4) -> Guide_Handlers

SAVE_WHY = ('Nine save slots (user request 2026-12-21 「先做 9 位翻页版」): the save and load screens show three pages of the '
            'original three cards (L / R or LEFT / RIGHT, or UP / DOWN past the first / last card). Logical slots 0..2 '
            'and 4..9, the system record stays slot 3, so saves of the original game read unchanged. data/patches/qol/'
            'saveslots.c: the core (Svc_*) over the dead original summary / scan functions 0x02085AD8..0x02085D48, the '
            'screen (Svu_*) in pool A after the guide. All editions. ')
SAVE_CORE = (0x85AD8, 0x85D48)  # Save_ReadSlotSummaryAll .. Save_IsValidMagic: dead once these calls are moved
TRAMPOLINES += [
    (0x84E82, 'Svc_ReadCards', "9存档位: SaveMenu_ReadCards' Save_ReadSlotSummaryAll call -> Svc_ReadCards",
     SAVE_WHY + 'The three cards of the shown page, read as the original reads its three.'),
    (0x858C0, 'Svc_GetLatest', "9存档位: Save_LoadSystemRecord's Save_GetLatestBlock call -> Svc_GetLatest",
     SAVE_WHY + 'The block scan of ten logical slots.'),
    (0x85906, 'Svc_GetLatest', "9存档位: Save_LoadSlot's Save_GetLatestBlock call -> Svc_GetLatest",
     SAVE_WHY + 'The block scan of ten logical slots.'),
] + [(off, 'Svc_ListFree', f"9存档位: {fn}'s Save_ListFreeBlocks call -> Svc_ListFree",
      SAVE_WHY + "Every block but the newest one of each of the ten logical slots, the slot's own newest last.")
     for off, fn in ((0x8599E, 'Save_WriteSystemRecord'), (0x85A12, 'Save_WriteBackstageSlot'),
                     (0x85A84, 'Save_WriteMapSlot'))] + [
    (0x84222, 'Svc_LoadSlot', "9存档位: Save_LoadMenu's Save_LoadSlot(row) call -> Svc_LoadSlot",
     SAVE_WHY + 'The cursor row and the page become the logical slot.'),
    (0x84540, 'Svc_WriteBackstage', "9存档位: Save_SaveMenu's Save_WriteBackstageSlot(row) call -> Svc_WriteBackstage",
     SAVE_WHY + 'The cursor row and the page become the logical slot.'),
] + [(off, 'Svc_WriteMap', "9存档位: Save_SaveMenu's Save_WriteMapSlot(row, sub) call -> Svc_WriteMap",
      SAVE_WHY + 'The cursor row and the page become the logical slot.') for off in (0x84550, 0x8455C)] + [
    (off, 'Svu_DrawCards', '9存档位: SaveMenu_DrawCards call -> Svu_DrawCards',
     SAVE_WHY + 'Makes the replaced call, then draws the page label and, on pages 2 and 3, the number tabs 4..9.')
    for off in (0x84164, 0x84318, 0x8432C, 0x8447C, 0x84602, 0x84616)] + [
    (off, 'Svu_Frame', f"9存档位: {fn}'s Sub_Update call -> Svu_Frame",
     SAVE_WHY + 'Makes the replaced call, then turns the page on L / R / LEFT / RIGHT and when UP / DOWN wrapped.')
    for off, fn in ((0x8437A, 'Save_LoadMenu'), (0x84664, 'Save_SaveMenu'))]


SKIP_WHY = ('START or B, held, leaves a battle scene and goes straight to its result (user request 2026-12-26 「中途跳过动画」「全部开工」). '
            'The battle is computed before its scene; only the picture is cut. data/patches/qol/battle.c at '
            'L.BATTLE_CODE_RAM. All editions. ')
CAP_WHY = ('The unit command menu says why an enemy cannot be captured (user requests 2026-12-26 「不能捕获时说明原因」「必须是捕获能按的时候」): '
           'an enemy ready for capture but barred by the stage, or 40 captures made: 捕获 is listed in grey and choosing it shows '
           'the reason. data/patches/qol/capture.c. All editions. ')
FIX_WHY = 'Repair of an original bug (user request 2026-12-26 「全部开工」), data/patches/qol/battle.c. All editions. '
REPAIR_WHY = 'Repair of an original bug (user request 2026-12-29 「原版bug修复完吧」), data/patches/qol/repair.c. All editions. '
TRAMPOLINES += [(off, 'Skip_Scene', f"跳过战斗: {where} BtlScene_Run call -> pool A",
                 SKIP_WHY + 'Sets the jump back, plays the scene and, when it was left, clears up and shows the result.')
                for off, where in ((0x57C58, "the indirect attack's"), (0x57E66, "the indirect attack's per-target"),
                                   (0x58324, "the battle's"))] + [
    (0x63C92, 'Skip_Check', "跳过战斗: BtlS_WaitFrame's BtlDemo_CheckAbort call -> pool A",
     SKIP_WHY + 'Every frame of a scene: makes the replaced call, then leaves the scene while START is held, or B pressed since the attack began.'),
    (0x63F4A, 'Skip_ResultAnim', "跳过战斗: BtlScene_Run's BtlS_PlayResultAnim call -> pool A",
     SKIP_WHY + 'The end of the scene plays through.'),
    (0x63F64, 'Skip_ResultAnim', "跳过战斗: BtlScene_Run's BtlS_PlayResultAnim call (last target) -> pool A",
     SKIP_WHY + 'The end of the scene plays through.'),
    (0x63F96, 'Skip_ClearState', "跳过战斗: BtlScene_Run's BtlBg_ClearState call -> pool A",
     SKIP_WHY + 'The end of the scene plays through.'),
] + [(off, 'Cap_CanCapture', '捕获原因: MapCmdMenu_Open\'s MapCmd_CanCapture call -> pool A',
      CAP_WHY + 'Lists the command as well when an adjacent enemy meets every rule but flag 0x40, and notes the reason.')
     for off in (0x1DBD0, 0x1DC90)] + [
    (0x1D77E, 'Cap_DrawItem', "捕获原因: MapCmdMenu_DrawList's BgMap_CopyRectAttr call -> pool A",
     CAP_WHY + "The item in the menu art's grey palette."),
    (0x1DEA0, 'Cap_Dispatch', "捕获原因: MapS_CmdMenu's MapCmd_Dispatch call -> pool A",
     CAP_WHY + 'Shows the reason and opens the menu again.'),
    (0x95FFA, 'Fix_AttackHitBonus', "原版修正: BtlCalc_HitModDiff's Pilot_GetAttackHitBonus call -> pool A",
     FIX_WHY + 'The pilot skill 间接攻击命中率 +15% (skill effect 39, value 0xB) was computed and read nowhere; it now counts in '
     'indirect attacks, in the preview and in the roll.'),
    (0x2FFA4, 'Fix_SetSlotField', "原版修正: script 14:90's EvBtlCmd_SetSlotField call -> pool A",
     FIX_WHY + 'An event battle that asks for a weapon the unit does not have shows its first one. The missing one played '
     'stray memory as an animation and hung (stage 10SP, Zechs in a Taurus).'),
    (0x1C574, 'Fix_ScatterX', "原版修正: Unit_AnimSlideTeam's Unit_GetScatterOffsetX call -> pool A",
     FIX_WHY + 'A unit pushed aside by an indirect attack was promised a cell before the attack; the cargo of a ship '
     'destroyed in it could take that cell, and friend and enemy stood on one. It now takes the nearest free cell.'),
    (0x5FA36, 'Fix_RegenSide', "原版修正: BtlSim_BattleStartRegen's test of slot 3 -> pool A",
     REPAIR_WHY + 'In an indirect attack by an enemy the attacker regenerated once for every target and the defenders never '
     'did; now each side does once.'),
    (0x607E, 'Fix_ChooseWeapons', "原版修正: MapAI_ExecuteAttack's MapAI_ChooseTeamWeapons call -> pool A",
     REPAIR_WHY + 'The AI judged its weapons by the kind of the last battle: after an indirect attack or the weapon check '
     'its next normal attack was weighed as an indirect one.'),
    (0x57BC0, 'Fix_NoteLevels', "原版修正: BtlLongRange_Execute's BtlSim_RunLongRange call -> pool A",
     REPAIR_WHY.replace('repair.c', 'capture.c') + 'Notes the levels before an indirect attack for Fix_StartLevels.'),
    (0x57E9C, 'Fix_StartLevels', "原版修正: BtlLongRange_Execute's Team_EndBattleIDCmds call -> pool A",
     REPAIR_WHY.replace('repair.c', 'capture.c') + 'The level-up window after an indirect attack showed only a level gained on the last target team.'),
    (0x2DFBE, 'Fix_ResultPilot', "原版修正: Stage_ApplyResultToRoster's Roster_SetPilot call -> pool A",
     REPAIR_WHY + 'A machine a joining pilot brings at an enhancement level stayed at +0 when the player already owned one '
     '(Strike Rouge, 21B). It is raised, never lowered.'),
    (0x2DE40, 'Fix_ResultState', "原版修正: Stage_ApplyResultToRoster's Pilot_GetStateByScript call -> pool A",
     REPAIR_WHY + 'Zabine, who deserts after SP4A / SP4B / SP4S, stayed in the team and met the player in SP5 as the player\'s own '
     'pilot, unless the save after the stage was loaded. Kincade and Tobia (SP4) and Harry (17A) got their joining '
     'level and state one stage late the same way.'),
    (0x5156, 'Fix_AreaHealRate', "原版修正: MapAI_TryMapIDCmd_AreaHeal's MapAI_EvalTeamHealIDCmd call -> pool A",
     REPAIR_WHY + 'The AI weighed an area repair by the HP of every unit in command range, its enemies too, with a wrong '
     'maximum HP, and as 0 % with nobody there. It now goes by the units the command can heal.'),
    (0x5820E, 'Fix_ConfirmInit', "原版修正: BtlPre_Main's BtlSim_Init call before the confirm screen -> pool A",
     REPAIR_WHY.replace('repair.c', 'capture.c').replace('「原版bug修复完吧」', '「取消“行动封印”，敌人仍不能攻击：修掉」')
     + 'Notes the weapons of both teams for Fix_ConfirmScene.'),
    (0x5821E, 'Fix_ConfirmScene', "原版修正: BtlPre_Main's BtlInfo_Main call -> pool A",
     REPAIR_WHY.replace('repair.c', 'capture.c').replace('「原版bug修复完吧」', '「取消“行动封印”，敌人仍不能攻击：修掉」')
     + 'B on the confirm screen gave the SP of an ID command back but left the enemies it had sealed without action.'),
]
EDIT_WHY = 'Repair of an original bug (user request 2026-12-29 「原版bug修复完吧」). All editions. '
# (file offset, new bytes, what, why)
FIX_EDITS = [
    (0x19842, '092d', '原版修正: capture rate 10 shown as 10, not 0 (cmp r5, #10 -> #9)',
     'Capture_ShowRate drew the tens digit above 10 only. ' + 'User request 2026-12-26 「全部开工」. All editions.'),
] + [
    (off, new, '原版修正: team HP rate of the AI: Unit_GetHP -> Unit_GetMecha before Mecha_GetMaxHP',
     EDIT_WHY + 'The maximum HP was looked up with the current HP as the machine number, so the AI used its repair commands at '
     'full HP or never.') for off, new in ((0x5C74, '0bf078fb'),)] + [
    (off, '5910', '原版修正: suspend save, the phase of a seal / move lock (asrs r1, r3, #3 -> #1)',
     EDIT_WHY + 'The suspend save packs which army set a seal or a move lock above its turns; loading took the wrong bits, so '
     'the lock ran out in the wrong phase.') for off in (0x86274, 0x86284)] + [
    (off, 'e800', "原版修正: Lezun's Geara Doga names her as its pilot (character base id 0 -> 232)",
     EDIT_WHY + "The bonus of a pilot's own machine: mecha 193-195 named nobody.") for off in (0x10D652, 0x10D6B2, 0x10D712)]
# not a repair: a wish of the players
LOOK_EDITS = [
    (0x11AC8, '5402', "配色: Norma's Imperator, grey only until it is upgraded twice (Mecha_GetPaletteFileId, last id 0x255 -> 0x254)",
     'User request 2027-01-02 (player wish: the grey machine that joins after 11SP should be pink again). All editions. The '
     'mecha 0x253-0x255 took the grey palette file 0xA1C; now only 0x253, as it joins, and 0x254, upgraded once. 0x255, upgraded twice, uses the '
     "palette of its own sprite banks, the boss's. Triah (0x250-0x252) has its own test and stays grey."),
]

# the tab digits 4..9 (c34's 1..3 style, 10 rows x 8 px, palette 2: 1 the tab, e the face, d / a the edges)
SAVE_DIGITS = [
    ('1111dee1', '111deee1', '11aeeee1', '11eedee1', '1aea1ee1', '1ee11ee1', '1eeeeee1', '1eeeeee1', '11111ee1',
     '11111ee1'),                                                                                  # 4
    ('1eeeeee1', '1eeeeee1', '1ee11111', '1eededa1', '1eeeeed1', '1111dee1', '1ee11ee1', '1eeadee1', '1deeeed1',
     '1adeeda1'),                                                                                  # 5
    ('1adeeda1', '1deeeed1', '1eea1aa1', '1eededa1', '1eeeeed1', '1eea1ee1', '1ee11ee1', '1eeadee1', '1deeeed1',
     '1adeeda1'),                                                                                  # 6
    ('1eeeeee1', '1eeeeee1', '1111dee1', '1111eea1', '111dee11', '111eea11', '11aee111', '11eed111', '11eea111',
     '11ee1111'),                                                                                  # 7
    ('1adeeda1', '1deeeed1', '1ee11ee1', '1eeadee1', '1adeeda1', '1deeeed1', '1ee11ee1', '1eeadee1', '1deeeed1',
     '1adeeda1'),                                                                                  # 8
    ('1adeeda1', '1deeeed1', '1eeadee1', '1ee11ee1', '1eeadee1', '1deeeee1', '1adedee1', '1aa1aee1', '1deeeed1',
     '1adeeda1'),                                                                                  # 9
]


def digit_row(art: str) -> int:
    """8 pixels as 2-bit codes, pixel 0 in the low bits (saveslots.c Svu_Row: 0..3 = colours 1, a, d, e)"""
    return sum('1ade'.index(c) << (2 * i) for i, c in enumerate(art))


# (file offset, cave symbol, what, why): a Thumb literal word replaced by the cave symbol's address | 1
LITERALS = [
    (0x9B008, 'Cheat_GalleryGate',
     "金手指 EV/图鉴全开: the GBA-link gate 0x0209B004's literal (Gba_GetLinkState) -> cave",
     "QoL cheat (金手指 page 2 row, user request 2026-12-14 「EV/图鉴全开」; off by default). 0x0209B004 is "
     "`ldr r3,[pc,#0]; bx r3` with the literal 0x020324DD (Gba_GetLinkState): the game's own all-galleries bypass "
     "for a linked GBA cartridge. Its five callers are the EV viewer's visibility check and the count / visibility "
     "checks of the character and mecha profiles (docs: sdgundam/docs/collector-mode.md). The literal now points "
     "at Cheat_GalleryGate, which returns 1 when the toggle byte 0x0227E2CF is set and otherwise tail-calls "
     "Gba_GetLinkState, so with the toggle off the behaviour is unchanged. The seen bits (0x0227CD68 / CE04 / "
     "CE2C) are never written."),
]

# (file offset, cave symbol, what, why): `ldr r3,[pc,#0]; bx r3; .word symbol | 1` over the start of a function
# the cave replaces as a whole (4-byte aligned)
JUMPS = [
    (0x838B8, 'Svc_AnyValid',
     "9存档位: Save_AnySlotValid (the title's continue test) -> Svc_AnyValid",
     SAVE_WHY + "The title's continue item is lit when any of the nine save slots has a record (the original read the "
                "three cards; a read error is still returned as it is). The rest of the replaced function is never "
                "reached."),
    (0x2EE70, 'Fast_Dispatch',
     "快进: EventCmd_Dispatch (native command 14:xx) -> cave",
     FAST_WHY + "The commands that open a screen the player works with (14:A2, AC..AF, D6..D8) run with "
     "fast-forward off. EventCmd_Dispatch (0x0202EE70) is called by VM_Run only; the detour sits here because the "
     "VM region 0x32060..0x324A0 stays byte-identical (gate stage_script_integrity). The rest of the replaced "
     "function is never reached."),
]


def bl(src: int, dst: int) -> str:
    off = dst - (src + 4)
    assert -(1 << 22) <= off < (1 << 22) and off % 2 == 0
    off >>= 1
    hi = 0xF000 | ((off >> 11) & 0x7FF)
    lo = 0xF800 | (off & 0x7FF)
    return hi.to_bytes(2, 'little').hex() + lo.to_bytes(2, 'little').hex()


def bl_target(src: int, code: bytes) -> int | None:
    """the address a Thumb `bl` at src calls; None for other instructions"""
    hi, lo = int.from_bytes(code[:2], 'little'), int.from_bytes(code[2:4], 'little')
    if hi >> 11 != 0x1E or lo >> 11 != 0x1F:
        return None
    off = (hi & 0x7FF) << 12 | (lo & 0x7FF) << 1
    return src + 4 + (off - 0x800000 if off & 0x400000 else off)


def jp_arm9(rom: str) -> bytes:
    import ndspy.codeCompression
    import ndspy.rom
    return ndspy.codeCompression.decompress(ndspy.rom.NintendoDSRom.fromFile(rom).arm9)


def _dump(path: Path, doc: dict, raw: str):
    indent = 1 if raw.startswith('{\n "') else 2
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=indent) + '\n', encoding='utf-8')


def place_labels() -> dict[str, int]:
    """Put LABELS into atlas_tail_labels.json (re-encoding changed ones, appending new ones); return RAM addrs."""
    p = ROOT / 'data/zh/placements/atlas_tail_labels.json'
    raw = p.read_text(encoding='utf-8')
    doc = json.loads(raw)
    base, end = int(doc['file_offset'], 16), int(doc['end'], 16)
    mine = {e['cheat_page']: e for e in doc['entries'] if 'cheat_page' in e}
    for name in list(mine):
        if name not in LABELS:
            doc['entries'].remove(mine.pop(name))
    for name, text in LABELS.items():
        e = mine.get(name)
        if e is not None and e['text'] == text:
            continue        # its payload is renderB by now (build/encode_renderb_names.py): keep the slot
        payload = RN.encode(text) + b'\0'      # raises on a character without a name glyph: see AGENTS.md
        if e is not None:
            doc['entries'].remove(e)
        used = max((int(x['offset'], 16) + len(x['payload_hex']) // 2 for x in doc['entries']), default=0)
        e = {'offset': f'0x{used:X}', 'text': text, 'payload_hex': payload.hex(), 'cheat_page': name}
        assert base + used + len(payload) <= end, 'atlas_tail_labels full'
        doc['entries'].append(e)
        mine[name] = e
    _dump(p, doc, raw)
    return {name: 0x02000000 + base + int(e['offset'], 16) for name, e in mine.items()}


def compile_cave(tmp: Path, addrs: dict[str, int]) -> tuple[dict[str, bytes], dict[str, int]]:
    """section bytes {text, chatlog, guide, guidepage, nukefx, savecore, saveui, settings, battle, capture, repair} and the symbols"""
    (HERE / 'guide_ui.h').write_text(
        '/* generated by build_cave.py from utils/guide.py: the strings guide_page.c names */\nenum { '
        + ', '.join('U_' + k.upper() for k in guide.UI) + ' };\n', encoding='utf-8')
    (HERE / 'strings.h').write_text(
        '/* generated by build_cave.py: label addresses in data/zh/placements/atlas_tail_labels.json */\n'
        + ''.join(f'#define I_{k} {i} /* {LABELS[k]} */\n' for i, k in enumerate(LABELS))
        + '#ifdef NO_LABEL_TABLE                 /* saveslots.c: the table cheat.c defines */\n'
        + 'extern const u8* const volatile s_str[];\n#else\nconst u8* const volatile s_str[] = {\n'
        + ''.join(f'    (const u8*)0x{addrs[k]:08X},\n' for k in LABELS) + '};\n#endif\n',
        encoding='utf-8')
    (HERE / 'saveslots_digits.h').write_text(
        '/* generated by build_cave.py from SAVE_DIGITS: the number tabs 4..9 of the save cards */\n'
        'static const u16 svu_digits[6][10] = {\n'
        + ''.join('    {' + ', '.join(f'0x{digit_row(r):04X}' for r in art) + '},\n' for art in SAVE_DIGITS)
        + '};\n', encoding='utf-8')
    elf = tmp / 'qol.elf'
    rams = {k: getattr(L, k) for k in ('LOG_STATE_RAM', 'LOG_STATE_END', 'GUIDE_HEAD', 'GUIDE_WORK_RAM', 'GUIDE_FILE_RAM',
                                       'GUIDE_SAVE_RAM', 'GUIDE_STAGE_RAM', 'GUIDE_PROGRESS_RAM', 'NUKE_FX_RAM',
                                       'NUKE_HEAD_WORD')}
    rams['GUIDE_PAGE_RAM'] = L.GUIDE_FILE_RAM + L.GUIDE_HEAD
    objs = []
    for src in SOURCES:
        objs.append(str(tmp / (src + '.o')))
        subprocess.run([str(LLVM / 'clang'), '--target=thumbv5te-none-eabi', '-mcpu=arm946e-s', '-mthumb', '-Os',
                        *(f'-D{k}={v:#x}' for k, v in rams.items()),
                        '-ffreestanding', '-fno-builtin', '-nostdlib', '-ffunction-sections', '-fdata-sections',
                        '-fno-unwind-tables', '-fno-asynchronous-unwind-tables', '-mno-unaligned-access', '-Wall',
                        '-Werror', '-c', str(HERE / src), '-o', objs[-1]], check=True)
    subprocess.run([LLD, '-T', str(HERE / 'qol.ld'), '--gc-sections', '--fatal-warnings', *objs, '-o', str(elf)], check=True)
    parts = {}
    for sec in ('text', 'chatlog', 'guide', 'guidepage', 'nukefx', 'savecore', 'saveui', 'settings', 'battle', 'capture',
                'repair'):
        out = tmp / f'{sec}.bin'
        subprocess.run([str(LLVM / 'llvm-objcopy'), '-O', 'binary', '-j', f'.{sec}', str(elf), str(out)], check=True)
        parts[sec] = out.read_bytes()
        parts[sec] += bytes(-len(parts[sec]) % 4)
    syms = {}
    for line in subprocess.check_output([str(LLVM / 'llvm-nm'), '-n', str(elf)], text=True).splitlines():
        p = line.split()
        if len(p) == 3 and p[1] in 'TtDdBbRr':
            syms[p[2]] = int(p[0], 16)
    return parts, syms


def main() -> None:
    jp = jp_arm9(sys.argv[1])
    addrs = place_labels()
    with tempfile.TemporaryDirectory() as t:
        parts, syms = compile_cave(Path(t), addrs)
    settings = parts['settings']
    assert min(a for k, a in syms.items() if k.startswith('Set_')) == 0x02000000 + SET_CODE[0]
    assert SET_CODE[0] + len(settings) <= SET_CODE[1], hex(len(settings))
    body, log, resident, page, fx, core, sui = (parts[k] for k in ('text', 'chatlog', 'guide', 'guidepage', 'nukefx',
                                                                  'savecore', 'saveui'))
    sui_syms = {k: a for k, a in syms.items() if L.SAVE_UI_RAM <= a < L.SAVE_UI_END}
    assert min(sui_syms.values()) == L.SAVE_UI_RAM and L.SAVE_UI_RAM + len(sui) <= L.SAVE_UI_END, hex(len(sui))
    assert syms['Svc_ListFree'] >= 0x02000000 + SAVE_CORE[0] and SAVE_CORE[0] + len(core) <= SAVE_CORE[1], hex(len(core))
    battle, capture, repair = parts['battle'], parts['capture'], parts['repair']
    battle_syms = {k: a for k, a in syms.items() if L.BATTLE_CODE_RAM <= a < L.BATTLE_CODE_END}
    capture_syms = {k: a for k, a in syms.items() if L.CAPTURE_CODE_RAM <= a < L.CAPTURE_CODE_END}
    repair_syms = {k: a for k, a in syms.items() if L.REPAIR_CODE_RAM <= a < L.REPAIR_CODE_END}
    for code, cs, lo, hi in ((battle, battle_syms, L.BATTLE_CODE_RAM, L.BATTLE_CODE_END),
                             (capture, capture_syms, L.CAPTURE_CODE_RAM, L.CAPTURE_CODE_END),
                             (repair, repair_syms, L.REPAIR_CODE_RAM, L.REPAIR_CODE_END)):
        assert min(cs.values()) == lo and lo + len(code) <= hi, hex(len(code))
    # data symbols come without the Thumb bit; the guide's two parts by their ranges
    guide_syms = {k: a for k, a in syms.items() if L.GUIDE_CODE_RAM <= a < L.GUIDE_CODE_END}
    page_syms = {k: syms.pop(k) for k, a in list(syms.items()) if a >= L.GUIDE_FILE_RAM}
    assert min(guide_syms.values()) == L.GUIDE_CODE_RAM and L.GUIDE_CODE_RAM + len(resident) <= L.GUIDE_CODE_END, len(resident)
    assert page_syms['Guide_Page'] == L.GUIDE_FILE_RAM + L.GUIDE_HEAD
    assert page_syms['Nuke_FireScene'] == L.NUKE_FX_RAM and L.NUKE_FX_RAM + len(fx) <= L.NUKE_FX_END, hex(len(fx))
    assert syms['Qol_Frame'] == CAVE and CAVE_LO + len(body) <= CAVE_HI, (hex(len(body)), syms.get('Qol_Frame'))
    log_syms = {k: a for k, a in syms.items() if L.LOG_CODE_RAM <= a < L.LOG_CODE_END}
    assert min(log_syms.values()) == L.LOG_CODE_RAM and L.LOG_CODE_RAM + len(log) <= L.LOG_CODE_END, hex(len(log))
    assert all(a < L.BATTLE_CODE_RAM for k, a in syms.items()
               if k not in log_syms and k not in guide_syms and k not in sui_syms and k not in battle_syms
               and k not in capture_syms and k not in repair_syms and a >= CAVE)
    for name, a in addrs.items():
        assert a.to_bytes(4, 'little') in body, f'label {name} not referenced by the cave'
    pj = ROOT / 'data/patches/code_patches.json'
    raw = pj.read_text(encoding='utf-8')
    d = json.loads(raw)
    entries = d['entries']
    by_off = {int(e['file_offset'], 16): e for e in entries}
    rg = ROOT / 'test/golden/arm9_allowed_regions.json'
    rraw = rg.read_text(encoding='utf-8')
    regions = json.loads(rraw)
    known = {int(r['lo'], 16) for r in regions['regions']}
    # a replaced call must be one the cave can make: its target is a (Thumb) function of qol.ld
    game = {int(a, 16) for a in re.findall(r'^\w+ = (0x\w+);', (HERE / 'qol.ld').read_text(), re.M)}
    for off, sym, what, why in TRAMPOLINES:
        target = bl_target(0x02000000 + off, jp[off:off + 4])
        assert target is None or target | 1 in game, (hex(off), hex(target), 'not in qol.ld')
        e = by_off.get(off)
        if e is None:
            e = {'file_offset': f'0x{off:X}', 'old_hex': jp[off:off + 4].hex(), 'new_hex': '', 'what': '',
                 'why': why}
            entries.append(e)
        assert e['old_hex'] == jp[off:off + 4].hex(), hex(off)
        e['new_hex'] = bl(0x02000000 + off, syms[sym])
        e['what'] = f'{what} 0x{syms[sym]:08X}'
        e['why'] = why
        if off not in known:
            regions['regions'].append({'lo': f'0x{off:06X}', 'hi': f'0x{off + 4:06X}', 'what': what})
    for off, sym, what, why in LITERALS:
        e = by_off.get(off)
        if e is None:
            e = {'file_offset': f'0x{off:X}', 'old_hex': jp[off:off + 4].hex(), 'new_hex': '', 'what': '',
                 'why': why}
            entries.append(e)
        assert e['old_hex'] == jp[off:off + 4].hex(), hex(off)
        e['new_hex'] = (syms[sym] | 1).to_bytes(4, 'little').hex()
        e['what'] = f'{what} 0x{syms[sym]:08X}'
        e['why'] = why
        if off not in known:
            regions['regions'].append({'lo': f'0x{off:06X}', 'hi': f'0x{off + 4:06X}', 'what': what})
    assert int.from_bytes(jp[0x2EE94:0x2EE98], 'little') in game, 'g_EventCmdTable in qol.ld is wrong'
    for off, sym, what, why in JUMPS:
        assert off % 4 == 0
        e = by_off.get(off)
        if e is None:
            e = {'file_offset': f'0x{off:X}', 'old_hex': jp[off:off + 8].hex(), 'new_hex': '', 'what': '',
                 'why': why}
            entries.append(e)
        assert e['old_hex'] == jp[off:off + 8].hex(), hex(off)
        e['new_hex'] = '004b1847' + (syms[sym] | 1).to_bytes(4, 'little').hex()
        e['what'] = f'{what} 0x{syms[sym]:08X}'
        e['why'] = why
        if off not in known:
            regions['regions'].append({'lo': f'0x{off:06X}', 'hi': f'0x{off + 8:06X}', 'what': what})
    assert int.from_bytes(jp[GUIDE_TABLE:GUIDE_TABLE + 4], 'little') == 0x0216B8B4
    assert all(jp[off + 1] in (0x20, 0x21) and jp[off] == 4 for off, *_ in GUIDE_EDITS)
    table = (GUIDE_TABLE, syms['Guide_Handlers'].to_bytes(4, 'little').hex(),
             f"攻略: the menu's handler table -> Guide_Handlers 0x{syms['Guide_Handlers']:08X}", GUIDE_WHY)
    edits = [(off, new, what, PLATE_WHY + why) for off, new, what, why in PLATE_EDITS] + GUIDE_EDITS + [table] + SET_EDITS + FIX_EDITS + LOOK_EDITS
    for off, new, what, why in edits:
        n = len(new) // 2
        e = by_off.get(off)
        if e is None:
            e = {'file_offset': f'0x{off:X}', 'old_hex': jp[off:off + n].hex(), 'new_hex': '', 'what': '', 'why': ''}
            entries.append(e)
        assert e['old_hex'] == jp[off:off + n].hex(), hex(off)
        e.update(new_hex=new, what=what, why=why)
        if off not in known:
            regions['regions'].append({'lo': f'0x{off:06X}', 'hi': f'0x{off + n:06X}', 'what': what})
    se = by_off.get(SET_CODE[0])
    if se is None:
        se = {'file_offset': f'0x{SET_CODE[0]:X}'}
        entries.append(se)
    se['old_hex'] = jp[SET_CODE[0]:SET_CODE[0] + len(settings)].hex()
    se['new_hex'] = settings.hex()
    se['what'] = '設定姓名大小: the screen\'s rows, ' + ', '.join(
        f'{k} (0x{a:08X})' for k, a in sorted(syms.items(), key=lambda x: x[1])
        if k.startswith(('Set_', 'Fast_WaitVBlank', 'File_Find')))
    en = syms['Set_English'] - 0x02000000 - SET_CODE[0]
    assert settings[en:en + 4] == bytes(4)
    se['en_hex'] = (settings[:en] + b'\x01\0\0\0' + settings[en + 4:]).hex()
    se['why'] = SET_WHY + ('Linked over BstgConfig_ChangeValue, BstgConfig_DrawRowCursor and BstgConfig_DrawValues, whose '
                           'only callers now call these; behind them the frame wait of fastforward.c and fileid.c.')
    if SET_CODE[0] not in known:
        regions['regions'].append({'lo': f'0x{SET_CODE[0]:06X}', 'hi': f'0x{SET_CODE[1]:06X}',
                                   'what': "設定姓名大小: the screen's rows (settings.c)"})
    for e in entries:                     # what the English build takes back ("edition") or writes instead ("en_hex")
        off = int(e['file_offset'], 16)
        if off in PLATE_SITES:
            e['edition'] = 'zh'
        elif off in LOG_SITES | SET_SITES:
            e.pop('edition', None)
        if off in SET_EN:
            e['en_hex'] = SET_EN[off]
    ce = by_off.get(SAVE_CORE[0])
    if ce is None:
        ce = {'file_offset': f'0x{SAVE_CORE[0]:X}'}
        entries.append(ce)
    ce['old_hex'] = jp[SAVE_CORE[0]:SAVE_CORE[0] + len(core)].hex()
    ce['new_hex'] = core.hex()
    ce['what'] = '9存档位 core: ' + ', '.join(f'{k} (0x{a:08X})' for k, a in sorted(syms.items(), key=lambda x: x[1])
                                            if k.startswith('Svc_') and k[4].isupper()
                                            and a < 0x02000000 + SAVE_CORE[1])
    ce['why'] = (SAVE_WHY + 'Linked over Save_ReadSlotSummaryAll, Save_ListFreeBlocks, Save_GetLatestBlock and '
                 'Save_ScanBlocks (0x02085AD8..0x02085D48), whose only callers now call the replacements; holds the '
                 'shown page and the scan results (zero-initialised).')
    # the replaced functions' starts stand in the C++ exception-index table (function, size, action triples,
    # 0x020AD094..): only an exception unwind reads it, and no code word points into it
    allow = d.setdefault('_paved_ref_allowlist', {})
    for o in range(0xB1F00, 0xB2100, 4):
        v = int.from_bytes(jp[o:o + 4], 'little')
        if 0x02000000 + SET_CODE[0] <= v < 0x02000000 + SET_CODE[1]:
            allow[f'0x{o:X}'] = (f'C++ exception-index entry (function 0x{v & ~1:08X}) of a 設定 function settings.c '
                                 'replaces: read only by an exception unwind, which the game never raises')
    for o in range(0xB4000, 0xB4300, 4):
        v = int.from_bytes(jp[o:o + 4], 'little')
        if 0x02000000 + SAVE_CORE[0] <= v < 0x02000000 + SAVE_CORE[1]:
            allow[f'0x{o:X}'] = (f'C++ exception-index entry (function 0x{v & ~1:08X}, size '
                                 f'0x{int.from_bytes(jp[o + 4:o + 8], "little"):X}) of a save function the 9存档位 '
                                 'core replaces: read only by an exception unwind, which the game never raises')
    if SAVE_CORE[0] not in known:
        regions['regions'].append({'lo': f'0x{SAVE_CORE[0]:06X}', 'hi': f'0x{SAVE_CORE[1]:06X}',
                                   'what': '9存档位 core (saveslots.c)'})
    cave = by_off.get(CAVE_LO)
    if cave is None:
        cave = {'file_offset': f'0x{CAVE_LO:X}'}
        entries.append(cave)
    cave['old_hex'] = jp[CAVE_LO:CAVE_LO + len(body)].hex()
    cave['new_hex'] = body.hex()
    public = [k for k in syms if k[0].isupper() and CAVE <= syms[k] < CAVE_HI + 0x02000000 and k != 'S']
    cave['what'] = '金手指 / 快进 / 对白名牌 cave: ' + ', '.join(f'{k} (0x{syms[k]:08X})' for k in public)
    cave['why'] = ('body of the 金手指 (cheat page) detours, compiled from C (data/patches/qol/cheat.c and '
                   'fastforward.c via build_cave.py; clang thumbv5te -Os): per-frame cheat effects, the 設定 hint and page, the '
                   'cheat call-site detours, the event fast-forward and the speaker plate (nameplate.c). Lives at the end of the retired JP atlas tail (QOL_CAVE '
                   f'0x{CAVE_LO:X}..0x{CAVE_HI:X}, carved off the atlas_tail_labels pool; the JP bytes are dead '
                   'glyph cells with no reader). Includes the page\'s BG2 row save buffer (zero-initialised).')
    cave['string_refs'] = {k: f'0x{a:08X}' for k, a in sorted(addrs.items())}
    regions['regions'].sort(key=lambda r: int(r['lo'], 16))
    _dump(pj, d, raw)
    _dump(rg, regions, rraw)
    pl = ROOT / 'data/patches/chat_log.json'
    pl.write_text(json.dumps({
        '_about': ('Dialogue log code (data/patches/qol/chatlog.c), written by build_cave.py: utils/arm9_layout.py puts '
                   '`hex` at `ram` (L.LOG_CODE_RAM, pool A above the speaker-plate table) in the UI bank\'s boot '
                   'autoload copy; its calls are the code_patches.json entries whose what starts with 对白记录. '
                   'The state lives at L.LOG_STATE_RAM, outside every autoload copy.'),
        'ram': f'0x{L.LOG_CODE_RAM:08X}', 'end': f'0x{L.LOG_CODE_END:08X}',
        'state': f'0x{L.LOG_STATE_RAM:08X}..0x{L.LOG_STATE_END:08X}',
        'symbols': {k: f'0x{a:08X}' for k, a in sorted(log_syms.items(), key=lambda x: x[1]) if k[0].isupper()},
        'hex': log.hex()}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    for name, about, code, cs, lo, hi in (
            ('battle', 'START or B skips a battle scene, and repairs of the original game (data/patches/qol/battle.c), in the hole '
             'of the UI string bank behind the effect-bank overflow. Its calls are the code_patches.json entries whose what '
             'starts with 跳过战斗 or 原版修正.', battle, battle_syms, L.BATTLE_CODE_RAM, L.BATTLE_CODE_END),
            ('capture', 'The reasons an enemy cannot be captured (data/patches/qol/capture.c), between the UI string bank and '
             'the save slots\' screen part. Its calls are the code_patches.json entries whose what starts with 捕获原因.',
             capture, capture_syms, L.CAPTURE_CODE_RAM, L.CAPTURE_CODE_END),
            ('repair', 'More repairs of the original game (data/patches/qol/repair.c), between the dialogue log\'s code and the '
             'guide\'s. Its calls are among the code_patches.json entries whose what starts with 原版修正.',
             repair, repair_syms, L.REPAIR_CODE_RAM, L.REPAIR_CODE_END)):
        (ROOT / f'data/patches/{name}.json').write_text(json.dumps({
            '_about': f'{about} Written by build_cave.py; utils/arm9_layout.py puts `hex` at `ram` (pool A, layout.py) in the '
                      'UI bank\'s boot autoload copy.',
            'ram': f'0x{lo:08X}', 'end': f'0x{hi:08X}',
            'symbols': {k: f'0x{a:08X}' for k, a in sorted(cs.items(), key=lambda x: x[1]) if k[0].isupper()},
            'hex': code.hex()}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    (ROOT / 'data/patches/save_slots.json').write_text(json.dumps({
        '_about': ('Nine save slots, screen part (data/patches/qol/saveslots.c, Svu_*), written by build_cave.py: '
                   'utils/arm9_layout.py puts `hex` at `ram` (L.SAVE_UI_RAM, pool A between the UI string bank and the '
                   'speaker-plate table) in the UI bank\'s boot autoload copy. The core part is the code_patches.json '
                   'entry at 0x85AD8; the calls are the entries whose what starts with 9存档位.'),
        'ram': f'0x{L.SAVE_UI_RAM:08X}', 'end': f'0x{L.SAVE_UI_END:08X}',
        'symbols': {k: f'0x{a:08X}' for k, a in sorted(sui_syms.items(), key=lambda x: x[1]) if k[0].isupper()},
        'hex': sui.hex()}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    (ROOT / 'data' / guide.CODE).write_text(json.dumps({
        '_about': ('In-game guide code, written by build_cave.py. hex: the resident part (guide.c, then nuke.c, 金手指 hooks) for `ram` '
                   '(L.GUIDE_CODE_RAM), put into the UI bank\'s boot autoload copy by utils/arm9_layout.py; its call '
                   'sites are the code_patches.json entries whose what starts with 攻略. page_hex: guide_page.c, '
                   'which utils/guide.py puts into guide.bin; it runs at `page_ram`. nuke_hex: nuke_fx.c, how the '
                   'GP02 fires, behind the last block of guide.bin; it runs at `nuke_ram`.'),
        'ram': f'0x{L.GUIDE_CODE_RAM:08X}', 'end': f'0x{L.GUIDE_CODE_END:08X}',
        'page_ram': f'0x{L.GUIDE_FILE_RAM + L.GUIDE_HEAD:08X}', 'nuke_ram': f'0x{L.NUKE_FX_RAM:08X}',
        'symbols': {k: f'0x{a:08X}' for k, a in sorted({**guide_syms, **page_syms}.items(), key=lambda x: x[1])
                    if k.startswith(('Guide_', 'Nuke_'))},
        'hex': resident.hex(), 'page_hex': page.hex(), 'nuke_hex': fx.hex()}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'guide {len(resident):#x} bytes of {L.GUIDE_CODE_END - L.GUIDE_CODE_RAM:#x}, page code {len(page):#x}, GP02 fire scene {len(fx):#x};')
    print(f'dialogue log {len(log):#x} bytes of {L.LOG_CODE_END - L.LOG_CODE_RAM:#x};')
    print(f'save-slot core {len(core):#x} bytes of {SAVE_CORE[1] - SAVE_CORE[0]:#x}, '
          f'screen {len(sui):#x} bytes of {L.SAVE_UI_END - L.SAVE_UI_RAM:#x};')
    print(f'battle {len(battle):#x} bytes of {L.BATTLE_CODE_END - L.BATTLE_CODE_RAM:#x}, '
          f'capture {len(capture):#x} bytes of {L.CAPTURE_CODE_END - L.CAPTURE_CODE_RAM:#x}, '
          f'repair {len(repair):#x} bytes of {L.REPAIR_CODE_END - L.REPAIR_CODE_RAM:#x};')
    print(f'settings rows {len(settings):#x} bytes of {SET_CODE[1] - SET_CODE[0]:#x};')
    print(f'cave {len(body):#x} bytes of {CAVE_HI - CAVE_LO:#x};',
          ', '.join(f'{k}={syms[k]:#x}' for k in public))


if __name__ == '__main__':
    main()
