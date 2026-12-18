// SPDX-License-Identifier: BSD-2-Clause-Patent
// Canonical, bounded subset written by erhai-boot. Never read paths from disk.
#define ARCH_SERIES 3
#define ARCH_INDEX_LIMIT 512

typedef struct {
  CHAR8 Release[ARCH_SERIES][64];
  UINTN Default;
  UINTN Count;
} ARCH_INDEX;

STATIC CONST CHAR8 *mSeriesId[] = {
  "linux-erhai", "linux-erhai-lts", "linux-erhai-testing"
};

STATIC BOOLEAN TakeLiteral (CONST CHAR8 **Text, CONST CHAR8 *Literal)
{
  CONST CHAR8 *Next = *Text;
  while (*Literal != 0) {
    if (*Next++ != *Literal++) {
      return FALSE;
    }
  }
  *Text = Next;
  return TRUE;
}

STATIC BOOLEAN ParseArchIndex (CONST CHAR8 *Text, UINTN Size, ARCH_INDEX *Index)
{
  CONST CHAR8 *Start = Text;
  // The bounded file reader supplies a trailing zero.
  if (Size == 0 || Size > ARCH_INDEX_LIMIT ||
      !TakeLiteral (&Text, "version = 1\ndefault = \"")) {
    return FALSE;
  }
  Index->Count = 0;
  Index->Default = ARCH_SERIES;
  for (UINTN I = 0; I < ARCH_SERIES; I++) {
    CONST CHAR8 *Next = Text;
    if (TakeLiteral (&Next, mSeriesId[I]) && TakeLiteral (&Next, "\"\n[kernels]\n")) {
      Index->Default = I;
      Text = Next;
      break;
    }
  }
  for (UINTN I = 0; I < ARCH_SERIES; I++) {
    CONST CHAR8 *Next = Text;
    Index->Release[I][0] = 0;
    if (!TakeLiteral (&Next, mSeriesId[I]) || !TakeLiteral (&Next, " = \"")) {
      continue;
    }
    if (*Next < '0' || *Next > '9') {
      return FALSE;
    }
    UINTN N = 0;
    while (*Next != '"') {
      CHAR8 C = *Next;
      if (N >= 63 || !((C >= '0' && C <= '9') || (C >= 'a' && C <= 'z') ||
          (C >= 'A' && C <= 'Z') || C == '.' || C == '-' || C == '+' || C == '_')) {
        return FALSE;
      }
      Index->Release[I][N++] = C;
      Next++;
    }
    Index->Release[I][N] = 0;
    if (!TakeLiteral (&Next, "\"\n")) {
      return FALSE;
    }
    Text = Next;
    Index->Count++;
  }
  return (UINTN)(Text - Start) == Size && Index->Default < ARCH_SERIES &&
         Index->Release[Index->Default][0] != 0;
}
