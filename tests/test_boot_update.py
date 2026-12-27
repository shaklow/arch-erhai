import contextlib
import gzip
import hashlib
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import io
import json
import lzma
from pathlib import Path
import struct
import tempfile
import tomllib
from types import SimpleNamespace
import unittest
from unittest.mock import patch


BOOT_TOOL = Path(__file__).resolve().parents[1] / "packages/erhai-boot/erhai-boot"
spec = spec_from_loader("erhai_boot_update_test", SourceFileLoader("erhai_boot_update_test", str(BOOT_TOOL)))
boot_tool = module_from_spec(spec)
spec.loader.exec_module(boot_tool)


def build_newc_cpio(members):
    out = bytearray()
    for ino, (name, content) in enumerate(members.items(), start=1):
        name_bytes = name.encode("utf-8") + b"\0"
        fields = [ino, 0o100644, 0, 0, 1, 0, len(content), 0, 0, 0, 0, len(name_bytes), 0]
        out.extend(b"070701" + b"".join(f"{value:08x}".encode("ascii") for value in fields) + name_bytes)
        out.extend(bytes(-len(out) % 4))
        out.extend(content)
        out.extend(bytes(-len(out) % 4))
    trailer = b"TRAILER!!!\0"
    fields = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(trailer), 0]
    out.extend(b"070701" + b"".join(f"{value:08x}".encode("ascii") for value in fields) + trailer)
    out.extend(bytes(-len(out) % 4))
    return bytes(out)


def build_android_v2_installer(
    *,
    version="0.16.0",
    tag="tablet-v0.16.0-2",
    include_arch=True,
    legacy_kernel_gz_key=False,
    tamper_cmdline=False,
    tamper_dtb=False,
    tamper_kernel=False,
):
    kernel = b"MZ" + b"\x00" * 54 + b"ARMd" + b"test-kernel-payload" * 16
    kernel_gz = gzip.compress(kernel, compresslevel=9, mtime=0)
    dtb = b"\xd0\x0d\xfe\xed" + struct.pack(">I", 64) + b"\x00" * 56
    meta = {
        "version": version,
        "url": f"https://github.com/shaklow/arch-erhai/releases/download/{tag}/installer.img",
        "dtb_sha256": hashlib.sha256(b"wrong-dtb" if tamper_dtb else dtb).hexdigest(),
    }
    if legacy_kernel_gz_key:
        meta["kernel_gz_sha256"] = hashlib.sha256(b"wrong" if tamper_kernel else kernel_gz).hexdigest()
    else:
        meta["kernel_sha256"] = hashlib.sha256(b"wrong" if tamper_kernel else kernel).hexdigest()
    members = {"etc/erhai-installer.json": json.dumps(meta).encode("utf-8")}
    if include_arch:
        members["opt/erhai/arch.json"] = json.dumps({"base": "https://example.invalid", "parts": []}).encode("utf-8")
    ramdisk = lzma.compress(build_newc_cpio(members), check=lzma.CHECK_CRC32)
    initrd_sha = "0" * 64 if tamper_cmdline else hashlib.sha256(ramdisk).hexdigest()
    cmdline = f"console=tty0 erhai.initrd_sha256={initrd_sha}".encode("ascii")

    page = 4096
    align = lambda n: -(-n // page) * page
    header = bytearray(page)
    header[0:8] = b"ANDROID!"
    struct.pack_into("<I", header, 8, len(kernel_gz))
    struct.pack_into("<I", header, 16, len(ramdisk))
    struct.pack_into("<I", header, 36, page)
    struct.pack_into("<I", header, 40, 2)
    header[64 : 64 + len(cmdline)] = cmdline
    struct.pack_into("<I", header, 1648, len(dtb))

    image = bytearray(header)
    image.extend(kernel_gz)
    image.extend(bytes(align(len(kernel_gz)) - len(kernel_gz)))
    image.extend(ramdisk)
    image.extend(bytes(align(len(ramdisk)) - len(ramdisk)))
    image.extend(dtb)
    image.extend(bytes(align(len(dtb)) - len(dtb)))
    return bytes(image), {"Image": kernel, "initramfs.img": ramdisk, "erhai.dtb": dtb, "cmdline": cmdline + b"\n"}


class FakeResponse:
    def __init__(self, payload):
        self._buf = io.BytesIO(payload)
        self.headers = {"Content-Length": str(len(payload))}

    def read(self, n=-1):
        return self._buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class FakeOpener:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def open(self, request, timeout=None):
        url = request.full_url if hasattr(request, "full_url") else request
        self.calls.append(url)
        if url not in self.responses:
            raise AssertionError(f"unexpected URL requested: {url}")
        return FakeResponse(self.responses[url])


SAMPLE_UNIXNU_TOML = """version = 1

[boot]
default = "macos"
timeout = 3

[[entry]]
id = "macos"
title = "macOS"
type = "xnu"
path = "/EFI/DARWIN/BOOT.BIN"

[[entry]]
id = "linux"
title = "Arch Linux"
type = "linux"
volume = "linux_rootfs"
path = "/boot/erhai/current/vmlinuz"
initrd = "/boot/erhai/current/initrd.img"
dtb = "/boot/erhai/current/dtb"
args_file = "/boot/erhai/current/cmdline"
"""


class BootUpdateTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.tmp = Path(scratch.name)
        self.esp = self.tmp / "esp"
        self.esp.mkdir()
        self.menu_path = self.esp / boot_tool.UNIXNU_MENU
        self.menu_path.parent.mkdir(parents=True)
        self.menu_path.write_text(SAMPLE_UNIXNU_TOML, encoding="utf-8")
        (self.esp / "EFI/DARWIN").mkdir(parents=True)
        (self.esp / "EFI/DARWIN/VERSION").write_text(
            json.dumps({"version": "0.15.0", "macos_build": "27.3"}) + "\n", encoding="utf-8"
        )

    def _args(self, **overrides):
        defaults = dict(
            check=False,
            tag=None,
            image=None,
            esp=self.esp,
            repo="shaklow/arch-erhai",
            proxy=None,
            force=False,
            yes=True,
            reboot=False,
        )
        defaults.update(overrides)
        return SimpleNamespace(**defaults)

    def test_tag_and_sha256sums_parsing(self):
        self.assertEqual(boot_tool.parse_installer_tag("tablet-v0.16.0-2"), (0, 16, 0, 2))
        self.assertIsNone(boot_tool.parse_installer_tag("erhai-unixnu-packages-kernel-123-1"))
        self.assertLess(
            boot_tool.parse_installer_tag("tablet-v0.16.0-2"),
            boot_tool.parse_installer_tag("tablet-v0.16.0-10"),
        )
        digest_a = "a" * 64
        digest_b = "b" * 64
        sums = boot_tool.parse_sha256sums(f"{digest_a}  installer.img\n{digest_b} *root.zst.00\n")
        self.assertEqual(sums, {"installer.img": digest_a, "root.zst.00": digest_b})

    def test_fetch_latest_paginates_and_filters_drafts_and_kernel_releases(self):
        page1 = [
            {"tag_name": f"erhai-unixnu-packages-kernel-{i}-1", "draft": False, "assets": []}
            for i in range(100)
        ]
        page2 = [
            {
                "tag_name": "tablet-v0.17.0-1",
                "draft": True,
                "assets": [
                    {"name": "installer.img", "browser_download_url": "https://example.invalid/draft.img"},
                    {"name": "SHA256SUMS", "browser_download_url": "https://example.invalid/draft.sums"},
                ],
            },
            {
                "tag_name": "tablet-v0.14.0-1",
                "draft": False,
                "assets": [
                    {"name": "installer.img", "browser_download_url": "https://example.invalid/14.img", "size": 100},
                    {"name": "SHA256SUMS", "browser_download_url": "https://example.invalid/14.sums", "size": 50},
                ],
            },
            {
                "tag_name": "tablet-v0.16.0-2",
                "draft": False,
                "assets": [
                    {"name": "installer.img", "browser_download_url": "https://example.invalid/16.img", "size": 200},
                    {"name": "SHA256SUMS", "browser_download_url": "https://example.invalid/16.sums", "size": 60},
                ],
            },
        ]
        opener = FakeOpener({
            "https://api.github.com/repos/shaklow/arch-erhai/releases?per_page=100&page=1": json.dumps(page1).encode(),
            "https://api.github.com/repos/shaklow/arch-erhai/releases?per_page=100&page=2": json.dumps(page2).encode(),
        })
        latest = boot_tool.fetch_latest_installer_release("shaklow/arch-erhai", opener)
        self.assertEqual(latest["tag"], "tablet-v0.16.0-2")
        self.assertEqual(latest["version"], "0.16.0")
        self.assertEqual(latest["image_url"], "https://example.invalid/16.img")

    def test_extract_installer_image_checks_integrity_and_arch_overlay(self):
        img_bytes, expected = build_android_v2_installer()
        img_path = self.tmp / "installer.img"
        img_path.write_bytes(img_bytes)
        files, meta, img_sha = boot_tool.extract_installer_image(img_path)
        self.assertEqual(files, expected)
        self.assertEqual(meta["version"], "0.16.0")
        self.assertEqual(img_sha, hashlib.sha256(img_bytes).hexdigest())

        legacy_bytes, _ = build_android_v2_installer(legacy_kernel_gz_key=True)
        (self.tmp / "legacy.img").write_bytes(legacy_bytes)
        boot_tool.extract_installer_image(self.tmp / "legacy.img")

        for flag, pattern in (
            ({"tamper_cmdline": True}, "cmdline does not match"),
            ({"tamper_dtb": True}, "DTB does not match"),
            ({"tamper_kernel": True}, "kernel Image does not match"),
            ({"include_arch": False}, "Arch Erhai overlay"),
        ):
            bad_path = self.tmp / f"bad-{next(iter(flag))}.img"
            bad_bytes, _ = build_android_v2_installer(**flag)
            bad_path.write_bytes(bad_bytes)
            with self.assertRaisesRegex(ValueError, pattern):
                boot_tool.extract_installer_image(bad_path)

        # --force / allow_non_arch allows a non-Arch image explicitly
        boot_tool.extract_installer_image(self.tmp / "bad-include_arch.img", allow_non_arch=True)

    def test_update_check_stage_idempotent_and_menu_entry(self):
        img_bytes, expected = build_android_v2_installer(version="0.16.0", tag="tablet-v0.16.0-2")
        img_sha = hashlib.sha256(img_bytes).hexdigest()
        sums_url = "https://github.com/shaklow/arch-erhai/releases/download/tablet-v0.16.0-2/SHA256SUMS"
        img_url = "https://github.com/shaklow/arch-erhai/releases/download/tablet-v0.16.0-2/installer.img"
        api_url = "https://api.github.com/repos/shaklow/arch-erhai/releases?per_page=100&page=1"
        release_json = [{
            "tag_name": "tablet-v0.16.0-2",
            "draft": False,
            "assets": [
                {"name": "SHA256SUMS", "browser_download_url": sums_url, "size": 100},
                {"name": "installer.img", "browser_download_url": img_url, "size": len(img_bytes)},
            ],
        }]
        opener = FakeOpener({
            api_url: json.dumps(release_json).encode(),
            sums_url: f"{img_sha}  installer.img\n".encode(),
            img_url: img_bytes,
        })

        expected_dir = boot_tool.installer_env_directory(
            "0.16.0", hashlib.sha256(expected["initramfs.img"]).hexdigest()
        )
        with patch.object(boot_tool, "http_opener", return_value=opener):
            # 1. --check does not write to ESP or download installer.img
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                boot_tool.update_installer(self._args(check=True))
            self.assertIn("Update available", out.getvalue())
            self.assertNotIn(img_url, opener.calls)
            self.assertFalse((self.esp / boot_tool.INSTALLER_DIR).exists())

            # 2. update downloads, stages all 4 files + metadata into versioned dir, and appends Install and update entry
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                boot_tool.update_installer(self._args())
            self.assertIn("Staged tablet-v0.16.0-2", out.getvalue())
            self.assertIn('Added "Install and update" entry', out.getvalue())
            self.assertEqual(opener.calls.count(img_url), 1)
            for name, content in expected.items():
                self.assertEqual((self.esp / expected_dir / name).read_bytes(), content)
            parsed = tomllib.loads(self.menu_path.read_text(encoding="utf-8"))
            installer_entries = [e for e in parsed["entry"] if e["id"] == "installer"]
            self.assertEqual(len(installer_entries), 1)
            self.assertEqual(installer_entries[0]["path"], f"/{expected_dir}/Image")
            self.assertEqual(installer_entries[0]["args_file"], f"/{expected_dir}/cmdline")

            # 3. second update skips re-downloading and does not duplicate unixnu.toml entry
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                boot_tool.update_installer(self._args())
            self.assertIn("already staged and verified", out.getvalue())
            self.assertEqual(opener.calls.count(img_url), 1)
            parsed = tomllib.loads(self.menu_path.read_text(encoding="utf-8"))
            self.assertEqual(len([e for e in parsed["entry"] if e["id"] == "installer"]), 1)

            # 4. removing erhai-boot.json (simulating upstream v0.17.0 tablet.py staging) still detects staged release
            (self.esp / expected_dir / boot_tool.INSTALLER_META).unlink()
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                boot_tool.update_installer(self._args())
            self.assertIn("already staged and verified", out.getvalue())
            self.assertEqual(opener.calls.count(img_url), 1)

            # 5. once EFI/DARWIN/VERSION is v0.16.0 and menu entry is in EFI/UniXNU/unixnu.toml, --check says up to date
            (self.esp / "EFI/DARWIN/VERSION").write_text(json.dumps({"version": "0.16.0"}) + "\n", encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                boot_tool.update_installer(self._args(check=True))
            self.assertIn("Already up to date.", out.getvalue())

            # 6. if menu entry is missing while staged matches, --check explicitly reports missing menu entry
            self.menu_path.write_text(SAMPLE_UNIXNU_TOML, encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                boot_tool.update_installer(self._args(check=True))
            self.assertIn('missing from EFI/UniXNU/unixnu.toml', out.getvalue())

    def test_update_replaces_legacy_and_old_versioned_env_and_updates_menu_in_place(self):
        # Seed legacy flat files + older versioned env + backup/work dirs that must never be deleted
        base = self.esp / boot_tool.INSTALLER_DIR
        old_ver = base / "0.16.0-deadbeef"
        old_ver.mkdir(parents=True)
        (old_ver / "Image").write_bytes(b"old-image")
        (base / "Image").write_bytes(b"legacy-flat-image")
        (base / "backup").mkdir()
        (base / "backup/backup.json").write_text("{}\n", encoding="utf-8")
        (base / "work").mkdir()
        (base / "work/state").write_text("keep\n", encoding="utf-8")
        self.menu_path.write_text(
            SAMPLE_UNIXNU_TOML
            + '\n[[entry]]\n'
            + 'id = "installer"\n'
            + 'title = "Install and update"\n'
            + 'type = "linux"\n'
            + 'path = "/EFI/erhai-installer/0.16.0-deadbeef/Image"\n'
            + 'initrd = "/EFI/erhai-installer/0.16.0-deadbeef/initramfs.img"\n'
            + 'dtb = "/EFI/erhai-installer/0.16.0-deadbeef/erhai.dtb"\n'
            + 'args_file = "/EFI/erhai-installer/0.16.0-deadbeef/cmdline"\n',
            encoding="utf-8",
        )

        img_bytes, expected = build_android_v2_installer(version="0.17.0", tag="tablet-v0.17.0-1")
        local_img = self.tmp / "v017-installer.img"
        local_img.write_bytes(img_bytes)
        expected_dir = boot_tool.installer_env_directory(
            "0.17.0", hashlib.sha256(expected["initramfs.img"]).hexdigest()
        )

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            boot_tool.update_installer(self._args(image=local_img))
        self.assertIn("Staged tablet-v0.17.0-1", out.getvalue())
        self.assertIn('Updated "Install and update" entry', out.getvalue())
        for name, content in expected.items():
            self.assertEqual((self.esp / expected_dir / name).read_bytes(), content)
        parsed = tomllib.loads(self.menu_path.read_text(encoding="utf-8"))
        installer_entries = [e for e in parsed["entry"] if e["id"] == "installer"]
        self.assertEqual(len(installer_entries), 1)
        self.assertEqual(installer_entries[0]["path"], f"/{expected_dir}/Image")
        self.assertEqual(installer_entries[0]["initrd"], f"/{expected_dir}/initramfs.img")
        self.assertEqual(installer_entries[0]["dtb"], f"/{expected_dir}/erhai.dtb")
        self.assertEqual(installer_entries[0]["args_file"], f"/{expected_dir}/cmdline")
        self.assertFalse(old_ver.exists())
        self.assertFalse((base / "Image").exists())
        self.assertTrue((base / "backup/backup.json").is_file())
        self.assertTrue((base / "work/state").is_file())

    def test_update_confirmation_prompt_abort_and_non_tty_guard(self):
        img_bytes, _ = build_android_v2_installer(version="0.16.0", tag="tablet-v0.16.0-2")
        img_sha = hashlib.sha256(img_bytes).hexdigest()
        sums_url = "https://github.com/shaklow/arch-erhai/releases/download/tablet-v0.16.0-2/SHA256SUMS"
        img_url = "https://github.com/shaklow/arch-erhai/releases/download/tablet-v0.16.0-2/installer.img"
        opener = FakeOpener({
            sums_url: f"{img_sha}  installer.img\n".encode(),
            img_url: img_bytes,
        })
        with patch.object(boot_tool, "http_opener", return_value=opener):
            # Non-interactive stdin without --yes refuses before downloading
            with patch.object(boot_tool.sys, "stdin", SimpleNamespace(isatty=lambda: False)):
                with self.assertRaisesRegex(ValueError, "pass --yes"):
                    boot_tool.update_installer(self._args(tag="tablet-v0.16.0-2", yes=False))
            self.assertNotIn(img_url, opener.calls)

            # Interactive 'n' aborts cleanly without downloading or touching ESP
            out = io.StringIO()
            with patch.object(boot_tool.sys, "stdin", SimpleNamespace(isatty=lambda: True)), \
                    patch("builtins.input", return_value="n"), \
                    contextlib.redirect_stdout(out):
                boot_tool.update_installer(self._args(tag="tablet-v0.16.0-2", yes=False))
            self.assertIn("Aborted.", out.getvalue())
            self.assertNotIn(img_url, opener.calls)
            self.assertFalse((self.esp / boot_tool.INSTALLER_DIR).exists())

            # Interactive 'y' proceeds and stages
            out = io.StringIO()
            with patch.object(boot_tool.sys, "stdin", SimpleNamespace(isatty=lambda: True)), \
                    patch("builtins.input", return_value="y"), \
                    contextlib.redirect_stdout(out):
                boot_tool.update_installer(self._args(tag="tablet-v0.16.0-2", yes=False))
            self.assertIn("Staged tablet-v0.16.0-2", out.getvalue())
            self.assertEqual(opener.calls.count(img_url), 1)

    def test_update_requires_root_without_esp_override(self):
        opener = FakeOpener({})
        with patch.object(boot_tool, "http_opener", return_value=opener), \
                patch.object(boot_tool.os, "geteuid", return_value=1000):
            with self.assertRaisesRegex(ValueError, "sudo erhai-boot update"):
                boot_tool.update_installer(self._args(esp=None))
        self.assertEqual(opener.calls, [])

    def test_update_rejects_download_checksum_mismatch(self):
        img_bytes, _ = build_android_v2_installer()
        sums_url = "https://github.com/shaklow/arch-erhai/releases/download/tablet-v0.16.0-2/SHA256SUMS"
        img_url = "https://github.com/shaklow/arch-erhai/releases/download/tablet-v0.16.0-2/installer.img"
        opener = FakeOpener({
            sums_url: f"{'f' * 64}  installer.img\n".encode(),
            img_url: img_bytes,
        })
        with patch.object(boot_tool, "http_opener", return_value=opener):
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                boot_tool.update_installer(self._args(tag="tablet-v0.16.0-2"))
        self.assertFalse((self.esp / boot_tool.INSTALLER_DIR).exists())

    def test_update_from_local_image_and_space_check(self):
        img_bytes, expected = build_android_v2_installer(version="0.16.0", tag="tablet-v0.16.0-2")
        local_img = self.tmp / "local-installer.img"
        local_img.write_bytes(img_bytes)
        expected_dir = boot_tool.installer_env_directory(
            "0.16.0", hashlib.sha256(expected["initramfs.img"]).hexdigest()
        )

        with patch.object(boot_tool.shutil, "disk_usage", return_value=SimpleNamespace(free=1024)):
            with self.assertRaisesRegex(ValueError, "insufficient free space"):
                boot_tool.update_installer(self._args(image=local_img))

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            boot_tool.update_installer(self._args(image=local_img))
        self.assertIn("Staged tablet-v0.16.0-2", out.getvalue())
        for name, content in expected.items():
            self.assertEqual((self.esp / expected_dir / name).read_bytes(), content)

    def test_rate_limit_fallback_discovers_published_release(self):
        import urllib.error

        class RateLimitedOpener(FakeOpener):
            def open(self, request, timeout=None):
                url = request.full_url if hasattr(request, "full_url") else request
                if url.startswith("https://api.github.com/"):
                    raise urllib.error.HTTPError(url, 403, "rate limit exceeded", {}, None)
                return super().open(request, timeout=timeout)

        opener = RateLimitedOpener({
            "https://github.com/shaklow/arch-erhai/releases.atom": (
                b'<link href="https://github.com/shaklow/arch-erhai/releases/tag/tablet-v0.16.0-2"/>'
            ),
            "https://raw.githubusercontent.com/shaklow/arch-erhai/arch-erhai-unixnu/tablet/revision": (
                b"tablet-v0.16.0-2 51873048244 51801302334\n"
            ),
            "https://github.com/shaklow/arch-erhai/releases/download/tablet-v0.16.0-2/SHA256SUMS": (
                f"{'a' * 64}  installer.img\n".encode()
            ),
        })
        latest = boot_tool.fetch_latest_installer_release("shaklow/arch-erhai", opener)
        self.assertEqual(latest["tag"], "tablet-v0.16.0-2")
        self.assertEqual(latest["version"], "0.16.0")


def build_arm64_pe(payload=b"menu-v1"):
    header = bytearray(0x80)
    header[0:2] = b"MZ"
    struct.pack_into("<I", header, 0x3C, 0x40)
    header[0x40:0x46] = b"PE\0\0\x64\xaa"
    return bytes(header) + payload


def build_boot_tar_zst(efi_bytes, *, member_name="UniXNU.efi"):
    import subprocess

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        stage = root / "stage"
        stage.mkdir()
        (stage / member_name).write_bytes(efi_bytes)
        (stage / "Ext4Dxe.efi").write_bytes(build_arm64_pe(b"ext4"))
        archive = root / "erhai-prebuilt-boot.tar.zst"
        subprocess.run(
            ["tar", "--sort=name", "--owner=0", "--group=0", "--mtime=@0", "--zstd", "-cf", str(archive), "-C", str(stage), member_name, "Ext4Dxe.efi"],
            check=True,
        )
        return archive.read_bytes()


class BootUpdateMenuTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.esp = self.tmp / "esp"
        (self.esp / "EFI/UniXNU").mkdir(parents=True)
        (self.esp / "EFI/DARWIN").mkdir(parents=True)
        (self.esp / "EFI/DARWIN/VERSION").write_text(
            json.dumps({"version": "0.17.0", "macos_build": "25D2128"})
        )
        self.old_efi = build_arm64_pe(b"old-menu-binary")
        (self.esp / boot_tool.UNIXNU_EFI).write_bytes(self.old_efi)

    def tearDown(self):
        self._tmp.cleanup()

    def _args(self, **overrides):
        defaults = dict(
            check=False,
            tag=None,
            efi=None,
            rollback=False,
            esp=self.esp,
            repo="shaklow/arch-erhai",
            proxy=None,
            force=False,
            yes=True,
            reboot=False,
        )
        defaults.update(overrides)
        return SimpleNamespace(**defaults)

    def _release_fixture(self, *, tag="tablet-v0.17.0-3", efi_bytes=None):
        efi_bytes = efi_bytes or build_arm64_pe(b"new-async-touch-menu")
        archive_bytes = build_boot_tar_zst(efi_bytes)
        archive_sha = hashlib.sha256(archive_bytes).hexdigest()
        api_url = "https://api.github.com/repos/shaklow/arch-erhai/releases?per_page=100&page=1"
        base = f"https://github.com/shaklow/arch-erhai/releases/download/{tag}"
        sums_url = f"{base}/SHA256SUMS"
        boot_url = f"{base}/{boot_tool.BOOT_ARCHIVE_NAME}"
        img_url = f"{base}/installer.img"
        api_payload = json.dumps([
            {
                "tag_name": tag,
                "draft": False,
                "prerelease": True,
                "assets": [
                    {"name": "installer.img", "browser_download_url": img_url, "size": 100},
                    {"name": boot_tool.BOOT_ARCHIVE_NAME, "browser_download_url": boot_url, "size": len(archive_bytes)},
                    {"name": "SHA256SUMS", "browser_download_url": sums_url, "size": 200},
                ],
            }
        ]).encode("utf-8")
        sums_bytes = (
            f"{'a' * 64}  installer.img\n"
            f"{archive_sha}  {boot_tool.BOOT_ARCHIVE_NAME}\n"
        ).encode("utf-8")
        opener = FakeOpener({
            api_url: api_payload,
            sums_url: sums_bytes,
            boot_url: archive_bytes,
        })
        return opener, efi_bytes, archive_sha, boot_url

    def test_check_update_idempotent_and_rollback(self):
        opener, new_efi, archive_sha, boot_url = self._release_fixture()

        # 1. --check detects update without modifying ESP
        out = io.StringIO()
        with patch.object(boot_tool, "http_opener", return_value=opener), contextlib.redirect_stdout(out):
            boot_tool.update_menu(self._args(check=True))
        self.assertIn("Menu update available", out.getvalue())
        self.assertEqual((self.esp / boot_tool.UNIXNU_EFI).read_bytes(), self.old_efi)
        self.assertFalse((self.esp / boot_tool.UNIXNU_EFI_BAK).exists())

        # 2. Interactive confirmation "n" aborts cleanly
        out = io.StringIO()
        with patch.object(boot_tool, "http_opener", return_value=opener), \
             patch.object(boot_tool.sys.stdin, "isatty", return_value=True), \
             patch("builtins.input", return_value="n"), \
             contextlib.redirect_stdout(out):
            boot_tool.update_menu(self._args(yes=False))
        self.assertIn("Aborted.", out.getvalue())
        self.assertEqual((self.esp / boot_tool.UNIXNU_EFI).read_bytes(), self.old_efi)

        # 3. Apply update: backs up old UniXNU.efi, writes new one and metadata
        out = io.StringIO()
        with patch.object(boot_tool, "http_opener", return_value=opener), contextlib.redirect_stdout(out):
            boot_tool.update_menu(self._args())
        self.assertIn("Updated EFI/UniXNU/UniXNU.efi to tablet-v0.17.0-3", out.getvalue())
        self.assertEqual((self.esp / boot_tool.UNIXNU_EFI).read_bytes(), new_efi)
        self.assertEqual((self.esp / boot_tool.UNIXNU_EFI_BAK).read_bytes(), self.old_efi)
        meta = json.loads((self.esp / boot_tool.UNIXNU_MENU_META).read_text())
        self.assertEqual(meta["tag"], "tablet-v0.17.0-3")
        self.assertEqual(meta["boot_archive_sha256"], archive_sha)
        self.assertEqual(meta["efi_sha256"], hashlib.sha256(new_efi).hexdigest())

        # 4. Re-running hits metadata fast-path without re-downloading boot tarball
        opener.calls.clear()
        out = io.StringIO()
        with patch.object(boot_tool, "http_opener", return_value=opener), contextlib.redirect_stdout(out):
            boot_tool.update_menu(self._args())
        self.assertIn("already up to date", out.getvalue())
        self.assertNotIn(boot_url, opener.calls)

        # 5. Rollback restores old binary and clears metadata
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            boot_tool.update_menu(self._args(rollback=True))
        self.assertIn("Restored EFI/UniXNU/UniXNU.efi", out.getvalue())
        self.assertEqual((self.esp / boot_tool.UNIXNU_EFI).read_bytes(), self.old_efi)
        self.assertFalse((self.esp / boot_tool.UNIXNU_MENU_META).exists())

    def test_version_mismatch_blocks_unless_forced(self):
        opener, new_efi, _, _ = self._release_fixture(tag="tablet-v0.18.0-1")

        # --check reports base firmware upgrade required without downloading boot archive
        out = io.StringIO()
        with patch.object(boot_tool, "http_opener", return_value=opener), contextlib.redirect_stdout(out):
            boot_tool.update_menu(self._args(check=True))
        self.assertIn("Base firmware upgrade required", out.getvalue())

        # Normal update raises ValueError
        with patch.object(boot_tool, "http_opener", return_value=opener):
            with self.assertRaisesRegex(ValueError, "installed base UEFI is v0.17.0 while tablet-v0.18.0-1 targets v0.18.0"):
                boot_tool.update_menu(self._args())
        self.assertEqual((self.esp / boot_tool.UNIXNU_EFI).read_bytes(), self.old_efi)

        # --force overrides
        out = io.StringIO()
        with patch.object(boot_tool, "http_opener", return_value=opener), contextlib.redirect_stdout(out):
            boot_tool.update_menu(self._args(force=True))
        self.assertEqual((self.esp / boot_tool.UNIXNU_EFI).read_bytes(), new_efi)

    def test_local_efi_and_validation_and_root_guard(self):
        # Non-root without --esp fails before any network call
        opener = FakeOpener({})
        with patch.object(boot_tool.os, "geteuid", return_value=1000), \
             patch.object(boot_tool, "http_opener", return_value=opener):
            with self.assertRaisesRegex(ValueError, "requires root privileges.*sudo erhai-boot update-menu"):
                boot_tool.update_menu(self._args(esp=None))
        self.assertEqual(opener.calls, [])

        # Reject invalid non-ARM64 PE file
        bad_efi = self.tmp / "bad.efi"
        bad_efi.write_bytes(b"not an efi binary" * 8)
        with self.assertRaisesRegex(ValueError, "missing PE executable header"):
            boot_tool.update_menu(self._args(efi=bad_efi))

        # Accept valid local ARM64 UniXNU.efi
        local_efi = self.tmp / "UniXNU.efi"
        local_bytes = build_arm64_pe(b"local-custom-menu")
        local_efi.write_bytes(local_bytes)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            boot_tool.update_menu(self._args(efi=local_efi))
        self.assertIn("Updated EFI/UniXNU/UniXNU.efi from", out.getvalue())
        self.assertEqual((self.esp / boot_tool.UNIXNU_EFI).read_bytes(), local_bytes)
        self.assertEqual((self.esp / boot_tool.UNIXNU_EFI_BAK).read_bytes(), self.old_efi)

    def test_rejects_boot_archive_sha_mismatch(self):
        efi_bytes = build_arm64_pe(b"tampered")
        archive_bytes = build_boot_tar_zst(efi_bytes)
        base = "https://github.com/shaklow/arch-erhai/releases/download/tablet-v0.17.0-3"
        opener = FakeOpener({
            f"{base}/SHA256SUMS": f"{'0' * 64}  {boot_tool.BOOT_ARCHIVE_NAME}\n".encode(),
            f"{base}/{boot_tool.BOOT_ARCHIVE_NAME}": archive_bytes,
        })
        with patch.object(boot_tool, "http_opener", return_value=opener):
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                boot_tool.update_menu(self._args(tag="tablet-v0.17.0-3"))
        self.assertEqual((self.esp / boot_tool.UNIXNU_EFI).read_bytes(), self.old_efi)


if __name__ == "__main__":
    unittest.main()
