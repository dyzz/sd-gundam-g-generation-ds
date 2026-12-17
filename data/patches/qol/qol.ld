NNS_SndMain = 0x020A5981;
Sys_WaitVBlank = 0x02016DE1;
Sound_PlaySE = 0x0209E87D;
Mem_Fill = 0x0200D85D;
TextWork_InitMode0 = 0x02013D65;
Text_DrawStringMain = 0x02013449;
Cursor_PalFlashMain = 0x020424B9;
Fade_OutType = 0x02044D29;
Unit_GetMapStat = 0x020113A9;
Rand_Range = 0x02011E8D;
Pilot_GetClass = 0x0200F5E5;
Save_ApplyFormation = 0x0208610D;
Gba_GetLinkState = 0x020324DD;
Flag_SetGlobal = 0x0202D529;
OS_WaitIrq = 0x02016E21; /* the Thumb veneer; OS_WaitIrq itself is ARM code */
SpriteS_VBlankMain = 0x0200DBF9;
SpriteS_VBlankSub = 0x0200DBED;
Task_RunAll = 0x020126ED;
Vram_FlushTransferQueue = 0x0200D6E9;
VM_Run = 0x02032061;
g_EventCmdTable = 0x021B431C;
Config_GetTextSpeed = 0x02060E2D;
Talk_WaitKey = 0x0202BAA1;
Talk_WaitFrames = 0x0202BA51;
Talk_Choice = 0x0202B965;
TextWork_CommitMain = 0x02013705;
Text_DrawCodes = 0x02013221;
Talk_Open = 0x0202BB19;
Win_SetRect = 0x0201EEB5;
BgMap_CopyRectAttr = 0x02016985;
g_EventSpeaker = 0x0227D3D6;
g_PlateMap = 0x0232B000; /* L.PLATE_MAP_RAM */
ENTRY(Qol_Frame)
SECTIONS {
  . = 0x0212C3D8;
  .text : { KEEP(*(.text.Qol_Frame)) KEEP(*(.text.Qol_Config*)) KEEP(*(.text.Cheat_*)) KEEP(*(.text.Fix_*)) KEEP(*(.text.Fast_*)) KEEP(*(.text.Plate_*))
            *(.text*) *(.rodata*) *(.data*) *(.bss*) *(COMMON) . = ALIGN(4); }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.attributes) *(.comment) }
}
