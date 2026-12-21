/* Dialogue log for SD Gundam G Generation DS (ASGJ), all four editions (user request 2026-12-17 「对白记录」, the
   English edition 2026-12-21 「按 SELECT 可以回看要补其他语言」).
   SELECT while a story message is shown (typed, waiting for a key, turning by itself or offering a choice) opens a
   full-screen list of the last LOG_MAX messages on the main screen: Up / Down scroll one message, Left / Right (and
   L / R) one page of four, B closes. The speaker's name is drawn as the story plate draws it: in the Chinese editions
   in the 12x12 dialogue font through the speaker plate's table (nameplate.c, L.PLATE_MAP_RAM), in the English
   edition, which keeps the JP plate, by MsgWin_DrawText itself (8 px names, 10 cells); light blue, switching to light pink and back whenever the speaker's
   character number changes (frameless text without a name does not count); the answer given to a choice is white,
   the other line grey.
   The texts stay where they are (stage file / arm9), so one entry is an address, the speaker and the answer. Each
   message is drawn by the game's own MsgWin_DrawText into the window's OBJ characters and copied to BG characters;
   everything touched is saved first and put back, so the scene behind is frozen and comes back as it was.
   Compiled by build_cave.py with the cave sources, linked apart: the code lives in pool A at L.LOG_CODE_RAM (it
   rides in the UI bank's boot autoload copy), the state at L.LOG_STATE_RAM (not loaded: it outlives a soft reset;
   after a cold boot its key does not fit and the log starts empty). Which plate the ROM has is read from
   MsgWin_DrawText's body tile base (PLATE_BODY): the English build puts the JP plate back (code_patches.json
   "edition": "zh") and keeps the log. Thumb, ARMv5TE. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int s32;

typedef struct { u8* pc; u32 sp, base; } Ctx;      /* g_VMContext */
typedef struct TextWork {
    u8* buf;
    u16 x, row, w, h;
    u8 colors[4];
    u16 pal, penX, penY, tile, count;
    u16 codes[0x21];
    u16* map;
    u8* cellAttr;
    u32 flags;
} TextWork;

/* game functions (addresses in qol.ld) */
void TextWork_InitMode0(TextWork* tw, u16* map);
void TextWork_InitMode1(TextWork* tw, u16* map);
u8* Text_ParseString(TextWork* tw, u8* str, s32 n);
void Talk_DrawBlock(Ctx* ctx);
void BtlTalk_DrawBlock(Ctx* ctx);
void Event_FrameEnd(void);
void BtlMsg_FrameEnd(void);
void Sys_WaitVBlank(void);
s32 MsgWin_DrawText(Ctx* ctx, s32 x, s32 y, s32 shown, u16 tile);
void Text_LoadFontPalBg(s32 slot);
void Text_LoadFontPalObj(s32 slot);
void Mem_Copy(s32 ch, const void* src, void* dst, u32 size, s32 width);
void Mem_Fill(s32 ch, u32 value, void* dst, u32 size, s32 width);
void Sound_PlaySE(s32 se);
u8* Chara_GetName(s32 cid);
extern const u16 g_PlateMap[][2];       /* {renderB cell, atlas cell}, ends with 0, 0 (utils/speaker_plate.py) */

#define R16(a) (*(volatile u16*)(a))
#define R32(a) (*(volatile u32*)(a))
#define g_PC       (*(u8**)0x0227CD0C)              /* g_VMContext.pc */
#define EV_FLAGS   R32(0x0227D3C4)                  /* g_EventData.flags: bit 2 goes on by itself, bit 3 choice */
#define EV_CHOICE  (*(volatile u8*)0x0227D3CE)      /* g_EventData.choice: 1 = the lower line */
#define EV_MODE    (*(volatile u8*)0x0227D3CF)      /* g_EventData.frameMode */
#define EV_SPEAKER R16(0x0227D3D6)
#define EV_SCREEN  R32(0x0227D3D8)                  /* g_EventData.windowScreen */
#define EV_OBJCHR  R16(0x0227D3DE)                  /* g_EventData.windowObjChr */
#define IN_BSTG    (*(volatile u8*)0x0227CC1C)      /* g_InBackstage */
#define PAD_HELD   R16(0x021B6874)
#define PAD_RPT    R16(0x021B6878)
#define PAD_TRIG   R16(0x021B687C)
#define STAGE_FILE ((const u32*)0x0232C800)         /* L.STG_BASE */

enum { K_A = 1, K_B = 2, K_SELECT = 4, K_RIGHT = 0x10, K_LEFT = 0x20, K_UP = 0x40, K_DOWN = 0x80, K_R = 0x100,
       K_L = 0x200 };
#define SE_DECIDE 0x7A
#define SE_CANCEL 0x7B
#define SE_CURSOR 0x91

#define VRAM     0x06000000
#define MAP      ((u16*)0x06007800)
#define VSIZE    0x8000                 /* BG characters 0x0000.. and the map at 0x7800 */
#define OSIZE    0x1000                 /* the window's OBJ characters touched: 128 */
/* the body text's first OBJ tile: the immediate of MsgWin_DrawText's `adds r1, #imm` (body.tile = tile + imm), 0x1C
   after the Chinese 14-cell speaker plate (nameplate.c), the JP 0x14 after a 10-cell plate (the English edition) */
#define PLATE_BODY (*(volatile const u8*)0x0202BD2E)
#define JP_BODY  0x14                   /* 10 cells x 2 rows of the JP name sprite */
#define TILES    162                    /* BG characters of one entry: name 27x2 + body 27x4 */
#define BODY     54
#define ARROW    700
#define ROWS     4                      /* messages on one page */

#define LOG_MAX 128
#define COLOUR  (1u << 27)              /* in a text entry: the name in the second colour */
/* text entry: address (0x02xxxxxx, below 1 << 26) | colour << 27 | choice << 28 (0 none, 1 not answered yet,
   2 upper line, 3 lower line); last: the last speaker with a name | his colour */
typedef struct { u32 key, total, text[LOG_MAX]; u16 speaker[LOG_MAX]; u32 last; } Log;
_Static_assert(sizeof(Log) <= LOG_STATE_END - LOG_STATE_RAM, "log state");
#define s (*(Log*)LOG_STATE_RAM)

/* another stage file has been loaded: the addresses are no longer its texts */
static void sync(void) {
    u32 k = 1;
    s32 i;
    for (i = 0; i < 32; i++)
        k = k * 33 + STAGE_FILE[i];
    if (k != s.key) {
        s.key = k;
        s.total = 0;
        s.last = COLOUR;                /* no speaker yet: the first name is blue */
    }
}

static void add(u8* text, u32 speaker, u32 choice) {
    u32 i, pc = (u32)text;
    sync();
    /* only texts that stay: the stage file and the arm9 image (battle quotes are put together in a work buffer).
       A message that begins with 00 00 is empty, it only opens the window. */
    if ((pc >= 0x021B6860 && pc - 0x0232C800 >= 0x13800) || !(text[0] | text[1]))
        return;
    i = (s.total - 1) & (LOG_MAX - 1);
    if (s.text[i] >> 28 == 1)           /* the answer to the choice before */
        s.text[i] += (1 + EV_CHOICE) << 28;
    if (speaker) {
        if ((s.last ^ speaker) << 16)
            s.last = (~s.last & COLOUR) | speaker;
        pc |= s.last & COLOUR;
    }
    i = s.total++ & (LOG_MAX - 1);
    s.text[i] = pc | choice << 28;
    s.speaker[i] = speaker;
}

/* replaces `bl Text_LoadFontPalObj(15)` in Talk_Open and BtlTalk_Open, made once per message right before the text
   is typed: g_VMContext.pc is its text */
void Log_Message(s32 slot) {
    add(g_PC, EV_SPEAKER, EV_FLAGS >> 3 & 1);
    Text_LoadFontPalObj(slot);
}

/* frameless text (cutscenes, any number of lines): one entry per two lines */
static void block(u8* p) {
    TextWork tw;
    TextWork_InitMode1(&tw, 0);
    while (*p) {
        s32 i;
        add(p, 0, 0);
        for (i = 0; i < 2 && *p; i++) {
            tw.count = 0;
            p = Text_ParseString(&tw, p, 0) + 1;
        }
    }
}

/* replaces `bl Talk_DrawBlock` in Talk_Open */
void Log_Block(Ctx* ctx) {
    block(ctx->pc);
    Talk_DrawBlock(ctx);
}

/* replaces `bl BtlTalk_DrawBlock` in BtlTalk_Open */
void Log_BtlBlock(Ctx* ctx) {
    block(ctx->pc);
    BtlTalk_DrawBlock(ctx);
}

static void cells(s32 x, s32 y, s32 w, s32 h, u32 tile) {
    s32 i, j;
    for (j = 0; j < h; j++)
        for (i = 0; i < w; i++)
            MAP[(y + j) * 32 + x + i] = tile++;
}

/* the speaker's name as a message of one line: its 8 px cells looked up in the plate's table */
static void bigname(u8* out, u32 spk) {
    TextWork tw;
    s32 i;
    const u16 (*m)[2];
    tw.count = 0;
    if (spk) {
        TextWork_InitMode0(&tw, 0);
        Text_ParseString(&tw, Chara_GetName(spk), 0);
    }
    for (i = 0; i < tw.count; i++)
        for (m = g_PlateMap; (*m)[0]; m++)
            if ((*m)[0] == tw.codes[i]) {
                if ((*m)[1] >= 224) {   /* text code of an atlas cell */
                    *out++ = (0xE000 + (*m)[1] - 224) >> 8;
                    *out++ = 0xE000 + (*m)[1] - 224;
                } else
                    *out++ = (*m)[1];
                break;
            }
    out[0] = out[1] = 0;
}

/* the name's colour: palette 14 (blue) or 12 (pink) by bit 27 of its entry */
#define NAME_PAL(e) (0xE000 ^ (s.text[e] >> 14 & 0x2000))

static void page(u32 top, u32 n, u32 ochr) {
    static const u8 s_empty[2] = { 0, 0 };
    u32 i, j, body = PLATE_BODY;
    Ctx c;
    Mem_Fill(3, 0, MAP, 0x600, 0x20);
    for (i = 0; i < ROWS && i < n; i++) {
        u32 e = (top + i) & (LOG_MAX - 1), t = 1 + i * TILES, ans = s.text[e] >> 28;
        u8 nm[48];
        if (body == JP_BODY) {          /* the JP plate: the window draws the name sprite (10 x 2) of the speaker */
            EV_SPEAKER = s.speaker[e];
            c.pc = (u8*)s_empty;
            MsgWin_DrawText(&c, 0, 0, 0, ochr);
            Mem_Copy(3, (void*)(0x06400000 + ochr * 32), (void*)(VRAM + t * 32), JP_BODY * 32, 0x20);
            cells(1, i * 6, 10, 2, t | NAME_PAL(e));
        } else {
            bigname(nm, s.speaker[e]);
            EV_SPEAKER = 0;
            c.pc = nm;
            MsgWin_DrawText(&c, 0, 0, 18, ochr);
            Mem_Copy(3, (void*)(0x06400000 + (ochr + body) * 32), (void*)(VRAM + t * 32), BODY * 32, 0x20);
            cells(1, i * 6, 27, 2, t | NAME_PAL(e));
        }
        EV_SPEAKER = 0;
        j = 0x24;                       /* as Talk_Open: 36 codes at once, then one more each time */
        do
            c.pc = (u8*)(s.text[e] << 5 >> 5);
        while (!MsgWin_DrawText(&c, 0, 0, j++, ochr));
        Mem_Copy(3, (void*)(0x06400000 + (ochr + body) * 32), (void*)(VRAM + (t + BODY) * 32), 108 * 32, 0x20);
        cells(2, i * 6 + 2, 27, 2, (t + BODY) | (ans == 3 ? 0xD000 : 0xF000));
        cells(2, i * 6 + 4, 27, 2, (t + BODY + 54) | (ans == 2 ? 0xD000 : 0xF000));
    }
    if (top != s.total - n)
        MAP[30] = ARROW | 0xF000;
    if (top + ROWS < s.total)
        MAP[23 * 32 + 30] = ARROW | 0xF800;         /* the same arrow, flipped */
}

static const u32 s_arrow[8] = { 0, 0, 0x00011000, 0x00111100, 0x01111110, 0x11111111, 0, 0 };

static void show(void) {
    /* VRAM is saved in a work area the current screen does not use: the battle scene's outside battles and the
       BackStage work area's on the map */
    u8* sv = (u8*)((EV_MODE == 2 || IN_BSTG) ? 0x02340000 : 0x02358000);
    u32 first = s.total > LOG_MAX ? s.total - LOG_MAX : 0, n = s.total - first;
    u32 last = n > ROWS ? s.total - ROWS : first, top = last, t;
    u32 disp, ochr, i, bright, blend, bg, cnt;
    u16 spk = EV_SPEAKER, k;
    void* obj;

    Sound_PlaySE(SE_DECIDE);
    Sys_WaitVBlank();
    disp = R32(0x04000000);
    bright = R16(0x0400006C);
    blend = R16(0x04000050);
    /* the scroll registers cannot be read back, so borrow the layer of the message window, which is never scrolled */
    for (bg = 3; bg > 0; bg--)
        if ((disp >> (8 + bg) & 1) && ((R16(0x04000008 + bg * 2) >> 8) & 31) == ((EV_SCREEN >> 11) & 31))
            break;
    cnt = R16(0x04000008 + bg * 2);
    ochr = EV_OBJCHR << ((disp & 0x10) ? (disp >> 20) & 3 : 0);
    obj = (void*)(0x06400000 + ochr * 32);
    R32(0x04000000) = (disp & 0x00030000) | 0x10;                     /* no layer: backdrop only */
    Mem_Copy(3, (void*)VRAM, sv, VSIZE, 0x20);
    Mem_Copy(3, obj, sv + VSIZE, OSIZE, 0x20);
    Mem_Copy(3, (void*)0x05000000, sv + VSIZE + OSIZE, 0x200, 0x20);
    for (i = 12; i < 16; i++)
        Text_LoadFontPalBg(i);
    R16(0x05000000) = 0x1C42;                                         /* backdrop: dark blue */
    R16(0x050001C2) = 0x7F52;                                         /* names: light blue */
    R16(0x05000182) = 0x66BF;                                         /* names after a change of speaker: pink */
    R16(0x050001A2) = 0x4210;                                         /* the answer not taken: grey */
    Mem_Fill(3, 0, (void*)VRAM, VSIZE, 0x20);
    Mem_Copy(3, s_arrow, (void*)(VRAM + ARROW * 32), 32, 0x20);
    R16(0x04000008 + bg * 2) = 0x0F00;                                /* 16 colours, chars 0, map 15 */
    R16(0x04000050) = 0;
    R16(0x0400006C) = 0;
    page(top, n, ochr);
    Sys_WaitVBlank();
    R32(0x04000000) = (disp & 0x00030000) | 0x10 | (0x100 << bg);
    for (;;) {
        Sys_WaitVBlank();
        if (PAD_TRIG & K_B)
            break;
        k = PAD_RPT;
        t = top;
        if (k & K_UP)
            t--;
        else if (k & K_DOWN)
            t++;
        else if (k & (K_LEFT | K_L))
            t -= ROWS;
        else if (k & (K_RIGHT | K_R))
            t += ROWS;
        if ((s32)(t - first) < 0)
            t = first;
        if ((s32)(t - last) > 0)
            t = last;
        if (t != top) {
            top = t;
            Sound_PlaySE(SE_CURSOR);
            page(top, n, ochr);
        }
    }
    Sound_PlaySE(SE_CANCEL);
    R32(0x04000000) = (disp & 0x00030000) | 0x10;
    EV_SPEAKER = spk;
    Mem_Copy(3, sv, (void*)VRAM, VSIZE, 0x20);
    Mem_Copy(3, sv + VSIZE, obj, OSIZE, 0x20);
    Mem_Copy(3, sv + VSIZE + OSIZE, (void*)0x05000000, 0x200, 0x20);
    Sys_WaitVBlank();
    R16(0x04000008 + bg * 2) = cnt;
    R16(0x04000050) = blend;
    R16(0x0400006C) = bright;
    R32(0x04000000) = disp;
    while (PAD_HELD & (K_A | K_B | K_SELECT | K_DOWN))                 /* the key must not turn the page too */
        Sys_WaitVBlank();
    Sys_WaitVBlank();
}

/* SELECT: none of the replaced callers reads it, but BtlTalk_Open, which shows the rest of the line at once on it
   (and on Up). Messages with flag bit 2 go on by themselves, in step with an animation: not there. */
static void key(void) {
    if ((PAD_TRIG & K_SELECT) && !(EV_FLAGS & 4)) {
        sync();
        if (s.total)
            show();
    }
}

/* replaces `bl Event_FrameEnd` in MsgWin_ChoiceMenu, MsgWin_AutoWait, MsgWin_WaitKey and Talk_Open's typing loop */
void Log_FrameEnd(void) {
    Event_FrameEnd();
    key();
}

/* replaces `bl BtlMsg_FrameEnd` in BtlTalk_Open's typing loop */
void Log_BtlFrameEnd(void) {
    BtlMsg_FrameEnd();
    key();
}
