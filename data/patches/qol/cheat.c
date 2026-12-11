/* Cheat page (金手指) for SD Gundam G Generation DS (ASGJ), Chinese patch.
   Code cave at RAM 0x0212C3D8 (retired JP 12x12 atlas tail, after the tail-label pool). Thumb, ARMv5TE.
   - SELECT on the 設定 screen (base and map START menu) opens a second page with 7 cheats.
   - The 設定 screen shows the hint "SELECT键打开金手指" on its empty BG3 layer.
   - Settings are bytes in the system save record padding (g_SaveSystem 0x0227E218 + 0xB0); they persist
     with the next game save.
   Built by build_cave.py; labels live in data/zh/placements/atlas_tail_labels.json ("cheat_page" key) and
   reach this file through the generated strings.h: a table of their addresses (volatile, so every address
   stays in the image for gate cheat_page) and I_<name> indices. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int s32;

typedef struct TextWork {
    u8* buf; u16 x, row, w, h; u8 colors[4]; u16 pal, penX, penY, tile, count; u16 codes[0x21];
    u16* map; u8* cellAttr; u32 flags;
} TextWork;

/* game functions (addresses in qol.ld) */
void NNS_SndMain(void);
void Sys_WaitVBlank(void);
void Sound_PlaySE(s32 se);
void Mem_Fill(s32 ch, u32 value, void* dst, u32 size, s32 width);
void TextWork_InitMode0(TextWork* tw, u16* map);
void Text_DrawStringMain(TextWork* tw, u16 x, u16 y, const u8* s, s32 n);
void Cursor_PalFlashMain(void* f);
void Fade_OutType(s32 type);
void Save_ApplyFormation(void* src);
u32 Unit_GetMapStat(u32 uid);
u32 Rand_Range(u32 n);

#define REG32(a) (*(volatile u32*)(a))
#define REG16(a) (*(volatile u16*)(a))
#define REG8(a)  (*(volatile u8*)(a))

#define PAD_REPEAT REG16(0x021B6878)
#define PAD_TRIG   REG16(0x021B687C)
#define PAD_A 0x1
#define PAD_B 0x2
#define PAD_SELECT 0x4
#define PAD_RIGHT 0x10
#define PAD_LEFT 0x20
#define PAD_UP 0x40
#define PAD_DOWN 0x80

#define SE_DECIDE 0x7A
#define SE_CANCEL 0x7B
#define SE_CURSOR 0x91

#define DISPCNT  REG32(0x04000000)
#define BG3CNT   REG16(0x0400000E)
#define BG3HOFS  REG16(0x0400001C)
#define BG3VOFS  REG16(0x0400001E)
#define PAGE_MAP ((volatile u16*)0x0600F000)  /* BG3 screen base 0x1E: empty on the 設定 screen */
#define ROWS_MAP ((volatile u16*)0x0600E000)  /* BG2: header tab (rows 0-2), option rows and 決定 (rows 3-23) */
#define ROWS_FIRST 3
#define ROWS_COUNT 21

#define INK_NORMAL 15                         /* palette 0 of the 設定 screen: 15 white, 14 yellow, 1 black */
#define INK_SEL 14
#define INK_SHADOW 1
#define PAGE_TILE 0x200                       /* BG chars 0x06004000.. (the 設定 layers use tiles 5..414) */
#define HINT_TILE 0x3C0                       /* last 64 tiles: the hint survives the page's redraws */
#define HINT_X 8
#define HINT_Y 176
#define HINT_CELL ((HINT_Y / 8) * 32 + HINT_X / 8)

#define g_SupplyPoints REG32(0x0227CCBC)
#define g_PartsInv     ((volatile u8*)0x0227CDDC)   /* u8 x 40, part n at [n-1], max 99 (Part_Inc) */
#define g_InBackstage  REG8(0x0227CC1C)
#define PILOT(p)       ((volatile u8*)(0x02289F90 + (p) * 0x34))   /* +4 unit, +5 tension (SP) */
#define MAPUNIT(u)     ((volatile u8*)(0x0228F490 + (u) * 0x5E))   /* +0 flags, +8 mapStat, +9 army, +A pilot */

#define CHEAT ((volatile u8*)0x0227E2C8)
enum { C_SUPPLY, C_PARTS, C_SP, C_ACTIONS, C_EXP, C_INCOME, C_CAPTURE, C_COUNT };

#include "strings.h"

void* memset(void* d, int c, unsigned n) { u8* p = d; while (n--) *p++ = (u8)c; return d; }

/* ---------------------------------------------------------------- cheat effects */
static const u8 s_mulValue[4] = { 1, 2, 3, 5 };

static void Cheat_Frame(void) {
    s32 i;
    if (CHEAT[C_SUPPLY])
        g_SupplyPoints = 999999;
    if (CHEAT[C_PARTS])
        for (i = 0; i < 40; i++)
            g_PartsInv[i] = 99;
    if (CHEAT[C_SP] && !g_InBackstage) {       /* player units on the map: SP (pilot tension) stays at 99 */
        for (i = 1; i <= 0x80; i++) {
            volatile u8* u = MAPUNIT(i);
            u8 p = u[0xA];
            if ((u[0] & 1) && u[8] == 1 && u[9] == 0 && p != 0 && p <= 200)
                PILOT(p)[5] = 99;
        }
    }
}

/* replaces `bl NNS_SndMain` in Sys_WaitVBlank (0x02016DEC): once per frame on the main thread */
void Qol_Frame(void) {
    NNS_SndMain();
    Cheat_Frame();
}

/* Unit_TeamEndAction (0x02019088, was `bl Unit_GetMapStat`): the "acted" bit is set only when the result is 1
   (on the map); a player unit reports 0 so it can act again */
u32 Cheat_EndActionMapStat(u32 uid) {
    u32 stat = Unit_GetMapStat(uid);
    if (CHEAT[C_ACTIONS] && MAPUNIT(uid)[9] == 0)
        return 0;
    return stat;
}

/* MapS_CaptureExecute (0x020198C4, was `bl Rand_Range(100)`): success when roll < rate; rate 0 (not capturable,
   40 captures reached) still fails. The random number still advances. */
u32 Cheat_CaptureRoll(u32 n) {
    u32 r = Rand_Range(n);
    return CHEAT[C_CAPTURE] ? 0 : r;
}

/* EXP multiplier for player pilots (battle EXP and the stage-clear base EXP, before the 9999 clamps) */
u32 Cheat_ScaleExp(u32 exp, u32 pilot) {
    u32 uid;
    if (pilot == 0 || pilot > 200)
        return exp;
    uid = PILOT(pilot)[4];
    if (uid != 0 && uid <= 0x80 && MAPUNIT(uid)[9] != 0)
        return exp;
    return exp * s_mulValue[CHEAT[C_EXP] & 3];
}

/* stage-clear supply income (StageInfo +8) */
u32 Cheat_ScaleIncome(u32 income) {
    return income * s_mulValue[CHEAT[C_INCOME] & 3];
}

/* BtlSim_DistributeExp (0x0205E428, was `bl Pilot_GetClass`, r0 = r6 = pilot, r4 = this pilot's EXP) */
__attribute__((naked)) void Cheat_ExpBattleHook(void) {
    __asm__ volatile(
        "push {r0, lr}\n"
        "adds r1, r0, #0\n"
        "adds r0, r4, #0\n"
        "bl   Cheat_ScaleExp\n"
        "adds r4, r0, #0\n"
        "pop  {r0}\n"
        "bl   Pilot_GetClass\n"
        "pop  {r1}\n"
        "bx   r1\n");
}

/* Stage_GiveClearRewards (0x020187D2, was `bl Pilot_GetClass`, r0 = pilot, r6 = stage base EXP) */
__attribute__((naked)) void Cheat_ExpClearHook(void) {
    __asm__ volatile(
        "push {r0, lr}\n"
        "adds r1, r0, #0\n"
        "adds r0, r6, #0\n"
        "bl   Cheat_ScaleExp\n"
        "adds r6, r0, #0\n"
        "pop  {r0}\n"
        "bl   Pilot_GetClass\n"
        "pop  {r1}\n"
        "bx   r1\n");
}

/* Stage_GiveClearRewards (0x0201885C, was `ldr r1,[r7,#8]; adds r0,r0,r1`, r0 = current points,
   r7 = StageInfo; r1 is reloaded right after, then the 999999 clamp follows) */
__attribute__((naked)) void Cheat_IncomeHook(void) {
    __asm__ volatile(
        "push {r0, lr}\n"
        "ldr  r0, [r7, #8]\n"
        "bl   Cheat_ScaleIncome\n"
        "pop  {r1}\n"
        "adds r0, r1, r0\n"
        "pop  {r1}\n"
        "bx   r1\n");
}

/* ---------------------------------------------------------------- cheat page */
static u16 s_rowsSaved[ROWS_COUNT * 32];

static u8 nvalues(s32 row) { return (row == C_EXP || row == C_INCOME) ? 4 : 2; }

static void text_begin(TextWork* tw, u16 tile) {
    memset(tw, 0, sizeof *tw);
    TextWork_InitMode0(tw, (u16*)PAGE_MAP);
    tw->flags |= 2;                            /* glyph colour 0 transparent */
    tw->tile = tile;
    tw->pal = 0;
    tw->colors[2] = INK_SHADOW;
    tw->colors[1] = INK_NORMAL;
}

static void hint_draw(void) {
    TextWork tw;
    text_begin(&tw, HINT_TILE);
    Text_DrawStringMain(&tw, HINT_X, HINT_Y, s_str[I_HINT], 0);
}

static void page_draw(s32 sel) {
    TextWork tw;
    s32 i;
    Mem_Fill(3, 0, (void*)PAGE_MAP, 0x800, 0x20);
    text_begin(&tw, PAGE_TILE);
    Text_DrawStringMain(&tw, 16, 24, s_str[I_TITLE], 0);
    for (i = 0; i < C_COUNT; i++) {
        u16 y = 48 + 16 * i;
        u8 v = CHEAT[i];
        tw.colors[1] = (i == sel) ? INK_SEL : INK_NORMAL;
        Text_DrawStringMain(&tw, 32, y, s_str[I_L0 + i], 0);
        if (nvalues(i) == 4)
            Text_DrawStringMain(&tw, 192, y, s_str[I_M1 + (v & 3)], 0);
        else
            Text_DrawStringMain(&tw, 192, y, s_str[I_OFF + (v & 1)], 0);
    }
    tw.colors[1] = INK_NORMAL;
    Text_DrawStringMain(&tw, 32, 176, s_str[I_FOOT], 0);
    Text_DrawStringMain(&tw, 144, 176, s_str[I_FOOT2], 0);
}

static void CheatPage_Run(void) {
    u32 dispcnt = DISPCNT;
    u16 bg3cnt = BG3CNT;
    s32 sel = 0;
    s32 i;
    for (i = 0; i < C_COUNT; i++)              /* a fresh record may hold anything outside the range */
        if (CHEAT[i] >= nvalues(i))
            CHEAT[i] = 0;
    Sound_PlaySE(SE_DECIDE);
    BG3CNT = 0x1E00;                           /* priority 0, chars 0x06000000, map 0x0600F000, 32x32, 16 colours */
    BG3HOFS = 0;
    BG3VOFS = 0;
    page_draw(sel);
    for (i = 0; i < ROWS_COUNT * 32; i++) {   /* blank the option rows, keep the header tab */
        s_rowsSaved[i] = ROWS_MAP[ROWS_FIRST * 32 + i];
        ROWS_MAP[ROWS_FIRST * 32 + i] = 0;
    }
    DISPCNT = (dispcnt & ~0x1000u) | 0x800u;   /* hide the cursor (OBJ), show BG3 */
    for (;;) {
        u16 t, rep;
        Sys_WaitVBlank();
        t = PAD_TRIG;
        rep = PAD_REPEAT;
        if (t & (PAD_B | PAD_SELECT)) {
            Sound_PlaySE(SE_CANCEL);
            break;
        }
        if (rep & PAD_UP) {
            sel = sel ? sel - 1 : C_COUNT - 1;
        } else if (rep & PAD_DOWN) {
            sel = (sel == C_COUNT - 1) ? 0 : sel + 1;
        } else if (t & PAD_LEFT) {
            CHEAT[sel] = CHEAT[sel] ? CHEAT[sel] - 1 : nvalues(sel) - 1;
        } else if (t & (PAD_RIGHT | PAD_A)) {
            CHEAT[sel] = (CHEAT[sel] + 1 >= nvalues(sel)) ? 0 : CHEAT[sel] + 1;
        } else {
            continue;
        }
        Sound_PlaySE(SE_CURSOR);
        page_draw(sel);
    }
    Mem_Fill(3, 0, (void*)PAGE_MAP, 0x800, 0x20);
    for (i = 0; i < ROWS_COUNT * 32; i++)
        ROWS_MAP[ROWS_FIRST * 32 + i] = s_rowsSaved[i];
    BG3CNT = bg3cnt;
    DISPCNT = dispcnt;
    hint_draw();
    REG16(0x021B687C) = 0;                     /* the SELECT/B press that closed the page is not seen by 設定 */
}

/* replaces `bl Cursor_PalFlashMain` at the end of the BstgConfig_Main loop (0x02050910), r0 = &w.cursor */
void Qol_ConfigFrame(void* flash) {
    Cursor_PalFlashMain(flash);
    if (PAGE_MAP[HINT_CELL] == 0)
        hint_draw();
    if (PAD_TRIG & PAD_SELECT)
        CheatPage_Run();
}

/* replaces `bl Fade_OutType(2)` after the BstgConfig_Main loop (0x0205091C): the hint leaves with the screen */
void Qol_ConfigExit(s32 type) {
    Fade_OutType(type);
    Mem_Fill(3, 0, (void*)PAGE_MAP, 0x800, 0x20);
}

/* ---------------------------------------------------------------- save load: drop bad roster entries */
/* A save can carry an owned-mecha slot whose mecha id is past the mecha table (seen: 0x97EF in slot 21 of a
   player save, origin unknown). The game indexes g_Mecha (0x020B94BC, stride 0xD8, ids 1..0x2A3) with it on
   the next BackStage entry and reads far outside RAM: a data abort on hardware and in accurate emulators.
   After the owned slots and the formation rows are loaded, such a slot is emptied and taken out of the
   formations (a battleship slot takes its row with it), as Roster_RemoveShip / Formation_RemoveSlot would. */
#define MECHA_MAX     0x2A3
#define OWNED(i)      ((volatile u8*)(0x0228C864 + (i) * 0x2C))   /* +0 mecha u16, +2 state, +3 pilot */
#define FORMATION(r)  ((volatile u16*)(0x0227CEEC + (r) * 0x0E))  /* [0] ship slot, [1..6] member slots */

static void Fix_DropOwnedSlot(u16 slot) {
    s32 r, k, n;
    volatile u8* o = OWNED(slot);
    for (k = 0; k < 0x2C; k++)
        o[k] = 0;
    for (r = 0; r < 4; r++) {
        volatile u16* f = FORMATION(r);
        if (f[0] == slot) {
            for (k = 0; k < 7; k++)
                f[k] = 0;
            continue;
        }
        for (k = 1, n = 1; k < 7; k++)
            if (f[k] != slot)
                f[n++] = f[k];
        while (n < 7)
            f[n++] = 0;
    }
}

/* replaces `bl Save_ApplyFormation` in Save_ApplyCommonBody (0x0208604E), right after Save_ApplyOwnedSlots;
   the common body is shared by the BackStage and map records, so every load passes here */
void Fix_ApplyFormation(void* src) {
    u16 i;
    Save_ApplyFormation(src);
    for (i = 1; i < 0x101; i++) {
        u16 m = *(volatile u16*)OWNED(i);
        if (m > MECHA_MAX)
            Fix_DropOwnedSlot(i);
    }
}
