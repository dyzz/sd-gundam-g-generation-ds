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
Weapon_IsDisabled = 0x02010001;
Mecha_GetWeaponMaxAmmo = 0x0200FF11;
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
Event_FrameEnd = 0x0202C469;
BtlMsg_FrameEnd = 0x020656D1;
MsgWin_DrawText = 0x0202BC75;
Text_LoadFontPalBg = 0x02013CF5;
Text_LoadFontPalObj = 0x02013CD9;
Mem_Copy = 0x0200D835;
TextWork_InitMode1 = 0x02013D11;
Text_ParseString = 0x020132E1;
Talk_DrawBlock = 0x0202B66D;
BtlTalk_DrawBlock = 0x02065489;
Chara_GetName = 0x0200EFF1;
File_LoadPart = 0x02016FED;
Main_SetProc = 0x02012319;
MapSysMenu_Draw = 0x02017311;
Backup_ReadBlock = 0x02085879;
Save_Crc16 = 0x020129B1;
Save_IsValidMagic = 0x02085D49;
Save_LoadSlot = 0x02085901;
Save_WriteBackstageSlot = 0x020859F5;
Save_WriteMapSlot = 0x02085A65;
Save_ReadSlotSummaryAll = 0x02085AD9; /* replaced by Svc_ReadCards (saveslots.c) */
Save_ListFreeBlocks = 0x02085BF5;     /* replaced by Svc_ListFree */
Save_GetLatestBlock = 0x02085C65;     /* replaced by Svc_GetLatest */
SaveMenu_ReadCards = 0x02084E79;
SaveMenu_CopyBgMaps = 0x02084FC1;
SaveMenu_DrawCards = 0x02085019;
SaveMenu_DrawHeader = 0x0208544D;
Save_FatalErrorHalt = 0x020846E1;
Sub_Update = 0x0209EBAD;
Text_DrawStringBuffered = 0x020136A9;
BtlAnim_GetSprite = 0x02061555;
BtlAnim_GetSubSprite = 0x02061545;
BtlDisp_GetChara = 0x02067995;
BtlDisp_GetMecha = 0x020679AD;
BtlDisp_CountSideMembers = 0x020677A9;
BtlDisp_GetBattleType = 0x02067A61;
BtlEfx_HideTeammates = 0x02097AE1;
BtlTask_MoveSprite = 0x0206C8C5;
BtlTask_IsActive = 0x0206C9BD;
BtlS_WaitFrame = 0x02063C65;
BtlEfx_WaitFrames = 0x02097C41;
BtlEfx_PlaySpriteAnimOnce = 0x02097C59;
BtlEfx_LoadFileToWork = 0x02097819;
BtlEfx_LoadBgImage = 0x020977B1;
BtlEfx_WeaponSe = 0x020975CD;
BtlScene_RefreshBg = 0x02063B91;
BtlScene_TestFlag2000 = 0x020636B5;
BtlScene_RefreshGaugeA = 0x02060EC1;
BtlScene_FadeIn = 0x02060F31;
Bg1_GetCharBase = 0x0201F46D;
Sprite_CreateMain = 0x0200E9D1;
Sprite_DeleteMain = 0x0200E821;
BtlWepFx_Fire3D = 0x02094F6D;
BgMap_CopyRect = 0x0204277D;
BgMap_SetTilePalette = 0x020425F9;
Config_SetOwnBattleAnim = 0x02060D5D;
BstgConfig_InitBg = 0x02051371;
BstgConfig_DrawValues = 0x0205112D;     /* replaced by Set_DrawValues (settings.c) */
BstgConfig_DrawRowCursor = 0x02050B8D;  /* replaced by Set_DrawRowCursor */
BstgConfig_ChangeValue = 0x020509C9;    /* replaced by Set_ChangeValue */
g_SpriteRecs = 0x021BBBB4;
Bios_SetJmp = 0x02000B89;   /* the Thumb veneers of __setjmp / longjmp */
Bios_LongJmp = 0x02002545;
BtlScene_Run = 0x02063EC9;
BtlDemo_CheckAbort = 0x0207E1DD;
BtlS_PlayResultAnim = 0x0207F64D;
BtlBg_ClearState = 0x02067771;
BtlS_RefreshFull = 0x0207FF79;
BtlDisp_CopyFromSim = 0x020583C9;
BtlScene_InitGraphics = 0x02063CF5;
BtlScene_PlaceUnits = 0x02063585;
BtlDisp_GetSideBg = 0x02067A79;
BtlBg_SetupDefault = 0x020676E9;
BtlBg_Setup = 0x02067609;
BrightFade_OutMain = 0x02016375;
BtlScene_BrightFadeIn = 0x02060F61;
BtlAnim_FreeAllSprites = 0x0206356D;
BtlSprAnim_ClearAll = 0x020665F1;
BtlTask_ClearAll = 0x0206CAE5;
BtlScene_InitDispCnt = 0x02063CBD;
BtlMsg_Close = 0x02065005;
Task_Clear = 0x02012741;
Fade_ResetFlags = 0x02016709;
MsgWin_SetBgTileBase = 0x0202B4E9;
MsgWin_SetObjTileBase = 0x0202B4D5;
Scene_TransOut = 0x020120E5;
NNS_SndPlayerStopSeqByPlayerNo = 0x020A5FE9;
Sound_StopRepeatSE = 0x0202D2A5;
MapCmd_CanCapture = 0x0201CCA9;
Capture_CountAdjacentArmy = 0x0201CF51;
Army_IsHostile = 0x0201075D;
Unit_GetArmy = 0x020110C9;
Unit_IsShip = 0x020107B9;
Unit_GetX = 0x02011249;
Unit_GetY = 0x02011219;
Unit_GetMecha = 0x02011369;
Unit_GetHP = 0x020112E5;
Mecha_GetMaxHP = 0x0201011D;
Mecha_GetSizeClass = 0x02010189;
Mecha_GetWeaponName = 0x02010015;
Cell_CountUnits = 0x0201161D;
MapCell_Get = 0x020116A9;
Roster_CountByState = 0x0200FB49;
Map_GetSize = 0x0202CAC9;
Hex_GetDistance = 0x02006E51;
Terrain_IsPassableAt = 0x0200F831;
Unit_GetScatterOffsetX = 0x02010F49;
Unit_GetScatterOffsetY = 0x02010F39;
Unit_SetScatterOffset = 0x02010F21;
MapCmd_Dispatch = 0x0201DE25;
MapCmdMenu_Open = 0x0201DA29;
BgMap_Fill = 0x02014C6D;
Chr_CopyMainBg = 0x02016B75;
TextSprite_CreateMain = 0x020143E5;
Text_SetStringA = 0x02012F59;
Field_FrameEnd = 0x02029B49;
Pilot_GetAttackHitBonus = 0x02098E55;
Pilot_GetDerived = 0x0200F305;
EvBtlCmd_SetSlotField = 0x0209563D;
Unit_GetPilot = 0x020112C5;
Pilot_GetLevel = 0x0200F6D9;
Pilot_GetStateByScript = 0x0200F6F9;
MapAI_EvalTeamHealIDCmd = 0x02005B31;
MapAI_SelectIDCmdSlot = 0x02005CC5;
Pilot_RefreshMods = 0x02096815;
Pilot_GetCmdRangeBase = 0x0200F479;
Pilot_GetCommandRange = 0x02098EA9;
Pilot_GetIDCmdEffect = 0x0200F215;
_s32_div_f = 0x0200225D; /* the Thumb veneer */
MapAI_ChooseTeamWeapons = 0x0200560D;
BtlSim_RunLongRange = 0x0205FC6D;
BtlSim_Init = 0x02060029;
BtlInfo_Main = 0x0205BE25;
Team_EndBattleIDCmds = 0x02026C59;
Roster_GetMecha = 0x0200FC4D;
Roster_SetMecha = 0x0200FC3D;
Roster_SetPilot = 0x0200FC1D;
Mecha_GetVariant = 0x020101C9;
MechaForm_Get = 0x0202D295;
MechaForm_AddVariant = 0x0202D281;
Gallery_RegisterMecha = 0x0202D42D;
FS_ConvertPathToFileID = 0x020A2639;
ENTRY(Qol_Frame)
SECTIONS {
  /* the dialogue log, linked into pool A (L.LOG_CODE_RAM); named first, so the cave's wildcards leave it alone */
  .chatlog 0x0232B600 : { KEEP(*chatlog.c.o(.text.Log_*)) *chatlog.c.o(.text* .rodata* .data* .bss* COMMON) . = ALIGN(4); }
  /* (before .savecore: both are writable and lie in ascending order in one segment)
     the 設定 screen's rows, the frame wait of fastforward.c and the file lookup (fileid.c), over the original functions 0x020509C8..0x02051370 (dead once their
     callers call these) */
  .settings 0x020509C8 : { KEEP(*settings.c.o(.text.Set_*)) *settings.c.o(.text* .rodata* .data* .bss* COMMON)
            KEEP(*fastforward.c.o(.text.Fast_WaitVBlank)) KEEP(*fileid.c.o(.text.File_*)) *fileid.c.o(.text* .rodata* .data* .bss* COMMON) . = ALIGN(4); }
  /* nine save slots, core part: over the original summary / scan functions 0x02085AD8..0x02085D48 (dead once their
     callers call these); its screen part rides in .guide */
  .savecore 0x02085AD8 : { KEEP(*saveslots.c.o(.text.Svc_ListFree .text.Svc_GetLatest .text.Svc_ReadCards))
                          *saveslots.c.o(.text.Svc_Scan .text.Svc_Logical .bss.svc_* .data.svc_* .rodata.svc_*) . = ALIGN(4); }
  /* battle.c, and two functions of cheat.c the cave has no room for (L.BATTLE_CODE_RAM, a hole of pool A's UI bank);
     capture.c (L.CAPTURE_CODE_RAM, pool A below the save slots' card drawing) */
  .capture 0x0232A980 : { KEEP(*capture.c.o(.text.Cap_* .text.Fix_*)) *capture.c.o(.text* .rodata* .data* .bss* COMMON) . = ALIGN(4); }
  .battle 0x0232A1E4 : { KEEP(*battle.c.o(.text.Skip_* .text.Fix_*)) *battle.c.o(.text* .rodata* .data* .bss* COMMON)
            KEEP(*cheat.c.o(.text.Fix_ApplyFormation)) *cheat.c.o(.text.Fix_DropOwnedSlot) . = ALIGN(4); }
  /* the save slots' card drawing (L.SAVE_UI_RAM, pool A below the speaker-plate table); the rest rides in .guide */
  .saveui 0x0232AD40 : { KEEP(*saveslots.c.o(.text.Svu_DrawCards)) *saveslots.c.o(.text.Svu_DrawTabs .text.Svu_Row .rodata.svu_* .bss.svu_* .data.svu_*) . = ALIGN(4); }
  /* repair.c (L.REPAIR_CODE_RAM, pool A between the log's code and the guide's) */
  .repair 0x0232BE00 : { KEEP(*repair.c.o(.text.Fix_*)) *repair.c.o(.text* .rodata* .data* .bss* COMMON) . = ALIGN(4); }
  /* the in-game guide: the resident part (L.GUIDE_CODE_RAM), and its page code as guide.bin holds it
     (L.GUIDE_FILE_RAM + L.GUIDE_HEAD) */
  .guide 0x0232C000 : { KEEP(*guide.c.o(.text.Guide_*)) KEEP(*guide.c.o(.rodata.Guide_Handlers)) *guide.c.o(.text* .rodata* .data* .bss* COMMON) KEEP(*nuke.c.o(.text.Nuke_*))
           KEEP(*saveslots.c.o(.text.Svc_AnyValid .text.Svc_LoadSlot .text.Svc_WriteBackstage .text.Svc_WriteMap .text.Svu_Frame))
           *saveslots.c.o(.text* .rodata* .data* .bss* COMMON) . = ALIGN(4); }
  .guidepage 0x02346040 : { KEEP(*guide_page.c.o(.text.Guide_Page)) *guide_page.c.o(.text* .rodata* .data* .bss* COMMON) . = ALIGN(4); }
  /* how the GP02 fires (L.NUKE_FX_RAM, the end of the battle effects' work area), as guide.bin holds it */
  .nukefx 0x023BF000 : { KEEP(*nuke_fx.c.o(.text.Nuke_FireScene)) *nuke_fx.c.o(.text* .rodata* .data* .bss* COMMON) . = ALIGN(4); }
  .text 0x0212C3D8 : { KEEP(*(.text.Qol_Frame)) KEEP(*(.text.Qol_Config*)) KEEP(*(.text.Cheat_*)) KEEP(*(.text.Fix_*)) KEEP(*(.text.Fast_*)) KEEP(*(.text.Plate_*))
            *(.text*) *(.rodata*) *(.data*) *(.bss*) *(COMMON) . = ALIGN(4); }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.attributes) *(.comment) }
}
