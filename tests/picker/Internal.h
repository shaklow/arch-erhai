/* Narrow host stubs for the pinned UniXNU graphical picker. */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <strings.h>
#define IN
#define OUT
#define VOID void
#define STATIC static
#define CONST const
#define TRUE true
#define FALSE false
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
typedef bool BOOLEAN;
typedef int8_t INT8;
typedef uint8_t UINT8;
typedef uint16_t UINT16;
typedef uint32_t UINT32;
typedef size_t UINTN;
typedef ptrdiff_t INTN;
typedef __WCHAR_TYPE__ CHAR16;
typedef struct { UINT8 Blue, Green, Red, Reserved; } EFI_GRAPHICS_OUTPUT_BLT_PIXEL;
typedef struct Gop EFI_GRAPHICS_OUTPUT_PROTOCOL;
struct Gop {
  void (*Blt)(struct Gop *, EFI_GRAPHICS_OUTPUT_BLT_PIXEL *, int, UINTN, UINTN, UINTN, UINTN, UINTN, UINTN, UINTN);
};
enum { EfiBltBufferToVideo, EfiBltVideoFill, UniXNUUiGraphics, UniXNUThemePicker,
       UniXNUEntryAction, UniXNUActionReset, UniXNUActionShutdown, UniXNUActionFastboot,
       UniXNUActionTools, UniXNUActionExit };
typedef struct {const char *Id; const CHAR16 *Title; int Type, Action; const CHAR16 *ArgsFile;} UNIXNU_ENTRY;
typedef struct {
  UNIXNU_ENTRY *Entries;
  UINTN EntryCount, Lang, FallbackTimeout;
  const CHAR16 *Title;
  char Error[2], Notice[2];
} UNIXNU_CONFIG;
typedef struct {
  EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop;
  UINTN Width, Height, Mode, Theme, VisibleRows;
  BOOLEAN Portrait;
  CHAR16 Notice[2];
} UNIXNU_UI;
#define AsciiStriCmp strcasecmp
static int StrCmp(const CHAR16 *a, const CHAR16 *b) {
  while (*a && *a == *b) { a++; b++; }
  return *a - *b;
}
#define UnicodeSPrintAsciiFormat(...) abort()
static void UnicodeSPrint(CHAR16 *out, UINTN size, const CHAR16 *fmt, ...) { (void)out; (void)size; (void)fmt; abort(); }
