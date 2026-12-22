#!/usr/bin/env python3
"""Check a packaged Mesa stack on an ARM64 build machine without an Adreno GPU."""

import ctypes as c
import json
import os
import subprocess
from pathlib import Path


def check_egl():
    os.environ["EGL_PLATFORM"] = "surfaceless"
    os.environ["LIBGL_ALWAYS_SOFTWARE"] = "1"
    egl = c.CDLL("libEGL.so.1", mode=os.RTLD_NOW)
    egl.eglGetPlatformDisplay.argtypes = [c.c_uint, c.c_void_p, c.c_void_p]
    egl.eglGetPlatformDisplay.restype = c.c_void_p
    egl.eglInitialize.argtypes = [c.c_void_p, c.POINTER(c.c_int), c.POINTER(c.c_int)]
    egl.eglQueryString.argtypes = [c.c_void_p, c.c_int]
    egl.eglQueryString.restype = c.c_char_p
    egl.eglTerminate.argtypes = [c.c_void_p]

    EGL_PLATFORM_SURFACELESS_MESA = 0x31DD
    EGL_VENDOR = 0x3053
    display = egl.eglGetPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA, None, None)
    major, minor = c.c_int(), c.c_int()
    if not display or not egl.eglInitialize(display, c.byref(major), c.byref(minor)):
        raise SystemExit("Mesa software EGL did not initialize")
    try:
        vendor = egl.eglQueryString(display, EGL_VENDOR)
        if vendor != b"Mesa Project":
            raise SystemExit(f"Unexpected EGL vendor: {vendor!r}")
        print(f"EGL {major.value}.{minor.value} initialized with Mesa on a surfaceless display")
    finally:
        egl.eglTerminate(display)


def check_icd(driver, abi):
    manifest = Path(f"/usr/share/vulkan/icd.d/{driver}_icd.json")
    library = Path(json.loads(manifest.read_text())["ICD"]["library_path"])
    if library.name != f"libvulkan_{driver}.so":
        raise SystemExit(f"Unexpected Vulkan ICD library: {library}")
    if library.parent != Path(".") and not library.is_absolute():
        library = manifest.parent / library
    elf = library if library.is_absolute() else Path("/usr/lib") / library
    dynamic = subprocess.check_output(["readelf", "-d", elf], text=True)
    needed = [line for line in dynamic.splitlines() if "NEEDED" in line and "libdisplay-info.so" in line]
    if len(needed) != 1 or f"[libdisplay-info.so.{abi}]" not in needed[0]:
        raise SystemExit(f"Unexpected display ABI for {elf}: {needed}")
    print(driver, needed[0].strip())
    icd = c.CDLL(str(library), mode=os.RTLD_NOW)
    negotiate = icd.vk_icdNegotiateLoaderICDInterfaceVersion
    negotiate.argtypes = [c.POINTER(c.c_uint32)]
    get_proc_addr = icd.vk_icdGetInstanceProcAddr
    get_proc_addr.argtypes = [c.c_void_p, c.c_char_p]
    get_proc_addr.restype = c.c_void_p
    version = c.c_uint32(7)
    if negotiate(c.byref(version)) != 0 or version.value < 3:
        raise SystemExit(f"{driver} ICD failed loader interface negotiation")
    if not get_proc_addr(None, b"vkCreateInstance"):
        raise SystemExit(f"{driver} ICD did not expose vkCreateInstance")
    print(f"{driver} ICD loaded with Vulkan loader interface {version.value}")


if __name__ == "__main__":
    check_egl()
    pin = json.loads((Path(__file__).resolve().parents[1] / "sources.lock").read_text())
    for driver in ("freedreno", "lvp"):
        check_icd(driver, pin["arch_mesa"]["display_info_abi"])
