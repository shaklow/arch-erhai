STATIC BOOLEAN mInkActive;
// Each record contains a big-endian code point and a 64x64 two-bit alpha mask.
STATIC CONST UINT8 *InkHan (UINT16 Cp)
{
  if (Cp < 0x3400 || Cp > 0x9fff)
    return NULL;
  UINTN Lo = 0, Hi = sizeof (mHan) / 1026;
  while (Lo < Hi) {
    UINTN Mid = Lo + (Hi - Lo) / 2;
    CONST UINT8 *Record = mHan + Mid * 1026;
    UINT16 Key = (UINT16)((Record[0] << 8) | Record[1]);
    if (Key == Cp)
      return Record + 2;
    if (Key < Cp)
      Lo = Mid + 1;
    else
      Hi = Mid;
  }
  return NULL;
}

STATIC VOID DrawHan (EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop, CONST UINT8 *Mask,
                     UINTN X, UINTN Y, UINTN Size, EFI_GRAPHICS_OUTPUT_BLT_PIXEL Fg,
                     EFI_GRAPHICS_OUTPUT_BLT_PIXEL Bg)
{
  if (!Size || Size > PICKER_OS_ICON_PX || X + Size > mLay.w || Y + Size > mLay.h)
    return;
  for (UINTN J = 0; J < Size; ++J) {
    for (UINTN I = 0; I < Size; ++I) {
      UINTN N = (J * 64 / Size) * 64 + I * 64 / Size;
      mBuf[J * Size + I] = Blend2 (Fg, Bg, (Mask[N / 4] >> ((N % 4) * 2)) & 3);
    }
  }
  Gop->Blt (Gop, mBuf, EfiBltBufferToVideo, 0, 0, X, Y, Size, Size, Size * sizeof (mBuf[0]));
}
