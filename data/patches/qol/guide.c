/* The in-game guide's resident part (pool A, L.GUIDE_CODE_RAM): the menu handler that loads the page code, the START
   menu window with five items, and the menu's handler table. */
#include "guide.h"

static const char s_name[] = "guide.bin";

static void part(u32 to, s32 off, s32 size) { u8* p = (u8*)to; File_LoadPart(s_name, &p, off, size); }

/* handler of the menu item, in the place of the operation list's: guide.bin's fixed part goes to the work buffer and
   its code runs there. Caches: the loaded bytes out to memory, then no stale instruction line. */
void Guide_Open(void) {
    u32 n;
    part(GUIDE_FILE_RAM, 0, GUIDE_HEAD);
    n = HD->fixed;
    part(GUIDE_FILE_RAM, 0, n);
    ((void (*)(u32, u32))0x020A47EC)(GUIDE_FILE_RAM, n);        /* DC_StoreRange */
    ((void (*)(void))0x020A4824)();                             /* DC_WaitWriteBufferEmpty */
    ((void (*)(u32, u32))0x020A483C)(GUIDE_FILE_RAM, n);        /* IC_InvalidateRange */
    ((void (*)(void))(GUIDE_PAGE_RAM | 1))();                   /* Guide_Page */
    Main_SetProc(0x0201E5B1);                                   /* back to the player phase */
}

/* the menu window with five items (page 0 of MapSysMenu_Draw; everything else stays with the original) */
#define GFX ((void**)0x021692DC)
#define MENU_SCREEN ((void*)0x022A1018)
typedef struct { u8 cursor, confirm, obj, page; } SysMenu;
#define g_SysMenu (*(volatile SysMenu*)0x0227CC9C)
static void row(s32 x, s32 y, s32 i) { BgMap_CopyRectAttr(MENU_SCREEN, x, y, GFX[i], 0, 0x10, 9); }
void Guide_MenuDraw(void) {
    s32 i;
    MapSysMenu_Draw();
    if (g_SysMenu.confirm || g_SysMenu.page) return;
    Mem_Fill(3, 0, MENU_SCREEN, 0x500, 0x20);
    row(9, 6, 2);                                               /* frame: top, two middles, bottom */
    row(9, 7, 3);
    row(9, 9, 3);
    row(9, 17, 4);
    for (i = 0; i < 5; i++) row(10, i * 2 + 7, i + 5);
    row(10, g_SysMenu.cursor * 2 + 7, g_SysMenu.cursor + 12);
    *(volatile short*)(0x021BBBB4 + (g_SysMenu.obj - 1) * 0x30 + 0x0C) -= 8;
    Mem_Copy(3, MENU_SCREEN, (void*)0x0600C000, 0x500, 0x20);
}

/* MapSysMenu's handlers (0x0216B8B4): START 1-4, SELECT 4-5 (the SELECT page adds 4 to its cursor, here 5) */
__attribute__((section(".rodata.Guide_Handlers"), used)) const u32 Guide_Handlers[7] = {
    0, 0x020211B5, 0x020210F9, 0x020213F5, (u32)Guide_Open, 0x020214A9, 0x02021559,
};
