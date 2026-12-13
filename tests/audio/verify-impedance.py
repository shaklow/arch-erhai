#!/usr/bin/env python3
"""Run host-side fault injection on the actual patched WCD939x measurement code."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
codec = Path("sound/soc/codecs/wcd939x.c")
if len(sys.argv) != 2:
    sys.exit("Usage: python3 tests/audio/verify-impedance.py CLEAN_KERNEL_TREE")

with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    (work / codec).parent.mkdir(parents=True)
    (work / codec).write_bytes((Path(sys.argv[1]) / codec).read_bytes())
    subprocess.run(["git", "apply", f"--include={codec}", root / "kernel/erhai-headset.patch"],
                   cwd=work, check=True)
    text = (work / codec).read_text()

    def section(start, end):
        i = text.index(start)
        return text[i:text.index(end, i)]

    code = section("/* Selected by WCD939X_MBHC_GET_C1", "static void wcd939x_mbhc_gnd_det_ctrl")
    defs = section("#define WCD939X_ZDET_VAL_32", "#define WCD939X_ANA_MBHC_ZDET_CONST")
    defs += next(line for line in text.splitlines()
                 if line.startswith("#define WCD939X_ANA_MBHC_ZDET_CONST")) + "\n"
    defs += section("struct zdet_param {", "struct wcd939x_priv {")
    # Unique IDs for symbolic fields. The two result registers carry full bytes.
    fields = set(re.findall(r"\bWCD[A-Z0-9_]+", code)) - set(re.findall(r"#define (\w+)", defs))
    defs += "enum { " + ", ".join(sorted(fields)) + " };\n"
    defs += "#define WCD939X_MBHC_RESULT_1_Z_RESULT_LSB 255\n"
    defs += "#define WCD939X_MBHC_RESULT_2_Z_RESULT_MSB 255\n"
    (work / "fields.h").write_text(defs)
    (work / "measurement.h").write_text(code)
    subprocess.run(["gcc", "-O2", "-fsanitize=undefined", "-fno-sanitize-recover=all",
                    "-I", work, Path(__file__).with_name("impedance.c"), "-o", work / "check"],
                   check=True)
    subprocess.run([work / "check"], check=True)
