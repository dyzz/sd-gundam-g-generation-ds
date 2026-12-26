/* The in-game guide (攻略, fifth item of the map START menu): what guide.c (resident, pool A) and guide_page.c
   (in guide.bin, loaded on demand) share. File format: utils/guide.py. Addresses: utils/extract/layout.py GUIDE_*. */
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32; typedef int s32; typedef signed char s8;

void Sys_WaitVBlank(void);
void Sound_PlaySE(s32 id);
void Mem_Copy(s32 ch, const void* src, void* dst, u32 size, s32 unit);
void Mem_Fill(s32 ch, u32 value, void* dst, u32 size, s32 unit);
void File_LoadPart(const char* name, u8** cursor, s32 offset, s32 size);
void Main_SetProc(u32 proc);
void MapSysMenu_Draw(void);
void BgMap_CopyRectAttr(void* screen, s32 x, s32 y, void* layout, s32 tile, s32 palette, s32 attr);

#define R16(a) (*(volatile u16*)(a))
#define R32(a) (*(volatile u32*)(a))
#define U8(a)  (*(volatile u8*)(a))

/* guide.bin: this head (GUIDE_HEAD bytes), the page code, then the tables; `fixed` bytes of it are loaded at
   GUIDE_FILE_RAM, the block of the running stage and the progress block on their own */
typedef struct {
    u8 magic[4];
    u32 fixed;
    u16 ui, text, adv, cells, index, tagWidth, titleX, pad;
    u32 progress, progressSize;
    u8 evMask[16];                      /* gallery bits the progress page counts */
    u32 nuke, nukeSize;                 /* nuke_fx.c, read by nuke.c (NUKE_HEAD_WORD) */
    u32 icons, iconSize;               /* map_icons.c, read at field entry / restore */
} Head;
_Static_assert(sizeof(Head) == GUIDE_HEAD, "guide header size");
#define HD ((const Head*)GUIDE_FILE_RAM)
