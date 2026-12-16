#!/usr/bin/env python3
"""Install the kernel menu overlay in a disposable pinned macOS checkout."""
from pathlib import Path
import sys
import tomllib

root = Path(__file__).resolve().parents[1]
checkout = Path(sys.argv[1])
manager = checkout / "firmware/boot-manager"
pin = tomllib.loads((checkout / "pins/firmware.lock.toml").read_text())["unixnu"]
if pin["commit"] != "47657585ad2b357de7d544e7bd94057d0cef6c13":
    raise SystemExit("review kernel menu against the new UniXNU pin")
target = manager / "unixnu-boot-manager.patch"
patch = target.read_text()
if "ArchDiscover (" in patch:
    raise SystemExit("prepare a new checkout instead of reapplying the menu patch")
patch += (root / "patches/unixnu/series.patch").read_text()
for header in ("ErhaiSeries.h", "ErhaiSeriesMenu.h"):
    lines = (root / "firmware" / header).read_text().splitlines()
    patch += f"--- /dev/null\n+++ b/package/UniXNUPkg/Library/UniXNULib/{header}\n"
    patch += f"@@ -0,0 +1,{len(lines)} @@\n"
    patch += "".join("+" + line + "\n" for line in lines)
picker = manager / "UiPicker.c"
ui = picker.read_text()
needle = '  mLang ^= 1U;'
if ui.count(needle) != 1:
    raise SystemExit("review picker language handling")
picker.write_text(ui.replace(needle, needle + '\n  Config->Lang = mLang;'))
target.write_text(patch)
