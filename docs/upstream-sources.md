# Upstream sources

[sources.lock](../sources.lock) pins the selected source commits, stable kernel bases and checked binary inputs. The candidate for the Chinese OPD2413 follows Ubuntu `v0.7.0` and its independently tagged `erhai-v0.7.0` kernel. Subsequent upstream releases exist and need their own audit before adoption.

| Input | Role and evidence |
| --- | --- |
| [yzddmr6/onepluspad-2pro-mainline v0.7.0](https://github.com/yzddmr6/onepluspad-2pro-mainline/tree/v0.7.0) | OPD2413 hardware integration. `kernel/source.json` links the kernel revision and `packaging/` contains user-space sources, build metadata and provenance. |
| [yzddmr6/linux-sm8750-erhai erhai-v0.7.0](https://github.com/yzddmr6/linux-sm8750-erhai/tree/erhai-v0.7.0) | First Ubuntu candidate. The tag resolves to `e69430234491e2a02e6898cedbf02c57f296fbd1` and is based on stable Linux 7.2.15. |
| [TheMojoMan/oneplus-erhai-omarchy 4.5.0](https://github.com/TheMojoMan/oneplus-erhai-omarchy/releases/tag/4.5.0) | Omarchy boot reference. The release ships the boot patch ZIP and installer, while the tagged tree contains Arch packages including kernel `7.3.4-5`. |
| [TheMojoMan/oneplus-erhai-linux](https://github.com/TheMojoMan/oneplus-erhai-linux/tree/2ed689f10eecdd5f6c8b4247e113213e75f80053) | Source comparison tree on the 7.3.4 line. This branch snapshot was committed after the Omarchy 4.5.0 package build. The package's exact source SHA has yet to be established. |
| [Murkiness4095/arch-sheng](https://github.com/Murkiness4095/arch-sheng/tree/ef04aa7f809a0716d28b2d9a819dba40cd61fb29) | Reference for native aarch64 pacstrap, package layout and release signing. Its U-Boot configuration, boot hooks and greetd profile are Sheng-specific. |
| [Denial v0.6.12](https://github.com/denialwm/denial/tree/v0.6.12) | ARM64 profile reference. The upstream package includes the Wayland session. The paired Flutter engine ABI is `3.47.5.denial3`. |
| [SDDM v0.21.0](https://github.com/sddm/sddm/tree/v0.21.0) | SDDM session and greeter reference. Confirm the actual package in the Arch Linux ARM transaction before testing login. |
| [Arch Linux ARM keyring](https://github.com/archlinuxarm/archlinuxarm-keyring/tree/91e6b11698f8df66042d56aaa56fbe9c9263847d) | The signed bootstrap was verified against the recorded build-system key fingerprint. |

The Omarchy release ZIP, embedded `ERHAI_UEFI.fd` and `Mu-erhai.img` were hashed locally. The firmware contains the `Project Silicium` build string. The standard Project Silicium image archives from `v3.9`, `v4.0` and `v4.1` were checked against their GitHub digests. None of their entries has the hash of either Erhai payload. The source commit remains unknown. Use the Omarchy ZIP digest as the reference binary identity. [Project Silicium releases](https://github.com/Project-Silicium/Mu-Silicium/releases) · [Omarchy 4.5.0 release](https://github.com/TheMojoMan/oneplus-erhai-omarchy/releases/tag/4.5.0)

The official installer advertises its full ZIP digest. The selected ESP entry was retrieved separately using its ZIP offset and checked against its CRC before hashing. Its `EFI/BOOT/bootaa64.efi` embeds rEFInd 0.14.2, corroborated by the packaged configuration. The ESP includes ext4 and Btrfs drivers and an AndroidBootPkg entry. The binary, config and ext4 driver hashes are in the lock.

The Ubuntu package pins Mesa 26.2.3 and six patches in [its source manifest](https://github.com/yzddmr6/onepluspad-2pro-mainline/blob/v0.7.0/packaging/mesa/source.json). That manifest has individual patch hashes and identified upstream commits for the A830v1 device entry and Gen8 texture-line offset. Check the Arch Mesa source for each fix before carrying a patch.

The official Denial ARM64 repository database and both locked packages were verified using the signing key fingerprint published in the tagged installer. The package metadata requires the same Flutter engine ABI provided by the accompanying package. The compositor package supplies `usr/share/wayland-sessions/denial.desktop` for SDDM. Fetch the verified pair with `scripts/fetch-denial-packages.sh dist/denial`.
