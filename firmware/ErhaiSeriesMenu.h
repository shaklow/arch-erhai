// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "ErhaiSeries.h"

typedef struct {
  CHAR16 Path[96], Initrd[96], Dtb[96], Args[96], Label[96];
} ARCH_FILES;

STATIC ARCH_FILES mArchFiles[ARCH_SERIES];
STATIC UNIXNU_ENTRY mChoices[ARCH_SERIES + 1];
STATIC UINTN mChoiceCount;
STATIC UNIXNU_ENTRY *mAdvanced;

STATIC VOID ArchDiscover (UNIXNU_CONFIG *Config)
{
  STATIC CONST CHAR8 *Names[] = { "Arch", "LTS", "Testing" };
  UNIXNU_ENTRY *Linux = NULL;
  UINTN Slot = Config->EntryCount;
  ARCH_INDEX Index;
  CHAR8 *Text;
  UINTN Size;
  mAdvanced = NULL;
  mChoiceCount = 0;
  for (UINTN I = 0; I < Config->EntryCount; I++) {
    UNIXNU_ENTRY *E = &Config->Entries[I];
    if (E->Type != UniXNUEntryLinux || E->Id == NULL) {
      continue;
    }
    if (AsciiStrCmp (E->Id, "linux") == 0) {
      Linux = E;
    } else if (AsciiStrCmp (E->Id, "linux-fallback") == 0) {
      Slot = I;
    }
  }
  // Missing or damaged metadata leaves the two fixed recovery paths intact.
  if (Linux == NULL || Linux->Volume == NULL || Slot == Config->EntryCount ||
      Config->DefaultIndex == Slot ||
      EFI_ERROR (ArchReadIndex (Linux->Volume, &Text, &Size))) {
    return;
  }
  BOOLEAN Valid = ParseArchIndex (Text, Size, &Index);
  FreePool (Text);
  if (!Valid) {
    return;
  }
  ZeroMem (mChoices, sizeof (mChoices));
  mChoices[0].Id = "back";
  mChoices[0].Title = L"Back";
  mChoices[0].Type = UniXNUEntryAction;
  mChoiceCount = 1;
  for (UINTN I = 0; I < ARCH_SERIES; I++) {
    if (!Index.Release[I][0]) {
      continue;
    }
    ARCH_FILES *F = &mArchFiles[I];
    UnicodeSPrint (F->Path, sizeof (F->Path), L"\\boot\\erhai\\%a\\vmlinuz", mSeriesId[I]);
    UnicodeSPrint (F->Initrd, sizeof (F->Initrd), L"\\boot\\erhai\\%a\\initrd.img", mSeriesId[I]);
    UnicodeSPrint (F->Dtb, sizeof (F->Dtb), L"\\boot\\erhai\\%a\\dtb", mSeriesId[I]);
    UnicodeSPrint (F->Args, sizeof (F->Args), L"\\boot\\erhai\\%a\\cmdline", mSeriesId[I]);
    if (!UniXNUFileExists (Linux->Volume, F->Path) || !UniXNUFileExists (Linux->Volume, F->Initrd) ||
        !UniXNUFileExists (Linux->Volume, F->Dtb) || !UniXNUFileExists (Linux->Volume, F->Args)) {
      return;
    }
    UnicodeSPrint (F->Label, sizeof (F->Label), L"%a%a %a",
                   I == Index.Default ? "* " : "", Names[I], Index.Release[I]);
    UNIXNU_ENTRY *Choice = &mChoices[mChoiceCount++];
    *Choice = *Linux;
    Choice->Title = F->Label;
    Choice->Path = F->Path;
    Choice->Initrd = F->Initrd;
    Choice->Dtb = F->Dtb;
    Choice->ArgsFile = F->Args;
  }
  if (Index.Count == 1) {
    Config->EntryCount--;
    for (UINTN I = Slot; I < Config->EntryCount; I++) {
      Config->Entries[I] = Config->Entries[I + 1];
    }
    if (Config->DefaultIndex > Slot) {
      Config->DefaultIndex--;
    }
    return;
  }
  mAdvanced = &Config->Entries[Slot];
  mAdvanced->Title = L"Arch Linux Advanced";
}
