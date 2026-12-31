/* Capture reasons for SD Gundam G Generation DS (ASGJ), Chinese patch: the unit command menu says why an enemy cannot
   be captured. Compiled into pool A (L.CAPTURE_CODE_RAM) by build_cave.py. Thumb, ARMv5TE. All editions.
   The unit command menu lists 捕获 only when a neighbour can be captured (Unit_CanBeCaptured), and only then can the
   player ask for it. Two things stop a capture that is otherwise ready (enemy damaged, alone on its hex, 3 teams
   around it): the stage bars the enemy from it (flag 0x40; the original leaves 捕获 out), or the stage has had its 40
   captures (the original offers a rate of 0%). For these two 捕获 is listed in grey and choosing it names the reason;
   in every other case the menu is the original's. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef short s16;
typedef int s32;

#define REG8(a)  (*(volatile u8*)(a))
#define REG16(a) (*(volatile u16*)(a))
#define REG32(a) (*(volatile u32*)(a))

#define PAD_TRIG REG16(0x021B687C)
#define PAD_A 0x1
#define PAD_B 0x2
#define SE_BUZZER 0x84
#define SE_CANCEL 0x7B

#define NO_LABEL_TABLE
#include "strings.h"
enum { R_NONE, R_EVENT, R_LIMIT };         /* I_C1, I_C2 */

/* game functions (addresses in qol.ld) */
void Sound_PlaySE(s32 se);
s32 MapCmd_CanCapture(u8 uid);
s32 Capture_CountAdjacentArmy(u8 uid, u8 army);
s32 Army_IsHostile(u8 a, u8 b);
u8 Unit_GetArmy(u8 uid);
s32 Unit_IsShip(u8 uid);
s32 Unit_GetX(u8 uid);
s32 Unit_GetY(u8 uid);
u16 Unit_GetMecha(u8 uid);
u16 Unit_GetHP(u8 uid);
u16 Mecha_GetMaxHP(u16 mecha);
u8 Mecha_GetSizeClass(u16 mecha);
s32 Cell_CountUnits(s32 x, s32 y);
u8 MapCell_Get(s32 x, s32 y, s32 i);
s32 Roster_CountByState(s32 state);
void Map_GetSize(s16* w, s16* h);
s32 Hex_GetDistance(s32 x0, s32 y0, s32 x1, s32 y1);
void MapCmd_Dispatch(u16 cmd);
void MapCmdMenu_Open(u8 sel);
void BgMap_CopyRectAttr(void* dst, s32 x, s32 y, void* block, void* rect, s32 tileBase, s32 pal);
void BgMap_Fill(void* map, s32 x, s32 y, s32 w, s32 h, u16 v);
void Chr_CopyMainBg(const void* src, s32 tile, s32 count, s32 queue);
void Text_LoadFontPalBg(s32 pal);
void Text_LoadFontPalObj(s32 pal);
u8 TextSprite_CreateMain(s32 layout, s32 font, u16 len, u16 lines, s16 x, s16 y, u16 tile, u8 pal);
void Mem_Fill(s32 ch, u32 value, void* dst, u32 size, s32 width);
typedef struct TextWork {
    u8* buf; u16 x, row, w, h; u8 colors[4]; u16 pal, penX, penY, tile, count; u16 codes[0x21];
    u16* map; u8* cellAttr; u32 flags;
} TextWork;
void TextWork_InitMode0(TextWork* tw, u16* map);
void TextWork_CommitMain(TextWork* tw);
void Text_SetStringA(TextWork* tw, s32 x, s32 y, const u8* s, s32 n);
void Sprite_DeleteMain(u8 h);
void Field_FrameEnd(void);

#define MENU_GFX    ((void* volatile*)0x02168468)
#define CMD_CAPTURE 4
#define g_CaptureCount REG8(0x0227CC00)
#define FRAME_CHR   ((const void*)0x02174E60)   /* g_TitleCardFrameChr */
#define WINDOW_MAP  REG32(0x0227D3D8)           /* g_EventData: the talk window's map and character bases */
#define WINDOW_BG   REG16(0x0227D3DC)
#define WINDOW_OBJ  REG16(0x0227D3DE)
#define TEXT_LEN 30

static u8 s_reason;                       /* of the menu that is open; 0: 捕获 works or is not listed */

/* Unit_CanBeCaptured without its flag 0x40 */
static s32 is_ready(u8 t) {
    return t && Army_IsHostile(0, Unit_GetArmy(t)) && !Unit_IsShip(t) && Cell_CountUnits(Unit_GetX(t), Unit_GetY(t)) == 1
        && Unit_GetHP(t) < Mecha_GetMaxHP(Unit_GetMecha(t)) && Roster_CountByState(0) < 0xF0
        && Capture_CountAdjacentArmy(t, 0) >= 3;
}

/* `bl MapCmd_CanCapture` in MapCmdMenu_Open */
s32 Cap_CanCapture(u8 uid) {
    s16 w, h;
    s32 x, y, cx, cy, full = g_CaptureCount >= 40;
    s_reason = 0;
    if (MapCmd_CanCapture(uid)) {
        s_reason = full ? R_LIMIT : 0;
        return 1;
    }
    if (Mecha_GetSizeClass(Unit_GetMecha(uid)))
        return 0;                         /* a large unit never captures */
    Map_GetSize(&w, &h);
    cx = Unit_GetX(uid);
    cy = Unit_GetY(uid);
    for (y = cy - 1; y <= cy + 1; y++)
        for (x = cx - 1; x <= cx + 1; x++)
            if (x >= 0 && x < w && y >= 0 && y < h && Hex_GetDistance(cx, cy, x, y) == 1
                && is_ready(MapCell_Get(x, y, 0)))
                s_reason = R_EVENT;
    return s_reason;
}

/* `bl BgMap_CopyRectAttr` in MapCmdMenu_DrawList: the grey of 移动 and ID is palette 3 of the menu art */
void Cap_DrawItem(void* dst, s32 x, s32 y, void* block, void* rect, s32 tileBase, s32 pal) {
    if (s_reason && (block == MENU_GFX[0xC + CMD_CAPTURE] || block == MENU_GFX[0x24 + CMD_CAPTURE]))
        pal += 3;
    BgMap_CopyRectAttr(dst, x, y, block, rect, tileBase, pal);
}

/* TextSprite_RenderMain without its blanks up to the length: behind the English letters, wider than 8 pixels, they ran
   over the end of the line and wiped its start */
static void draw_text(const u8* s) {
    TextWork tw;
    u8 buf[TEXT_LEN * 2 * 32];
    Mem_Fill(3, 0, buf, sizeof buf, 32);
    TextWork_InitMode0(&tw, (u16*)WINDOW_MAP);
    tw.buf = buf;
    tw.flags |= 0x80;                     /* sprite characters */
    tw.cellAttr = 0;
    tw.x = tw.row = 0;
    tw.w = TEXT_LEN;
    tw.h = 2;
    tw.tile = WINDOW_OBJ;
    Text_SetStringA(&tw, 0, 0, s, 0);
    TextWork_CommitMain(&tw);
}

/* `bl MapCmd_Dispatch` in MapS_CmdMenu (A on an item without a sub menu; the menu is closed) */
void Cap_Dispatch(u16 cmd) {
    void* map;
    u8 obj;
    if (cmd != CMD_CAPTURE || !s_reason) {
        MapCmd_Dispatch(cmd);
        return;
    }
    Sound_PlaySE(SE_BUZZER);
    map = (void*)WINDOW_MAP;
    Chr_CopyMainBg(FRAME_CHR, WINDOW_BG, 1, 0);
    Text_LoadFontPalBg(15);
    Text_LoadFontPalObj(15);
    draw_text(s_str[I_C1 + s_reason - 1]);
    obj = TextSprite_CreateMain(2, 1, TEXT_LEN, 1, 8, 164, WINDOW_OBJ, 15);
    REG16(0x04000050) = 0x3E41;           /* the strip half through, as the stage title's */
    REG16(0x04000052) = 0x040C;
    BgMap_Fill(map, 0, 20, 32, 3, WINDOW_BG | 0xF000);
    do
        Field_FrameEnd();
    while (!(PAD_TRIG & (PAD_A | PAD_B)));
    Sound_PlaySE(SE_CANCEL);
    BgMap_Fill(map, 0, 20, 32, 3, 0);
    REG16(0x04000050) = 0;
    REG16(0x04000052) = 0;
    Sprite_DeleteMain(obj);
    Field_FrameEnd();
    MapCmdMenu_Open(CMD_CAPTURE);
}

/* ---- two repairs of the original game (the others: repair.c, whose block is full) ---- */
u8 Pilot_GetLevel(u8 pilot);
u8 Unit_GetPilot(u8 uid);
void BtlSim_RunLongRange(void);
void Team_EndBattleIDCmds(u8* team);
#define SIM_UID(i)   REG8(0x0227DE74 + (i) * 0x44)        /* g_BtlSim: slots 0-2 the player's side, 3-5 the other */
#define SIM_LEVEL(i) REG8(0x0227DE74 + (i) * 0x44 + 0x41) /* pilotLevelBefore */

static u8 s_level[6];

/* BtlLongRange_Execute, `bl BtlSim_RunLongRange` (before the first target) and `bl Team_EndBattleIDCmds` (after the
   last): the level-up window compares with the level before the battle with the last target team, so a level gained on
   an earlier one was not shown. Give it the levels from before the attack */
void Fix_NoteLevels(void) {
    s32 i;
    for (i = 0; i < 6; i++)
        s_level[i] = SIM_UID(i) ? Pilot_GetLevel(Unit_GetPilot(SIM_UID(i))) : 0;
    BtlSim_RunLongRange();
}
void Fix_StartLevels(u8* team) {
    s32 i;
    for (i = 0; i < 6; i++)
        if (s_level[i])
            SIM_LEVEL(i) = s_level[i];
    Team_EndBattleIDCmds(team);
}

/* BtlPre_Main, `bl BtlSim_Init` and `bl BtlInfo_Main` (the confirm screen): setting the battle up lets an ID command
   that seals the other team (kind 0x15) put its weapons to "no action". B gave the SP and the command back, but not the
   weapons, so an attacking enemy stayed sealed for free. Give back the weapons from before */
#define UNIT_WEAPON(uid) REG8(0x0228F490 + (uid) * 0x5E + 0x1F)
void BtlSim_Init(void);
s32 BtlInfo_Main(s32 canCancel, void* unused);
static u8 s_weapon[6];
static __attribute__((noinline)) void copy_weapons(s32 back) {
    volatile u8* uid = &SIM_UID(0);
    u8* w = s_weapon;
    for (; w < s_weapon + 6; w++, uid += 0x44) {
        volatile u8* p = &UNIT_WEAPON(*uid);
        if (back)
            *p = *w;
        *w = *p;
    }
}
void Fix_ConfirmInit(void) {
    copy_weapons(0);
    BtlSim_Init();
}
s32 Fix_ConfirmScene(s32 canCancel, void* unused) {
    s32 ret = BtlInfo_Main(canCancel, unused);
    if (ret)                              /* B */
        copy_weapons(1);
    return ret;
}

/* ---------------------------------------------------------------- a repair for which battle.c has no room */
s16 Pilot_GetAttackHitBonus(u8 pilot);
s16 Pilot_GetDerived(u8 pilot, s32 i);
#define BATTLE_TYPE REG8(0x0227DE73)      /* g_BtlSimHdr: 1 normal, 2 indirect, set with the teams (BtlCtx_Init) */

/* BtlCalc_HitModDiff's `bl Pilot_GetAttackHitBonus`: the skill 间接攻击命中率 +15% (value 0xB of a pilot) was
   computed and never read */
s32 Fix_AttackHitBonus(u8 pilot) {
    s32 v = Pilot_GetAttackHitBonus(pilot);
    if (BATTLE_TYPE == 2)
        v += Pilot_GetDerived(pilot, 0xB);
    return v;
}
