"""Device-free checks against the actual boot-switch executable."""
from pathlib import Path
import os
import struct
import subprocess
import sys
import tempfile
import zlib


def record(seq, linux):
    data = struct.pack('<4sII3xB44x', b'BGRD', 1, seq, linux)
    return data + struct.pack('<I', zlib.crc32(data)) + bytes(4032)


with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    (root/'chosen').mkdir()
    (root/'chosen/erhai,installed-os').write_bytes(bytes.fromhex('0000000c'))
    sdam, nv = root/'sdam', root/'nvram'
    blank = bytes(8192)
    legacy = bytearray(128)
    legacy[0x44] = 4
    legacy[0x50:0x58] = bytes.fromhex('02fd 0000 12ed 01fe')
    cleared = legacy.copy()
    cleared[0x52:0x58] = bytes(6)

    def call(*args, ok=True):
        proc = subprocess.run([sys.argv[1], *args, '--mailbox-file', sdam, '--nvram-file', nv],
                              env=dict(os.environ, BOOT_SWITCH_DT_DIR=folder), capture_output=True, text=True)
        assert (proc.returncode == 0) == ok, (proc, proc.stderr)
        return proc.stdout

    for image in (blank, record(1, 0) + bytes(4096)):
        nv.write_bytes(image)
        sdam.write_bytes(legacy)
        assert 'guard-backend=sdam' in call('dump')
        assert 'boot_bin:1 macos:2 linux:1' in call('dump')
        call('clear-attempts')
        call('clear-attempts')
        assert sdam.read_bytes() == cleared and nv.read_bytes() == image
        sdam.write_bytes(legacy)
        call('next', 'linux', '--no-reboot')
        assert sdam.read_bytes()[0x50:0x58] == bytes.fromhex('03fc') + bytes(6)
        assert nv.read_bytes() == image

    sdam.write_bytes(legacy)
    nv.write_bytes(record(8, 1) + record(9, 2))
    assert 'guard-backend=nvram' in call('dump')
    call('clear-attempts')
    call('clear-attempts')
    assert nv.read_bytes() == record(10, 0) + record(9, 2)
    assert sdam.read_bytes() == legacy

    for bad in (blank[:4096], b'BGRD' + blank[4:]):
        nv.write_bytes(bad)
        call('clear-attempts', ok=False)
        assert nv.read_bytes() == bad and sdam.read_bytes() == legacy
    nv.write_bytes(blank)
    legacy[0x57] = 0
    sdam.write_bytes(legacy)
    call('clear-attempts', ok=False)
    assert sdam.read_bytes() == legacy and nv.read_bytes() == blank
