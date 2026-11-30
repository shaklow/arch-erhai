# UKI and rootfs provisioning

The build uses the locked Ubuntu source and its OPD2413 configuration fragments, then checks the generated ARM64 configuration for EFI stub, initrd and UFS. Omarchy's tagged Arch package uses `systemd-ukify` with its own DTB and a direct Btrfs/PARTLABEL boot. The Arch Erhai candidate uses an initramfs and an explicit root PARTUUID to compare both kernels against the same filesystem.

Generate artifacts in an empty build directory on an aarch64 Arch Linux ARM host with mkinitcpio, the systemd AA64 stub, ukify and the candidate's modules. The example assumes the reference root filesystem is ext4. Set the root identifier and chosen file system explicitly.

```sh
mkdir -p build/uki/ubuntu
tar --zstd -xf build/kernel/ubuntu-kernel-arm64.tar.zst -C build/uki/ubuntu
candidate=$(realpath build/uki/ubuntu)
mkinitcpio -c boot/uki/mkinitcpio.conf -r "$candidate" \
  -k "$(cat "$candidate/kernelrelease")" -g build/uki/initramfs-erhai.img
printf 'root=PARTUUID=%s rootwait rw rootfstype=ext4 mem_sleep_default=s2idle\n' \
  "$ERHAI_ROOT_PARTUUID" > build/uki/cmdline
boot/uki/build-uki.sh /usr/lib/systemd/boot/efi/linuxaa64.efi.stub \
  "$candidate/Image" "$candidate/sm8750-erhai.dtb" build/uki/initramfs-erhai.img \
  build/uki/cmdline build/uki/arch-erhai-ubuntu.efi
ukify inspect build/uki/arch-erhai-ubuntu.efi
```

Confirm the kernel, DTB, initrd and command-line sections in the AA64 PE. Use a small separate test ESP directory for packaging and inspect the files before any device work. The standalone UKI builder creates a new file only and leaves firmware and ESP writes to a separate device workflow. Keep the Omarchy baseline’s direct-boot behavior. Its package notes report slower boot and panel trouble in an earlier initrd trial. If both candidates need an initrd or an ext4 root filesystem differs from the upstream Btrfs setup, record that variation in the A/B results. The rEFInd entry depends on the on-device ESP layout and version.

Compare each DTS's reserved-memory regions and chosen node, and check whether UEFI publishes a device tree. systemd-stub can install the embedded DTB in the UEFI configuration table. On target, check which DTB Linux actually uses, how reserved memory is reported, and whether its firmware files match. The two upstream DTBs must remain paired with their own kernels.

## Provision test login

After creating the target filesystem in an authorized test environment, extract the minimal rootfs with numeric owners, xattrs and ACLs. With its aarch64 userspace accessible through `arch-chroot`, run `pacman-key --init` and `pacman-key --populate archlinuxarm`. Create a named non-root test user and set a local password or add an SSH public key. Set a password before testing TTY login. NetworkManager is enabled and SSH is enabled only during test provisioning. Keep the provisioned rootfs constant for both kernel boots.
