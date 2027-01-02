/* Event fast-forward for SD Gundam G Generation DS (ASGJ), Chinese patch: hold R + A during an event and it
   plays at four times the speed, pages turning by themselves. Compiled into the cheat-page cave by
   build_cave.py (see cheat.c). Thumb, ARMv5TE.
   - Every wait in the game ends in Sys_WaitVBlank. While the keys are held, three frames out of four do not wait
     for the VBlank interrupt: the work of its handler (sprite upload, tasks, VRAM queue) is done at once and the
     game goes on. Sound and the per-frame cheats keep their 60 calls a second (Fast_IsRealFrame).
   - 游戏速度 2 倍 (設定, settings.c) is the same with every second frame, everywhere, no key held.
   - Text pages are drawn at once and do not wait for a key.
   - Only inside an event script (VM_Run), and not in its choice menus or in the BackStage screens it opens.
   R is not read by the game during events. No script instruction is skipped or changed. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int s32;

/* game functions (addresses in qol.ld) */
void OS_WaitIrq(s32 clear, u32 mask);
void SpriteS_VBlankMain(void);
void SpriteS_VBlankSub(void);
void Task_RunAll(void);
void Vram_FlushTransferQueue(void);
void VM_Run(void);
extern void (*const g_EventCmdTable[256])(void);  /* handlers of script command 14:xx */
u8 Config_GetTextSpeed(void);
void Talk_WaitKey(void);
void Talk_WaitFrames(s32 n);
void Talk_Choice(void);

/* ARM code: called by address, so the compiler emits blx */
#define OS_DisableInterrupts ((u32 (*)(void))0x020A4D04)
#define OS_RestoreInterrupts ((u32 (*)(u32))0x020A4D18)

#define PAD_HELD (*(volatile u16*)0x021B6874)
#define PAD_REPEAT (*(volatile u32*)0x021B6878)
#define PAD_TRIG (*(volatile u32*)0x021B687C)
#define PAD_A 0x1
#define PAD_R 0x100
#define SPEED (*(volatile u8*)0x0227E2D7)            /* settings.c: 1 = double, anything else = normal */
#define IRQ_CHECK (*(volatile u32*)0x027C3FF8)     /* bit 0: a VBlank interrupt has come */

/* The stack of the event VM is 0x022923F0..0x022963F0 and is not checked. The scripts' "wait until the sound
   effect has ended" loop leaves words on it every turn, and fast-forward turns it four times as fast; past the
   half the event goes on at normal speed. */
#define VM_SP (*(volatile u32*)0x0227CD10)
#define VM_STACK_HALF 0x022943F0

/* script commands 14:xx that open a screen the player works with */
#define CMD_SORTIE 0xA2                            /* formation on the map */
#define CMD_BSTG_FIRST 0xAC                        /* 0xAC..0xAF and 0xD6..0xD8: BackStage screens */
#define CMD_BSTG_LAST 0xAF
#define CMD_BSTG2_FIRST 0xD6
#define CMD_BSTG2_LAST 0xD8

static struct {
    u8 event;                                      /* an event script is running */
    u8 menu;                                       /* > 0: in a choice menu or another screen */
    u8 count;                                      /* frames since the last one that waited */
    u8 skipped;                                    /* the last Sys_WaitVBlank did not wait, no VBlank passed */
} s_fast;

static s32 Fast_IsOn(void) {
    return s_fast.event && !s_fast.menu && (PAD_HELD & (PAD_R | PAD_A)) == (PAD_R | PAD_A);
}

s32 Fast_IsRealFrame(void) {
    return !s_fast.skipped;
}

/* replaces `bl OS_WaitIrq` in Sys_WaitVBlank (0x02016DE8); linked over the 設定 functions (qol.ld .settings) */
void Fast_WaitVBlank(s32 clear, u32 mask) {
    u32 state, frames = Fast_IsOn() ? 4 : SPEED == 1 ? 2 : 1;
    if (s_fast.event && VM_SP >= VM_STACK_HALF)
        frames = 1;
    if (++s_fast.count < frames) {
        state = OS_DisableInterrupts();
        SpriteS_VBlankMain();
        SpriteS_VBlankSub();
        Task_RunAll();
        Vram_FlushTransferQueue();
        s_fast.skipped = !(IRQ_CHECK & 1);
        IRQ_CHECK &= ~1;
        if (s_fast.skipped) {                      /* the keys are read in the VBlank: a press counts once */
            PAD_TRIG = 0;
            PAD_REPEAT = 0;
        }
        OS_RestoreInterrupts(state);
        return;
    }
    s_fast.count = 0;
    OS_WaitIrq(clear, mask);
    state = OS_DisableInterrupts();                /* the flag stays set after the wait: the next frame must not see it */
    IRQ_CHECK &= ~1;
    OS_RestoreInterrupts(state);
    s_fast.skipped = 0;
}

/* replaces `bl VM_Run` where the game starts an event script */
void Fast_RunEvent(void) {
    u8 event = s_fast.event;
    u8 menu = s_fast.menu;
    s_fast.event = 1;
    s_fast.menu = 0;
    VM_Run();
    s_fast.event = event;
    s_fast.menu = menu;
}

/* the talk windows (event and BackStage): text speed 0 draws the page at once */
u8 Fast_TextSpeed(void) {
    return Fast_IsOn() ? 0 : Config_GetTextSpeed();
}

void Fast_WaitKey(void) {
    if (!Fast_IsOn())
        Talk_WaitKey();
}

void Fast_WaitFrames(s32 n) {
    if (!Fast_IsOn())
        Talk_WaitFrames(n);
}

void Fast_Choice(void) {
    s_fast.menu++;
    Talk_Choice();
    s_fast.menu--;
}

/* the whole of EventCmd_Dispatch (0x0202EE70, called by VM_Run only, which stays as it was): run command 14:cmd.
   The original calls an empty function for a command without a handler, then jumps to address 0. */
void Fast_Dispatch(s32 cmd) {
    u32 c = cmd & 0xFF;
    u32 menu = (c >= CMD_BSTG_FIRST && c <= CMD_BSTG_LAST) || (c >= CMD_BSTG2_FIRST && c <= CMD_BSTG2_LAST)
            || c == CMD_SORTIE;
    s_fast.menu += menu;
    if (g_EventCmdTable[c])
        g_EventCmdTable[c]();
    s_fast.menu -= menu;
}
