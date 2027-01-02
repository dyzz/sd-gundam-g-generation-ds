/* Cheat page (金手指) for SD Gundam G Generation DS (ASGJ), Chinese patch.
   Code cave at RAM 0x0212C3D8 (retired JP 12x12 atlas tail, after the tail-label pool). Thumb, ARMv5TE.
   - SELECT on the 設定 screen (base and map START menu) opens the cheat pages; L / R switch pages.
     Page 1: 9 cheats. Page 2 (hidden elements): each row shows the current state and changes it -- EV / gallery
     all open (the game's own GBA-link "all galleries" gate, 0x0209B004), SP mode and the route-clear story flags
     the second-run branches test, and the search count that leads to the SP stages.
     Page 3 (hidden characters and awakenings): 30 rows scrolled 8 at a time; a row is got when the story
     flag(s) the joining / awakening stage sets are on (story_flags.h). A row the game gave stays locked; one
     not got yet can be switched on: the cheat sets its first flag and remembers so in C_PBITS, and the result
     tables of the next cleared stage (Stage_ApplyResultToRoster) then let the pilot join.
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
u32 Mecha_GetWeaponMaxAmmo(u32 mecha, s32 w);
s32 Fast_IsRealFrame(void);                   /* fastforward.c */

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
#define PAD_R 0x100
#define PAD_L 0x200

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
#define MAPUNIT(u)     ((volatile u8*)(0x0228F490 + (u) * 0x5E))   /* +0 flags, +2 mecha, +8 mapStat, +9 army, +A pilot,
                                                                      +16 ammo of weapons 0..5 */

#define CHEAT ((volatile u8*)0x0227E2C8)
enum { C_SUPPLY, C_PARTS, C_SP, C_ACTIONS, C_EXP, C_INCOME, C_CAPTURE, C_COUNT, C_GALLERY = C_COUNT, C_PBITS, C_NUKE = C_PBITS + 4, C_AMMO = C_NUKE + 2 };
/* CHEAT[13], [15]: no cheats, the 設定 rows 对话姓名 and 游戏速度 (settings.c NAME_SIZE, SPEED)
   C_PBITS..+3: one bit per page-3 row, set when the cheat (not the game) turned the row on */

#define g_StoryFlags  ((volatile u8*)0x0227CDBC)    /* 256 bits, Flag_SetGlobal 0x0202D528 (story_flags.h) */
#define g_SearchCount REG8(0x0227CC80)              /* search battles fought, 0..7 (Stage_GetRouteTitleNo) */
#define SEARCH_MAX 7
/* g_StageFlowFlags[0] (saved with the game): what Proc_NewGameSpecial sets beside story flag 0x14. The story reads
   the flag; enemy level caps, unit variants and the AI's ID commands read this byte, so the SP row moves both. */
#define g_SpecialGame REG8(0x0227CC68)

u32 Gba_GetLinkState(void);
void Flag_SetGlobal(s32 flag, s32 on);

#include "strings.h"

void* memset(void* d, int c, unsigned n) { u8* p = d; while (n--) *p++ = (u8)c; return d; }

/* ---------------------------------------------------------------- cheat effects */
static const u8 s_mulValue[4] = { 1, 2, 3, 5 };

static void Cheat_Frame(void) {
    s32 i, w;
    u8 sp = CHEAT[C_SP], ammo = CHEAT[C_AMMO] == 1;
    if (CHEAT[C_SUPPLY])
        g_SupplyPoints = 999999;
    if (CHEAT[C_PARTS])
        for (i = 0; i < 40; i++)
            g_PartsInv[i] = 99;
    if ((sp || ammo) && !g_InBackstage) {      /* player units on the map: SP (pilot tension) stays at 99, ammo full */
        for (i = 1; i <= 0x80; i++) {
            volatile u8* u = MAPUNIT(i);
            u8 p = u[0xA];
            if (!(u[0] & 1) || u[8] != 1 || u[9] != 0)
                continue;
            if (sp && p != 0 && p <= 200)
                PILOT(p)[5] = 99;
            for (w = 0; ammo && w < 6; w++)
                u[0x16 + w] = Mecha_GetWeaponMaxAmmo(*(volatile u16*)(u + 2), w);
        }
    }
}

/* replaces `bl NNS_SndMain` in Sys_WaitVBlank (0x02016DEC): once per frame on the main thread, but not in the
   frames fast-forward adds (fastforward.c) */
void Qol_Frame(void) {
    if (!Fast_IsRealFrame())
        return;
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

/* 0x0209B004 (tail-calls Gba_GetLinkState through the literal at 0x0209B008, which now points here): the count
   and visibility checks of the EV viewer and both profile galleries treat every entry as seen when it returns
   1. The seen bits themselves are not touched, so turning the row off shows the real collection again. */
u32 Cheat_GalleryGate(void) {
    return CHEAT[C_GALLERY] ? 1 : Gba_GetLinkState();
}

/* ---------------------------------------------------------------- cheat pages */
static u16 s_rowsSaved[ROWS_COUNT * 32];

/* FLAG_THIRD_ROUTE: stage 05 sets it when Amuro falls without Char in an SP game after both routes; its closing scene,
   its result table and the way on to 06SP read it. The row sets it beforehand, and the stage's script
   (data/zh/stages/_STG05.json, gameplay) then plays Amuro's third-route scene without those conditions. Once 05 is
   cleared (FLAG_CLEARED_STG05) the team has been settled for one route, so the row is locked. */
#define THIRD_ROUTE 0x06
#define CLEARED_STG05 0x72

/* page 2 rows: what each one reads and writes */
enum { K_CHEAT, K_FLAG, K_SEARCH, K_SPMODE };
typedef struct Row { u8 kind, arg; } Row;
static const Row s_hidden[] = {
    { K_CHEAT, C_GALLERY },
    { K_SPMODE, 0x14 },                        /* FLAG_SP_MODE + g_SpecialGame */
    { K_FLAG, THIRD_ROUTE },                   /* 05 goes on to 06SP however it is cleared; see THIRD_ROUTE */
    { K_FLAG, 0x15 },                          /* FLAG_EVER_CLEARED_ROUTE_A */
    { K_FLAG, 0x16 },                          /* FLAG_EVER_CLEARED_ROUTE_B */
    { K_FLAG, 0x17 },                          /* FLAG_EVER_CLEARED_ROUTE_SP */
    { K_FLAG, 0x1B },                          /* FLAG_EVER_CLEARED_SP7 */
    { K_FLAG, 0x53 },                          /* FLAG_GAME_CLEARED (route A or B; the 06 / X2 Cima choice) */
    { K_SEARCH, 0 },
};
#define HIDDEN_COUNT ((s32)(sizeof s_hidden / sizeof s_hidden[0]))

/* page 3 rows: got when flag a is on, or any flag b..hi (b = 0: none); the cheat sets a, unless shown only
   (no reader of a: switching it on would do nothing) */
typedef struct Done { u8 a, b, hi, shown_only; } Done;
static const Done s_done[] = {
    { 0x04, 0, 0 },                            /* Bernie & Chris: FLAG_CHRIS_JOINED (Bernie stays) */
    { 0x03, 0, 0 },                            /* Cyclops team: FLAG_CYCLOPS_TEAM_JOINED */
    { 0x08, 0, 0 },                            /* Shiro & Aina: FLAG_SHIRO_AINA_JOINED */
    { 0x2D, 0, 0 },                            /* Zero & Leila: FLAG_ZERO_LEILA_JOINED */
    { 0x09, 0x29, 0x29 },                      /* Cima: FLAG_CIMA_JOINED_X3A / FLAG_HELPED_CIMA */
    { 0x07, 0x12, 0x12 },                      /* Sig & Mian: FLAG_SERA_SIEG_TALK / _SP */
    { 0x26, 0, 0 },                            /* Emma: FLAG_EMMA_JOINED */
    { 0x1C, 0, 0 },                            /* Ple: FLAG_PLE_JOINED */
    { 0x1D, 0, 0 },                            /* Gato & Kelley: FLAG_GATO_KELLY_JOINED */
    { 0x3D, 0, 0 },                            /* Four: FLAG_FOUR_JOINED */
    { 0x3F, 0, 0 },                            /* Sera: FLAG_SERA_JOINED_X6A */
    { 0x3E, 0, 0 },                            /* Ple-Two: FLAG_PURU_TWO_JOINED */
    { 0x24, 0, 0 },                            /* Monsha, Bait, Adel: FLAG_BEIT_ADEL_MONSIA_JOINED */
    { 0x58, 0, 0 },                            /* Dianna: FLAG_DIANA_JOINED_21A */
    { 0x54, 0, 0 },                            /* Phil: FLAG_PHIL_JOINED */
    { 0x28, 0x43, 0x43 },                      /* Haman: FLAG_HAMAN_JOINED / _22A */
    { 0x47, 0, 0 },                            /* Char: FLAG_CHAR_JOINED_SP3A */
    { 0x30, 0x55, 0x55 },                      /* Domon: FLAG_STG10B_FAST_CLEAR (X4B) / FLAG_DOMON_SP3B */
    { 0x31, 0x32, 0x32 },                      /* Garrod: FLAG_STG13A_FAST_CLEAR / FLAG_STG11B_FAST_CLEAR */
    { 0x35, 0, 0 },                            /* Tiffa: FLAG_TIFFA_JOINED */
    { 0x40, 0, 0 },                            /* Orga, Clotho, Shani, Norma: FLAG_EXTENDED_TRIO_JOINED */
    { 0x11, 0, 0 },                            /* Master Asia: FLAG_MASTER_ASIA_JOINED */
    { 0x42, 0x4A, 0x50 },                      /* Turn X: FLAG_TURNX_ZECHS .. FLAG_TURNX_MATSUNAGA */
    { 0x37, 0, 0 },                            /* Judau awakening: FLAG_JUDAU_HYPER */
    { 0x38, 0, 0 },                            /* Kamille awakening: FLAG_KAMILLE_HYPER */
    { 0x45, 0, 0 },                            /* Kamille true awakening: FLAG_KAMILLE_TRUE_HYPER */
    { 0x39, 0, 0 },                            /* Sig attack mode: FLAG_SIEG_ATTACK_MODE */
    { 0x48, 0, 0 },                            /* Heero ZERO system: FLAG_HEERO_ZERO_SYSTEM */
    { 0x56, 0, 0 },                            /* Garrod satellite cannon: FLAG_GARROD_SATELLITE */
    { 0x3B, 0, 0, 1 },                         /* Loran moonlight butterfly: FLAG_LORAN_MOONLIGHT (no reader) */
};
#define DONE_COUNT ((s32)(sizeof s_done / sizeof s_done[0]))
#define PAGES 3
#define CHEAT_ROWS 9
#define VISIBLE 8

static u8 flag_get(u8 f) { return (g_StoryFlags[f >> 3] >> (f & 7)) & 1; }

static u8 done_get(s32 row) {
    const Done* d = &s_done[row];
    u8 f;
    if (flag_get(d->a))
        return 1;
    if (d->b)
        for (f = d->b; f <= d->hi; f++)
            if (flag_get(f))
                return 1;
    return 0;
}

static u8 pbit_get(s32 row) { return (CHEAT[C_PBITS + (row >> 3)] >> (row & 7)) & 1; }

static void flag_put(u8 f, u8 v) {
    if (v)
        g_StoryFlags[f >> 3] |= (u8)(1 << (f & 7));
    else
        g_StoryFlags[f >> 3] &= (u8)~(1 << (f & 7));
}

/* page 3: 1 = switched on by the cheat, 0 = not got (or got in play: see nvalues) */
static u8 cheated(s32 row) { return pbit_get(row) && flag_get(s_done[row].a); }

static s32 rows(s32 page) { return page == 2 ? DONE_COUNT : page ? HIDDEN_COUNT : CHEAT_ROWS; }

/* page 1: the byte of a row (我方弹药无限 stands beside 我方SP不减; nuke.c reads C_NUKE) */
static const u8 s_cheats[CHEAT_ROWS] = { C_SUPPLY, C_PARTS, C_SP, C_AMMO, C_ACTIONS, C_EXP, C_INCOME, C_CAPTURE, C_NUKE };
static volatile u8* cheat_byte(s32 row) { return &CHEAT[s_cheats[row]]; }

/* The game offers the special game only after an ending, so its story expects the marks STG24A / STG24B leave:
   0x53 (the choice to 07B after STG06 / STGX2, scenes up to STG24B) and 0x15 or 0x16 (both open the third route in
   STG05). A special game without an ending gets route A's; one that has either mark keeps what it earned. */
static void cleared_once(void) {
    if (!flag_get(0x15) && !flag_get(0x16))
        flag_put(0x15, 1);
    flag_put(0x53, 1);
}

/* Proc_NewGameSpecial (0x02001396, was `bl Flag_SetGlobal(0x14, 1)`): the title offers the special game on an empty
   save too; the marks of earlier endings are already in the story flags (StoryFlags_ResetAndInherit) */
void Cheat_NewSpecialGame(s32 flag, s32 on) {
    Flag_SetGlobal(flag, on);
    cleared_once();
}

static u8 nvalues(s32 page, s32 row) {
    if (page == 2)
        return (s_done[row].shown_only || (done_get(row) && !cheated(row))) ? 0 : 2;   /* got in play: locked */
    if (page) {
        if (s_hidden[row].arg == THIRD_ROUTE && flag_get(CLEARED_STG05))
            return 0;
        return s_hidden[row].kind == K_SEARCH ? SEARCH_MAX + 1 : 2;
    }
    return (s_cheats[row] == C_EXP || s_cheats[row] == C_INCOME) ? 4 : 2;
}

static u8 value_get(s32 page, s32 row) {
    u8 a;
    if (!page)
        return *cheat_byte(row);
    if (page == 2)
        return cheated(row);
    a = s_hidden[row].arg;
    switch (s_hidden[row].kind) {
    case K_FLAG: return flag_get(a);
    case K_SPMODE: return flag_get(a) && g_SpecialGame;
    case K_SEARCH: return g_SearchCount > SEARCH_MAX ? SEARCH_MAX : g_SearchCount;
    default: return CHEAT[a];
    }
}

static void value_set(s32 page, s32 row, u8 v) {
    u8 a;
    if (!page) {
        *cheat_byte(row) = v;
        return;
    }
    if (page == 2) {
        flag_put(s_done[row].a, v);
        if (v)
            CHEAT[C_PBITS + (row >> 3)] |= (u8)(1 << (row & 7));
        else
            CHEAT[C_PBITS + (row >> 3)] &= (u8)~(1 << (row & 7));
        return;
    }
    a = s_hidden[row].arg;
    switch (s_hidden[row].kind) {
    case K_FLAG: flag_put(a, v); break;
    case K_SPMODE:
        flag_put(a, v);
        g_SpecialGame = v;
        if (v)
            cleared_once();
        break;
    case K_SEARCH: g_SearchCount = v; break;
    default: CHEAT[a] = v; break;
    }
}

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

static void page_draw(s32 page, s32 sel, s32 top) {
    static const u8 s_title[PAGES] = { I_TITLE, I_TITLE2, I_TITLE3 };
    static const u8 s_first[PAGES] = { I_L0, I_G0, I_P0 };
    TextWork tw;
    s32 i;
    Mem_Fill(3, 0, (void*)PAGE_MAP, 0x800, 0x20);
    text_begin(&tw, PAGE_TILE);
    Text_DrawStringMain(&tw, 16, 24, s_str[s_title[page]], 0);
    Text_DrawStringMain(&tw, 160, 24, s_str[I_PG1 + page], 0);
    for (i = top; i < rows(page) && i < top + VISIBLE; i++) {
        u16 y = 48 + 16 * (i - top);
        u8 v = value_get(page, i);
        u8 n = nvalues(page, i);
        tw.colors[1] = (i == sel) ? INK_SEL : INK_NORMAL;
        Text_DrawStringMain(&tw, 32, y, s_str[s_first[page] + i], 0);
        if (page == 2)
            Text_DrawStringMain(&tw, 192, y, s_str[n ? I_NO + (v & 1) : done_get(i) ? I_YES : I_NO], 0);
        else if (n > 4)
            Text_DrawStringMain(&tw, 192, y, s_str[I_N0 + v], 0);
        else if (n == 4)
            Text_DrawStringMain(&tw, 192, y, s_str[I_M1 + (v & 3)], 0);
        else
            Text_DrawStringMain(&tw, 192, y, s_str[I_OFF + (v & 1)], 0);
    }
    tw.colors[1] = INK_NORMAL;
    Text_DrawStringMain(&tw, 16, 176, s_str[I_FOOT3], 0);   /* the d-pad left / right changes a value */
    Text_DrawStringMain(&tw, 104, 176, s_str[I_FOOT], 0);
    Text_DrawStringMain(&tw, 168, 176, s_str[I_FOOT2], 0);
}

static void CheatPage_Run(void) {
    u32 dispcnt = DISPCNT;
    u16 bg3cnt = BG3CNT;
    s32 page = 0, sel = 0, top = 0;
    s32 i;
    for (i = 0; i < CHEAT_ROWS; i++)           /* a fresh record may hold anything outside the range */
        if (value_get(0, i) >= nvalues(0, i))
            value_set(0, i, 0);
    if (CHEAT[C_GALLERY] > 1)
        CHEAT[C_GALLERY] = 0;
    Sound_PlaySE(SE_DECIDE);
    BG3CNT = 0x1E00;                           /* priority 0, chars 0x06000000, map 0x0600F000, 32x32, 16 colours */
    BG3HOFS = 0;
    BG3VOFS = 0;
    page_draw(page, sel, top);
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
        if (t & (PAD_L | PAD_R)) {
            page = (t & PAD_R) ? (page == PAGES - 1 ? 0 : page + 1) : (page ? page - 1 : PAGES - 1);
            sel = 0;
            top = 0;
        } else if (rep & PAD_UP) {
            sel = sel ? sel - 1 : rows(page) - 1;
        } else if (rep & PAD_DOWN) {
            sel = (sel == rows(page) - 1) ? 0 : sel + 1;
        } else if (nvalues(page, sel) == 0) {
            continue;                          /* got in play: only the cursor moves */
        } else if (rep & PAD_LEFT) {
            u8 v = value_get(page, sel);
            value_set(page, sel, v ? v - 1 : nvalues(page, sel) - 1);
        } else if ((rep & PAD_RIGHT) || (t & PAD_A)) {
            u8 v = value_get(page, sel);
            value_set(page, sel, (v + 1 >= nvalues(page, sel)) ? 0 : v + 1);
        } else {
            continue;
        }
        if (sel < top)
            top = sel;
        else if (sel >= top + VISIBLE)
            top = sel - VISIBLE + 1;
        Sound_PlaySE(SE_CURSOR);
        page_draw(page, sel, top);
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
