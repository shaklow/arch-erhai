# Denial desktop image

The `denial` profile adds Denial `0.6.12`, its matching Flutter engine, SDDM and its Qt virtual keyboard to the minimal ARM64 userspace. SDDM uses its Xorg greeter and lists Denial as a Wayland session. The profile also includes PipeWire, WirePlumber, the desktop portals, and Fcitx5 with the Chinese input add-ons. It uses Arch Linux ARM's Mesa, Freedreno and software Vulkan packages. Use this profile for desktop login checks before comparing the experimental Mesa builds. [Mesa candidates](mesa-audit.md)

## Build and replay

Use a native aarch64 Arch Linux ARM build host with `arch-install-scripts`, `base-devel`, Python, `jq`, `curl`, `zstd` and `e2fsprogs`. Build the greeter configuration as an unprivileged user, then run the rootfs and image builders as root.

```sh
scripts/build-packages.sh dist/local-packages erhai-sddm
sddm_package=$(realpath dist/local-packages/erhai-sddm-0.1.0-1-any.pkg.tar.xz)
sudo scripts/build-rootfs.sh dist/desktop --profile denial --sddm-package "$sddm_package" --export-packages
scripts/verify-rootfs.py dist/desktop/arch-erhai-denial-aarch64.tar.zst --profile denial
sudo scripts/build-image.sh dist/desktop/arch-erhai-denial-aarch64.tar.zst \
  dist/desktop/arch-erhai-denial-aarch64.ext4 5G --profile denial
```

Use the actual filename printed by `makepkg` if the host uses a different package compression. The build verifies the two locked Denial hashes and signatures and trusts the Denial key only in a temporary build keyring. Pacman requires signatures for the distribution and Denial packages. The separately supplied `erhai-sddm` archive comes from the project recipe.

Keep `package-bundle` and the `erhai-sddm` package to replay the same package transaction. Replay verifies the signed archive set and checks the locked Denial pair again. Compare the package manifests to confirm the same versions.

```sh
sudo scripts/build-rootfs.sh dist/desktop-rebuild --profile denial --sddm-package "$sddm_package" \
  --package-dir dist/desktop/package-bundle
cmp dist/desktop/arch-erhai-denial-aarch64.packages.txt \
  dist/desktop-rebuild/arch-erhai-denial-aarch64.packages.txt
```

The desktop output is a userspace rootfs tarball and a file-backed ext4 filesystem. Supply the matching kernel, DTB and locally sourced firmware through the existing UKI workflow. The root account is locked and the image has no preconfigured test user. Provision a named user with a local password before testing SDDM. Denial copies its display defaults into per-user state on first launch, so display changes can be tested without modifying the image defaults. For recovery, use a TTY or boot `systemd.unit=multi-user.target` to reach the provisioned login. [UKI and account provisioning](uki.md) · [Hardware acceptance](hardware-matrix.md)
