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
ENTRY(Qol_Frame)
SECTIONS {
  . = 0x0212C3D8;
  .text : { KEEP(*(.text.Qol_Frame)) KEEP(*(.text.Qol_Config*)) KEEP(*(.text.Cheat_*)) KEEP(*(.text.Fix_*))
            *(.text*) *(.rodata*) *(.data*) *(.bss*) *(COMMON) . = ALIGN(4); }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.attributes) *(.comment) }
}
