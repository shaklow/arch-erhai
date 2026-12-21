/* Compiled into UiPicker.c only for local Omokage builds. */
STATIC UINTN mArtW, mArtH, mArtY;

STATIC VOID InkLayout (VOID)
{
  UINTN W = mLay.w, H = mLay.h;
  if (W > 8192 || H < 900 || mLay.count > 9)
    return;
  UINTN Canvas = H - 3 * PICKER_BAND_H - H / 50;
  mArtH = W * 9 / 16;
  if (mArtH > Canvas)
    mArtH = Canvas;
  mArtW = mArtH * 16 / 9;
  mArtY = (Canvas - mArtH) / 2;
  UINTN Top = mArtY + mArtH / 4;
  UINTN Step = mArtH * 79 / 1080;
  if (Step < PICKER_FONT_HEIGHT + 6)
    Step = PICKER_FONT_HEIGHT + 6;
  if (Step * mLay.count > Canvas)
    return;
  if (Top + Step * mLay.count > Canvas)
    Top = Canvas - Step * mLay.count;
  // Share the visual rectangles with the original touch hit-test.
  for (UINTN I = 0; I < mLay.count; ++I) {
    struct picker_slot *S = &mLay.slots[I];
    S->x = 0;
    S->y = (pkr_u32)(Top + Step * I);
    S->w = (pkr_u32)(W * 55 / 100);
    S->h = (pkr_u32)(Step - Step / 16);
  }
  mLay.notice_y = (pkr_u32)Canvas;
  mLay.status_y = (pkr_u32)(Canvas + PICKER_BAND_H);
  mLay.hint_y = (pkr_u32)(Canvas + 2 * PICKER_BAND_H);
  mInkActive = TRUE;
}

// Decode one row at a time. Reuse the picker's scratch space for GOP strips.
STATIC VOID InkImage (EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop, CONST UINT8 *Data, UINTN Size,
                      UINTN SW, UINTN SH, UINTN X, UINTN Y, UINTN W, UINTN H)
{
  UINT8 Row[1920];
  UINTN Off = 0, Next = 0, Lines = 0;
  if (W == 0 || H == 0 || SW > sizeof (Row) || W > ARRAY_SIZE (mBuf) ||
      X + W > mLay.w || Y + H > mLay.h)
    return;
  for (UINTN J = 0; J < H; ++J) {
    UINTN Src = J * SH / H;
    while (Next <= Src) {
      for (UINTN I = 0; I < SW; ) {
        if (Off + 2 > Size)
          return;
        UINTN N = Data[Off++];
        UINT8 V = Data[Off++];
        if (!N || N > SW - I)
          return;
        while (N--)
          Row[I++] = V;
      }
      ++Next;
    }
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Dst = mBuf + Lines * W;
    for (UINTN I = 0; I < W; ++I) {
      UINT8 V = Row[I * SW / W];
      Dst[I] = (EFI_GRAPHICS_OUTPUT_BLT_PIXEL)PIX (V, V, V);
    }
    if (++Lines == ARRAY_SIZE (mBuf) / W || J + 1 == H) {
      Gop->Blt (Gop, mBuf, EfiBltBufferToVideo, 0, 0, X, Y + J + 1 - Lines,
                W, Lines, W * sizeof (mBuf[0]));
      Lines = 0;
    }
  }
}

// Keep the full title for MenuRunInternal's status band and the stock picker.
// ArchDiscover assigns a canonical argument path even if only two series exist.
STATIC CONST CHAR16 *InkLabel (CONST UNIXNU_CONFIG *Cfg, UINTN Index,
                               CONST CHAR16 *Label, BOOLEAN *Default)
{
  *Default = FALSE;
  if (mLang && Label) {
    if (!StrCmp (Label, L"Back"))
      return L"\x8FD4\x56DE";
    if (!StrCmp (Label, L"Arch Advanced"))
      return L"Arch \x9AD8\x7EA7\x9009\x9879";
  }
  if (!Index || Index >= Cfg->EntryCount || !Cfg->Entries[0].Id ||
      AsciiStriCmp (Cfg->Entries[0].Id, "back") != 0)
    return Label;
  CONST CHAR16 *Args = Cfg->Entries[Index].ArgsFile;
  if (!Args)
    return Label;
  CONST CHAR16 *Short;
  if (!StrCmp (Args, L"\\boot\\erhai\\linux-erhai\\cmdline"))
    Short = L"Arch Linux";
  else if (!StrCmp (Args, L"\\boot\\erhai\\linux-erhai-lts\\cmdline"))
    Short = L"Arch Linux LTS";
  else if (!StrCmp (Args, L"\\boot\\erhai\\linux-erhai-testing\\cmdline"))
    Short = L"Arch Linux Testing";
  else
    return Label;
  *Default = Label && Label[0] == L'*';
  return Short;
}

// All advances are measured in the brush font's 74-unit row.
STATIC UINTN InkAdvance (UINT16 Cp)
{
  if (Cp >= 32 && Cp <= 126 && mBrush[Cp - 32][4])
    return (UINTN)mBrush[Cp - 32][4];
  return InkHan (Cp) ? 44 : FindGlyph (Cp)->Adv;
}

STATIC VOID InkEntry (EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop, CONST struct picker_slot *S,
                      CONST CHAR16 *Text, BOOLEAN Selected, BOOLEAN Default)
{
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL Paper = PIX (20, 20, 20);
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL Light = PIX (201, 201, 201);
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL Bg = Selected ? Light : Paper;
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL Fg = Selected ? Paper : Light;
  UINTN X = mLay.w * 17 / 100;
  if (Selected)
    InkImage (Gop, mMark, sizeof (mMark), 540, 70, 0, S->y, S->w, S->h);
  else
    FillRect (Gop, 0, S->y, S->w, S->h, Paper);
  if (!Text)
    return;
  // The brush font lacks an asterisk. Render it separately from the label.
  if (Default)
    DrawText (Gop, X - 42, S->y + (S->h - PICKER_FONT_HEIGHT) / 2, X, L"*", Fg, Bg);
  UINTN Width = 0;
  for (CONST CHAR16 *P = Text; *P; ++P)
    Width += InkAdvance (*P);
  if (!Width || Width * S->h / 74 > S->w - X - 48) {
    UINTN Len = 0;
    for (CONST CHAR16 *P = Text; *P; ++P)
      Len += FindGlyph (*P)->Adv;
    if (Len + X + 48 > S->w)
      X = 32;
    DrawText (Gop, X, S->y + (S->h - PICKER_FONT_HEIGHT) / 2, S->w - 24, Text, Fg, Bg);
    return;
  }
  INTN Pen = 0;
  for (; *Text; ++Text) {
    if (*Text < 32 || *Text > 126 || !mBrush[*Text - 32][4]) {
      UINTN Pos = X + (UINTN)Pen * S->h / 74;
      UINTN Advance = InkAdvance (*Text);
      CONST UINT8 *Mask = InkHan (*Text);
      if (Mask) {
        UINTN Size = Advance * S->h / 74;
        DrawHan (Gop, Mask, Pos, S->y + (S->h - Size) / 2, Size, Fg, Bg);
      } else {
        CHAR16 Single[2] = { *Text, 0 };
        DrawText (Gop, Pos, S->y + (S->h - PICKER_FONT_HEIGHT) / 2, S->w - 24, Single, Fg, Bg);
      }
      Pen += (INTN)Advance;
      continue;
    }
    CONST INTN *G = mBrush[*Text - 32];
    INTN Left = (INTN)X + (Pen + G[2]) * (INTN)S->h / 74;
    INTN Top = (45 - G[1] - G[3]) * (INTN)S->h / 74;
    Pen += G[4];
    UINTN W = (UINTN)G[0] * S->h / 74, H = (UINTN)G[1] * S->h / 74;
    if (!W || !H || W * H > ARRAY_SIZE (mBuf) || Left < 0 || Top < 0 ||
        (UINTN)Left + W > S->w || (UINTN)Top + H > S->h)
      continue;
    for (UINTN J = 0; J < H; ++J) {
      for (UINTN I = 0; I < W; ++I) {
        UINTN Bit = (J * G[1] / H) * G[0] + I * G[0] / W;
        mBuf[J*W + I] = (mInk[G[5] + Bit/8] & (128U >> (Bit%8))) ? Fg : Bg;
      }
    }
    Gop->Blt (Gop, mBuf, EfiBltBufferToVideo, 0, 0, (UINTN)Left, S->y + Top,
              W, H, W * sizeof (mBuf[0]));
  }
}
