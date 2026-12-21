#include "UiPicker.c"

static UINT8 screen[2400][3392];

static void blit(struct Gop *g, EFI_GRAPHICS_OUTPUT_BLT_PIXEL *p, int op,
                 UINTN sx, UINTN sy, UINTN x, UINTN y, UINTN w, UINTN h, UINTN pitch)
{
  assert(g && sx == 0 && sy == 0 && x+w <= mLay.w && y+h <= mLay.h);
  assert(op == EfiBltVideoFill || (pitch == w*sizeof(*p) && w*h <= ARRAY_SIZE(mBuf)));
  for (UINTN j=0; j<h; ++j)
    for (UINTN i=0; i<w; ++i)
      screen[y+j][x+i] = p[op == EfiBltVideoFill ? 0 : j*w+i].Red;
}

int main(int argc, char **argv)
{
  struct Gop g = {blit};
  UNIXNU_ENTRY entries[] = {
    {"macos", L"macOS", 0, 0}, {"linux", L"Arch Linux", 0, 0},
    {"linux-fallback", L"Arch Advanced", 0, 0}, {"android", L"Android", 0, 0},
    {"reset", NULL, UniXNUEntryAction, UniXNUActionReset},
    {"shutdown", NULL, UniXNUEntryAction, UniXNUActionShutdown},
    {"fastboot", NULL, UniXNUEntryAction, UniXNUActionFastboot},
    {"installer", L"Install and update", 0, 0}
  };
  UNIXNU_CONFIG cfg = {.Entries=entries, .EntryCount=ARRAY_SIZE(entries)};
  UNIXNU_UI ui = {.Gop=&g, .Mode=UniXNUUiGraphics, .Theme=UniXNUThemePicker};
  const unsigned modes[][2]={{1600,900},{1920,1080},{3392,2400}};
  for (UINTN k=0; k<ARRAY_SIZE(modes); ++k) {
    ui.Width=modes[k][0]; ui.Height=modes[k][1];
    UniXNUUiPickerInit(&cfg, &ui);
    assert(mInkActive && ui.VisibleRows == 9);
    UniXNUUiPickerDrawFrame(&ui,&cfg);
    for (UINTN i=0; i<mLay.count; i++) {
      struct picker_slot s=mLay.slots[i];
      assert(s.y+s.h <= mLay.notice_y);
      assert(UniXNUUiPickerHitTest(s.x+s.w/2,s.y+s.h/2)==(INTN)i);
      assert(UniXNUUiPickerHitTest(s.x+s.w,s.y+s.h/2)==-1);
      UniXNUUiPickerDrawEntry(&ui,&cfg,i,TRUE);
      assert(screen[s.y+s.h/2][s.w/10] > 120);
      UniXNUUiPickerDrawEntry(&ui,&cfg,i,FALSE);
      assert(screen[s.y+s.h/2][s.w/10] == 20);
    }
    UniXNUUiPickerToggleLang(&ui,&cfg,1);
    BOOLEAN def;
    assert(!StrCmp(InkLabel(&cfg,2,entries[2].Title,&def),L"Arch \x9AD8\x7EA7\x9009\x9879"));
    assert(InkHan(0x4E2D) && InkHan(0x6587) && !InkHan('A') && !InkHan(0x9fff));
    for (UINTN n=0;n<PICKER_GLYPH_COUNT;n++) {
      UINT16 cp=gPickerGlyphs[n].Cp;
      if (cp>=0x3400 && cp<=0x9fff) assert(InkHan(cp));
    }
    UniXNUUiPickerDrawStatus(&ui,0,L"3 \x79D2\x540E\x542F\x52A8 Arch Linux");
    UniXNUUiPickerDrawStatus(&ui,1,gPickerStr[1][PICKER_STR_HINT_TIMER]);
    if (argc>3 && k==2) {
      FILE *zh=fopen(argv[3],"wb");
      assert(zh);
      fprintf(zh,"P5\n3392 2400\n255\n");
      assert(fwrite(screen,1,sizeof(screen),zh)==sizeof(screen));
      fclose(zh);
    }
    UniXNUUiPickerToggleLang(&ui,&cfg,1);
    UniXNUUiPickerDrawEntry(&ui,&cfg,1,TRUE);
    UniXNUUiPickerDrawStatus(&ui,0,L"Booting Arch Linux in 3 s");
    UniXNUUiPickerDrawStatus(&ui,1,gPickerStr[0][PICKER_STR_HINT_TIMER]);
  }
  if (argc>1) {
    FILE *f=fopen(argv[1],"wb");
    assert(f);
    fprintf(f,"P5\n3392 2400\n255\n");
    assert(fwrite(screen,1,sizeof(screen),f)==sizeof(screen));
    fclose(f);
  }
  UNIXNU_ENTRY advanced[] = {
    {"back", L"Back", UniXNUEntryAction, 0},
    {"linux", L"* Arch 7.3.7-perpetua-erhai-7", 0, 0, L"\\boot\\erhai\\linux-erhai\\cmdline"},
    {"linux", L"LTS 7.3.7-perpetua-erhai-lts-1", 0, 0, L"\\boot\\erhai\\linux-erhai-lts\\cmdline"}
  };
  cfg.Entries=advanced;
  cfg.EntryCount=ARRAY_SIZE(advanced);
  UniXNUUiPickerInit(&cfg,&ui);
  assert(mInkActive && ui.VisibleRows == 4);
  BOOLEAN marker;
  assert(!StrCmp(InkLabel(&cfg,0,advanced[0].Title,&marker),L"Back") && !marker);
  assert(!StrCmp(InkLabel(&cfg,1,advanced[1].Title,&marker),L"Arch Linux") && marker);
  assert(!StrCmp(InkLabel(&cfg,2,advanced[2].Title,&marker),L"Arch Linux LTS") && !marker);
  assert(!StrCmp(InkLabel(&cfg,3,L"EN",&marker),L"EN") && !marker);
  UniXNUUiPickerDrawFrame(&ui,&cfg);
  for (UINTN i=0; i<mLay.count; i++) {
    struct picker_slot s=mLay.slots[i];
    assert(UniXNUUiPickerHitTest(s.w/2,s.y+s.h/2)==(INTN)i);
    UniXNUUiPickerDrawEntry(&ui,&cfg,i,i==2);
  }
  assert(!StrCmp(advanced[2].Title,L"LTS 7.3.7-perpetua-erhai-lts-1"));
  UniXNUUiPickerDrawStatus(&ui,2,advanced[2].Title);
  if (argc>2) {
    FILE *f=fopen(argv[2],"wb");
    assert(f);
    fprintf(f,"P5\n3392 2400\n255\n");
    assert(fwrite(screen,1,sizeof(screen),f)==sizeof(screen));
    fclose(f);
  }
  UniXNUUiPickerToggleLang(&ui,&cfg,0);
  assert(!StrCmp(InkLabel(&cfg,0,advanced[0].Title,&marker),L"\x8FD4\x56DE") && !marker);
  assert(InkHan(0x8FD4) && InkHan(0x56DE));
  UniXNUUiPickerToggleLang(&ui,&cfg,0);
  advanced[1].ArgsFile=L"\\boot\\erhai\\linux-erhai-testing\\cmdline";
  assert(!StrCmp(InkLabel(&cfg,1,L"* Testing old",&marker),L"Arch Linux Testing") && marker);
  ui.Portrait=TRUE;
  UniXNUUiPickerInit(&cfg,&ui);
  assert(!mInkActive && !UniXNUUiPickerIsActive(&ui));
}
