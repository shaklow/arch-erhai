// SPDX-License-Identifier: BSD-2-Clause-Patent
// Exercise the actual firmware discovery code without EFI devices.
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include <stdarg.h>

#define CHAR8 char
#define CHAR16 wchar_t
#define UINTN size_t
#define BOOLEAN int
#define VOID void
#define STATIC static
#define CONST const
#define TRUE 1
#define FALSE 0
#define UniXNUEntryLinux 1
#define UniXNUEntryAction 2
#define AsciiStrCmp strcmp
#define FreePool free
#define ZeroMem(p,n) memset(p,0,n)
#define EFI_ERROR(x) (x)

typedef struct {
    int Type; void *Volume;
    char *Id;
    wchar_t *Title, *Path, *Initrd, *Dtb, *ArgsFile;
} UNIXNU_ENTRY;
typedef struct {
    UNIXNU_ENTRY *Entries;
    size_t EntryCount, DefaultIndex;
} UNIXNU_CONFIG;
static char data[1024];
static int missing;

static int ArchReadIndex(void *vol, char **out, size_t *len) {
    assert(vol != NULL);
    *len = strlen(data);
    *out = strdup(data);
    return 0;
}
static int UniXNUFileExists(void *vol, const wchar_t *path) {
    assert(vol != NULL && wcsstr(path, L"\\boot\\erhai\\linux-erhai") == path);
    return !missing;
}
static void UnicodeSPrint(wchar_t *out, size_t size, const wchar_t *format, ...) {
    wchar_t fmt[128];
    wcscpy(fmt, format);
    for (wchar_t *f = fmt; *f; f++)
        if (*f == '%' && f[1] == 'a') f[1] = 's';
    va_list ap;
    va_start(ap, format);
    assert(vswprintf(out, size / sizeof(*out), fmt, ap) > 0);
    va_end(ap);
}
#include "../firmware/ErhaiSeriesMenu.h"

int main(void) {
    UNIXNU_ENTRY entries[] = {
        {.Id="linux", .Type=1, .Volume=data, .Path=L"current"},
        {.Id="linux-fallback", .Type=1, .Volume=data, .Title=L"fallback"},
        {.Id="android", .Type=2}
    };
    UNIXNU_CONFIG cfg = { entries, 3, 2 };
    ARCH_INDEX idx;
    const char *base = "version = 1\ndefault = \"linux-erhai\"\n[kernels]\nlinux-erhai = \"7.3.7-erhai-4\"\n";
    strcpy(data, base);
    strcat(data, "linux-erhai-testing = \"7/../../bad\"\n");
    ArchDiscover(&cfg);
    assert(!mAdvanced && cfg.EntryCount == 3);
    assert(!ParseArchIndex(data, 513, &idx));
    strcpy(data, base);
    assert(!ParseArchIndex(data, strlen(data)+1, &idx));
    strcat(data, "linux-erhai-lts = \"7.3.7-lts\"\nlinux-erhai-testing = \"7.3.7-testing\"\n");
    missing = 1;
    ArchDiscover(&cfg);
    assert(!mAdvanced && cfg.EntryCount == 3);
    missing = 0;
    ArchDiscover(&cfg);
    assert(mAdvanced == entries+1 && mChoiceCount == 4);
    assert(mChoices[1].Title[0] == '*' && !strcmp(mChoices[0].Id, "back"));
    assert(!wcscmp(mChoices[3].ArgsFile, L"\\boot\\erhai\\linux-erhai-testing\\cmdline"));
    assert(!strcmp(mChoices[3].Id, "linux") && !wcscmp(entries[0].Path, L"current"));
    strcpy(data, base);
    ArchDiscover(&cfg);
    assert(!mAdvanced && cfg.EntryCount == 2 && cfg.DefaultIndex == 1);
    assert(!strcmp(entries[1].Id, "android"));
}
