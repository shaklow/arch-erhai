"""Compile the user's Omokage assets into a UniXNU source build."""
import io
from pathlib import Path
import re
import struct
from zipfile import ZipFile


def read_asset(archive, name):
    matches = [f for f in archive.infolist() if Path(f.filename).name == name]
    if len(matches) != 1 or matches[0].file_size > 4 * 1024 * 1024:
        raise ValueError(f"expected one bounded {name} in Omokage ZIP")
    return archive.read(matches[0])


def grayscale(archive, name, size):
    from PIL import Image
    with Image.open(io.BytesIO(read_asset(archive, name)), formats=["PNG"]) as image:
        if image.size != size:
            raise ValueError(f"{name} must be {size}")
        rgba = image.convert("RGBA")
        matte = Image.new("L", size, 20)
        matte.paste(rgba.convert("L"), mask=rgba.getchannel("A"))
        return matte.tobytes()


def runs(data, width):
    # Each row is independent. Limit runs to 255 to keep decoding simple.
    result = bytearray()
    for i in range(0, len(data), width):
        for match in re.finditer(rb"(.)\1{0,254}", data[i:i+width], re.S):
            result.extend((len(match[0]), match[0][0]))
    return result


def array(name, data):
    lines = [",".join(map(str, data[i:i+32])) for i in range(0, len(data), 32)]
    return "STATIC CONST UINT8 " + name + "[] = {\n" + ",\n".join(lines) + "\n};\n"


def font(data):
    if not data.startswith(b"FILE\0\0\0\4PFF2"):
        raise ValueError("expected a GRUB PFF2 bitmap font")
    offset, glyphs, bits = 12, {}, bytearray()
    while offset + 8 <= len(data):
        tag, size = struct.unpack_from(">4sI", data, offset)
        offset += 8
        if tag == b"CHIX":
            break
        offset += size
    else:
        raise ValueError("missing font index")
    if size % 9 or offset + size > len(data):
        raise ValueError("invalid font index")
    for code, flags, pos in struct.iter_unpack(">IBI", data[offset:offset+size]):
        if not 32 <= code < 127:
            continue
        w, h, x, y, advance = struct.unpack_from(">HHhhh", data, pos)
        end = pos + 10 + (w*h + 7)//8
        if (flags or code in glyphs or max(w, h, abs(x), abs(y)) > 64
                or not 0 < advance <= 64 or end > len(data)):
            raise ValueError("unsupported brush glyph")
        glyphs[code] = (w, h, x, y, advance, len(bits))
        bits.extend(data[pos+10:end])
    if not all(c in glyphs for c in b" ArchLinuxmacOSAndroidLTSBackTesting"):
        raise ValueError("incomplete brush font")
    rows = ["{" + ",".join(map(str, glyphs.get(c, (0,)*6))) + "}" for c in range(32,127)]
    return array("mInk", bits) + "STATIC CONST INTN mBrush[95][6] = {\n" + ",\n".join(rows) + "\n};\n"


def compile_theme(path):
    with ZipFile(path) as archive:
        bg = runs(grayscale(archive, "background.png", (1920, 1080)), 1920)
        mark = runs(grayscale(archive, "select_c.png", (540, 70)), 540)
        if len(bg) + len(mark) > 768 * 1024:
            raise ValueError("Omokage artwork exceeds firmware budget")
        return (array("mPaper", bg) + array("mMark", mark)
                + font(read_asset(archive, "brush_menu.pf2")))


def stage(manager, assets):
    picker = manager / "UiPicker.c"
    firmware = Path(__file__).resolve().parents[1] / "firmware"
    code = (firmware / "Omokage.h").read_text()
    masks = (firmware / "omokage/han.bin").read_bytes()
    if not masks or len(masks) % 1026 or len(masks) > 256 * 1026:
        raise ValueError("invalid Omokage bitmap atlas")
    codes = [int.from_bytes(masks[i:i+2], "big") for i in range(0, len(masks), 1026)]
    if codes != sorted(set(codes)):
        raise ValueError("expected unique sorted Han characters")
    han = array("mHan", masks) + (firmware / "OmokageHan.h").read_text()
    ui = picker.read_text()
    for token, replacement in (
        ("PIX (0x0A, 0x0B, 0x0E)", "PIX (20, 20, 20)"),
        ("STATIC VOID DrawText (", han + "\nSTATIC VOID DrawText ("),
        ("    INTN                Gx =", """    CONST UINT8 *Mask = mInkActive ? InkHan (*S) : NULL;
    if (Mask && X + G->Adv <= MaxX) {
      DrawHan (Gop, Mask, X, Y + (PICKER_FONT_HEIGHT - G->Adv) / 2, G->Adv, Fg, Bg);
      X += G->Adv;
      continue;
    }
    INTN                Gx ="""),
        ("if (mLay.slots[i].kind != PICKER_SLOT_OS)",
         "if (mInkActive || mLay.slots[i].kind != PICKER_SLOT_OS)"),
        ("VOID UniXNUUiPickerInit (", assets + code + "\nVOID UniXNUUiPickerInit ("),
        ("  mActive = FALSE;", "  mInkActive = FALSE;\n  mActive = FALSE;"),
        ("    Ui->VisibleRows = mLay.count;", "    Ui->VisibleRows = mLay.count;\n    InkLayout ();"),
        ("  EFI_GRAPHICS_OUTPUT_BLT_PIXEL  Fill = mPal[Selected", """  if (mInkActive) {
    BOOLEAN IsDefault;
    Lbl = InkLabel (Config, Index, Lbl, &IsDefault);
    InkEntry (Ui->Gop, S, Lbl, Selected, IsDefault);
    return;
  }
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL  Fill = mPal[Selected"""),
        ("  DrawText (Ui->Gop, 72,", """  if (mInkActive) {
    InkImage (Ui->Gop, mPaper, sizeof (mPaper), 1920, 1080,
              mLay.w - mArtW, mArtY, mArtW, mArtH);
    DrawBanner (Ui, Config);
    return;
  }
  DrawText (Ui->Gop, 72,"""),
    ):
        if ui.count(token) != 1:
            raise ValueError(f"review pinned UiPicker.c near {token[:40]}")
        ui = ui.replace(token, replacement)
    picker.write_text(ui)
