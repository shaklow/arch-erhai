# Linux 7.4.0-rc2 for OPD2413

The test branch pins the Erhai kernel at `658c139dd9f3f51acd019545febb65f7a7956be2`. It applies the SM8750 peripheral and desktop configuration fragments and the Erhai boot fragment, then enables the EFI stub and initrd support. The workflow builds the kernel, its OPD2413 DTB and matching modules and headers together. [Upstream source](https://github.com/yzddmr6/linux-sm8750-erhai/tree/658c139dd9f3f51acd019545febb65f7a7956be2)

The ARM64 build compiled an external module against the exported headers and checked its kernel release. The package job assembled an ARM64 UKI from the installed Image, DTB and initramfs with a fixture PARTUUID. The managed UKI passed inspection, and the pacman hook kept its kernel installed after a removal attempt. Both packages match the verified build archives. [Kernel build](https://github.com/shaklow/arch-erhai/actions/runs/47044385772) · [Package and UKI verification](https://github.com/shaklow/arch-erhai/actions/runs/47045237433)

## Test alongside Linux 7.2.15

Use the same Arch rootfs, [official Mesa packages](desktop.md), and root PARTUUID as the baseline. Keep the working `7.2.15-erhai-dev-arch-erhai` packages and UKI installed. Boot the fallback successfully on the tablet before testing the candidate. Make sure `erhai-boot` and the existing `/etc/erhai/kernel.cmdline` are in place.

Build and install the [local firmware package](package-migration.md) from the Ubuntu Erhai `v0.12.2` packaging tree before installing the 7.4 kernel. It retains the 78 baseline files byte for byte and adds the CDSP and pen firmware. The UKI hook embeds the verified local firmware.

Download and extract the [verified package artifact](https://github.com/shaklow/arch-erhai/actions/runs/47045237433/artifacts/15691620105). Its ZIP SHA-256 is `d42410efa8e77d068774899f789d9eb2bb4b9c247f7f5482f0289607f13aafde`. Both packages have version-specific names. The existing `linux-erhai` and `linux-erhai-headers` meta packages continue to select the baseline from `myarchrepo`.

From the directory containing the two package archives, run these commands on the prepared Arch test system.

```sh
release=7.4.0-rc2-erhai-dev-arch-erhai
sudo pacman -U "linux-erhai-${release}"-*.pkg.tar.* "linux-erhai-headers-${release}"-*.pkg.tar.*
sudo erhai-boot status
```

The package hook creates `/boot/arch-erhai-7.4.0-rc2-erhai-dev-arch-erhai.efi` with the matching DTB and initramfs. Verify both entries in rEFInd before choosing the new entry. Select the `7.2.15` entry if the candidate fails. After starting the fallback, disable the failed UKI with:

```sh
sudo erhai-boot rollback 7.4.0-rc2-erhai-dev-arch-erhai 7.2.15-erhai-dev-arch-erhai
```

Record UFS root, 120 Hz display and touch, Wi-Fi, Adreno rendering, charging, suspend and wake. Check firmware load errors against the pinned local firmware manifest if behavior differs. Promotion to rolling updates requires results from a physical OPD2413. [Acceptance matrix](hardware-matrix.md) · [UKI and rollback](uki.md#kernel-packages-and-rollback)
