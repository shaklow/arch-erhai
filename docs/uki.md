# UKI and rootfs provisioning

This is a historical reference for the archived UKI/rEFInd setup. [Current UniXNU installation](unixnu.md) · [Archived release guide](https://github.com/shaklow/arch-erhai/blob/archive-uki-refind/docs/uki.md)

The build uses the locked Ubuntu source and its OPD2413 configuration fragments, then checks the generated ARM64 configuration for EFI stub, initrd and UFS. Omarchy's tagged Arch package uses `systemd-ukify` with its own DTB and a direct Btrfs/PARTLABEL boot. The Arch Erhai candidate uses an initramfs and an explicit root PARTUUID to compare both kernels against the same filesystem.

Generate artifacts in an empty build directory on an aarch64 Arch Linux ARM host with mkinitcpio, the systemd AA64 stub, ukify and the candidate's modules. The example assumes the reference root filesystem is ext4. Set the root identifier and chosen file system explicitly.

```sh
mkdir -p build/uki/ubuntu
tar --zstd -xf build/kernel/ubuntu-kernel-arm64.tar.zst -C build/uki/ubuntu
candidate=$(realpath build/uki/ubuntu)
boot/uki/build-initramfs.sh "$candidate" build/uki/initramfs-erhai.img
printf 'root=PARTUUID=%s rootwait rw rootfstype=ext4 mem_sleep_default=s2idle\n' \
  "$ERHAI_ROOT_PARTUUID" > build/uki/cmdline
boot/uki/build-uki.sh /usr/lib/systemd/boot/efi/linuxaa64.efi.stub \
  "$candidate/Image" "$candidate/sm8750-erhai.dtb" build/uki/initramfs-erhai.img \
  build/uki/cmdline build/uki/arch-erhai-ubuntu.efi
ukify inspect build/uki/arch-erhai-ubuntu.efi
```

Confirm the kernel, DTB, initrd and command-line sections in the AA64 PE. Use a small separate test ESP directory for packaging and inspect the files before any device work. The standalone UKI builder creates a new file only and leaves firmware and ESP writes to a separate device workflow. Keep the Omarchy baseline’s direct-boot behavior. Its package notes report slower boot and panel trouble in an earlier initrd trial. If both candidates need an initrd or an ext4 root filesystem differs from the upstream Btrfs setup, record that variation in the A/B results. The Omarchy 4.5.0 ESP contains rEFInd 0.14.2, AndroidBootPkg and the filesystem drivers. Its configuration scans root volumes for UKIs in `/boot`. Keep that layout for the initial comparison and verify that the Chinese firmware exposes both volumes to rEFInd. The 300 MiB ESP in the reference image uses 4 KiB sectors. Its size was chosen to satisfy FAT32 cluster-count requirements. Plan ESP capacity separately if UKIs are ever moved there.

Build and install the local `erhai-firmware-local` package in the test root, then pass `--with-firmware` to `build-initramfs.sh`. The hook checks the pinned SHA-256 for each file and the build rejects incomplete firmware archives. The pinned Ubuntu build explicitly includes the Novatek touch firmware, Adreno firmware, WCN7860 files, ADSP PIL segments and SoCCP firmware. The generic initramfs build can be inspected without those vendor binaries.

Compare each DTS's reserved-memory regions and chosen node, and check whether UEFI publishes a device tree. systemd-stub can install the embedded DTB in the UEFI configuration table. On target, check which DTB Linux actually uses, how reserved memory is reported, and whether its firmware files match. The two upstream DTBs must remain paired with their own kernels.

## Offline verification

The [Ubuntu kernel CI build](https://github.com/shaklow/arch-erhai/actions/runs/46357411604) produced an ARM64 Image, OPD2413 DTB and 1,256 modules for `7.2.15-erhai-dev-arch-erhai`. Local testing used native ARM64 mkinitcpio under QEMU user emulation and an AA64 systemd stub extracted from the verified Arch rootfs. The resulting UKI was checked as PE32+ AA64, and its kernel, DTB and initramfs sections matched the original files byte for byte. The Omarchy 7.3.4 reference was also assembled and checked offline.

The local UKIs use a fixture PARTUUID. A separate Ubuntu candidate initramfs was built with the firmware hook and checked for all 78 verified files. The actual root PARTUUID and the firmware and DTB handoff still need device acceptance.

## Kernel packages and rollback

The [native kernel workflow](https://github.com/shaklow/arch-erhai/actions/runs/46362179845) emitted the Image, DTB and modules archive and the external-module headers archive with a shared checksum file. It compiled an external module from the exported header tree and checked its vermagic. Extract the workflow ZIP and give its directory to the Arch build host.

```sh
ERHAI_KERNEL_DIST=/absolute/path/to/kernel-artifact \
  scripts/build-packages.sh dist/kernel-packages linux-erhai
```

On the main integration branch, the two meta packages select the current release. Follow the [7.4 candidate guide](kernel-7.4-rc2.md) to install its release-specific packages alongside the baseline. Each release has its own package names and module directory. The boot package guards upgrades and removals of releases that have a visible managed UKI or are running. The [baseline ARM64 package workflow](https://github.com/shaklow/arch-erhai/actions/runs/46395287504) verified that the pre-transaction hook preserves a kernel with a visible UKI.

On the provisioned test root, set its actual PARTUUID and filesystem in `/etc/erhai/kernel.cmdline`. The post-transaction hook uses the local firmware package and checks that `/boot` is on that root filesystem. If the command line is configured after the initial package install, or a hook fails, `erhai-boot install RELEASE` retries the versioned UKI. A failed publication leaves the previous entry in place. The updater uses the Linux root's `/boot` directory and lets rEFInd discover the entries.

```sh
erhai-boot status
erhai-boot rollback FAILED_RELEASE FALLBACK_RELEASE
erhai-boot restore RELEASE
```

Rollback verifies the selected fallback UKI, DTB and modules before hiding the failed entry. Select the fallback in rEFInd. Restore rechecks the disabled UKI before making it visible again. The transaction tests cover missing or corrupt modules, invalid PE input, an incorrectly mounted boot path and failed writes. Actual Omarchy and Ubuntu UKIs were also checked through publish and rollback on a staged filesystem.

## Provision test login

After creating the target filesystem in an authorized test environment, extract the minimal rootfs with numeric owners, xattrs and ACLs. With its aarch64 userspace accessible through `arch-chroot`, run `pacman-key --init` and `pacman-key --populate archlinuxarm`. Create a named non-root test user and set a local password or add an SSH public key. Set a password before testing TTY login. NetworkManager is enabled and SSH is enabled only during test provisioning. Keep the provisioned rootfs constant for both kernel boots.
