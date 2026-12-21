#!/bin/bash
set -euo pipefail
mkdir out
scripts/prepare-unixnu.sh "$PWD/up"
cd up
python3 - <<'PY'
import tomllib, subprocess
from pathlib import Path
pins=tomllib.loads(Path('pins/firmware.lock.toml').read_text())
for item in [*pins['tree'], pins['unixnu'], pins['ext4']]:
    path=Path('uefi')/item['path'] if 'path' in item else Path('ext4' if 'directory' in item else 'unixnu')
    subprocess.run(['git','init','-q',path],check=True)
    subprocess.run(['git','-C',path,'fetch','--depth=1',item['url'],item['commit']],check=True)
PY
python3 tools/fw-prepare-diagnostic.py --uefi uefi --unixnu unixnu --ext4 ext4 --secpart firmware/vendor/erhai/SecParti.cfg --output tree
python3 tools/boot-stage-darwin.py tree --esp-name macos_esp
python3 tools/uefi-ufs-stage.py --tree tree --esp-name macos_esp --linux-rootfs-name linux_rootfs
sed 's@^build -p@build -m UniXNUPkg/Application/UniXNU/UniXNU.inf -p@' tools/fw-compile-diagnostic.sh > compile.sh
(cd tree && bash ../compile.sh)
cp "$(find tree/Build -path '*/AARCH64/UniXNU.efi' -print -quit)" ../out/
sed -i 's/已预留分区，之后单独安装/自动下载并安装 Denial 桌面/;s/root partition reserved, install separately/automatic Denial desktop install/' boot/installer/ui/ui.c
python3 - <<'PY'
import runpy,subprocess
from pathlib import Path
ui=runpy.run_path('boot/installer/ui/build')
out=Path('ui-build').resolve()
ui['prepare'](out,out/'inputs')
ui['ninja'](out/'obj',out/'src',ui['UI'],f"clang --target=aarch64-linux-gnu --sysroot={out}/src/sysroot",
            '-DERHAI_UI_DEVICE','-static -fuse-ld=lld -Wl,--gc-sections -Wl,-s -Wl,--build-id=none -lm -lpthread')
subprocess.run(['ninja','-C',out/'obj','-j4'],check=True)
PY
cp ui-build/obj/erhai-installer-ui ../out/
file ../out/*
