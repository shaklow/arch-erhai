# Denial desktop image

The `denial` profile adds Denial `0.7.0`, its matching Flutter engine, SDDM and its Qt virtual keyboard to the minimal ARM64 userspace. SDDM uses its Xorg greeter and lists Denial as a Wayland session. Denial uses the mobile shell after login. The profile also includes PipeWire, WirePlumber, the desktop portals, and Fcitx5 with the Chinese input add-ons. It uses Arch Linux ARM's Mesa, Freedreno and software Vulkan packages. Use this profile for desktop login checks before comparing the experimental Mesa builds. [Mesa candidates](mesa-audit.md)

## Previous ARM64 desktop artifacts

The original desktop-profile run installed Denial `0.6.12-1`, its engine `1:0.6.12-1`, SDDM `0.21.0-7`, `erhai-sddm 0.1.0-2` and Mesa/Freedreno `1:26.3.1-3`. It exported 454 signed archives and replayed them with the same Erhai SDDM package. The two package manifests matched. Both builds verified ARM64 library linkage, Denial session discovery and per-user output state. In offscreen test mode SDDM created its login view and loaded the Qt6 virtual keyboard plugin. The SDDM package installs its vendor override after the distribution's `default.conf`. The 5 GiB ext4 image passed a read-only filesystem check. [ARM64 CI](https://github.com/shaklow/arch-erhai/actions/runs/46530016174)

Unzip each artifact and run `sha256sum --check *.sha256` in the extracted directory. The rootfs artifact also includes the installed package manifest. The build inputs include the signed `package-bundle` and the project-built SDDM package in `local-packages`. [Rootfs](https://github.com/shaklow/arch-erhai/actions/runs/46530016174/artifacts/15431542461) · [Ext4 image](https://github.com/shaklow/arch-erhai/actions/runs/46530016174/artifacts/15431801864) · [Build inputs](https://github.com/shaklow/arch-erhai/actions/runs/46530016174/artifacts/15431951503)

## OPD2413 rotation

The full desktop build includes `erhai-sensors` and `erhai-steinerd`. It selects the native Denial sensor service, which pauses claimed streams through logind before sleep. The service waits for the device owner's ROM configuration, per-unit registry and explicit sensor opt-in. Supply those locally before testing rotation. Denial 0.7.0 also reads the same service for automatic brightness when that setting is enabled. Verify ambient-light reads and brightness changes on the OPD2413. On an existing image, set `DENIAL_SHELL_PROFILE=mobile` in `/etc/denial/session.conf` and follow the same sensor setup. Set the profile to `desktop` to return to the desktop shell at the next login. [Sensor setup and rollback](package-migration.md#sensor-setup)

## Build and replay

Use a native aarch64 Arch Linux ARM build host with `arch-install-scripts`, `base-devel`, Python, `jq`, `curl`, `zstd` and `e2fsprogs`. Install the sensor recipe build dependencies (`rust`, `gcc`, `glib2-devel`, `meson`, `ninja`, `patch`, `pkgconf` and `protobuf`) and the runtime dependencies listed in the PKGBUILDs. Build the project packages as an unprivileged user, then run the rootfs and image builders as root.

```sh
scripts/build-packages.sh dist/local-packages erhai-sddm erhai-sensors erhai-steinerd
sddm_package=$(realpath dist/local-packages/erhai-sddm-0.1.0-2-any.pkg.tar.xz)
sudo scripts/build-rootfs.sh dist/desktop --profile denial --sddm-package "$sddm_package" \
  --sensor-packages dist/local-packages --export-packages
scripts/verify-rootfs.py dist/desktop/arch-erhai-denial-aarch64.tar.zst --profile denial
sudo scripts/build-image.sh dist/desktop/arch-erhai-denial-aarch64.tar.zst \
  dist/desktop/arch-erhai-denial-aarch64.ext4 5G --profile denial
```

Use the actual filename printed by `makepkg` if the host uses a different package compression. The build verifies the two locked Denial hashes and signatures and trusts the Denial key only in a temporary build keyring. Pacman requires signatures for the distribution and Denial packages. If the rolling official repository has retired the locked Denial pair, use `--denial-packages DIRECTORY` with the two original archives, detached signatures and `denial-repo-key.asc`. The build verifies the same hashes, signatures and signing key. On GitHub Actions, set `denial_replay_run` to a matching desktop build run that still has its signed build-input artifact. Save the smaller Denial pair or the signed package bundle for later builds. The three local Erhai archives come from the project recipes. Omit `--sensor-packages` to build a mobile-shell image without the Erhai sensor packages.

Keep `package-bundle` and `local-packages` to replay the same package transaction. Replay verifies the signed archive set and checks the locked Denial pair again. Compare the package manifests to confirm the same versions.

```sh
sudo scripts/build-rootfs.sh dist/desktop-rebuild --profile denial --sddm-package "$sddm_package" \
  --sensor-packages dist/local-packages --package-dir dist/desktop/package-bundle
cmp dist/desktop/arch-erhai-denial-aarch64.packages.txt \
  dist/desktop-rebuild/arch-erhai-denial-aarch64.packages.txt
```

The desktop output is a userspace rootfs tarball and a file-backed ext4 filesystem. Supply the matching kernel, DTB and locally sourced firmware using the UniXNU installation guide. The root account is locked. Provision a named user with a local password before testing SDDM. Denial copies the display defaults into per-user state on first launch. For recovery, use a TTY or boot `systemd.unit=multi-user.target` to reach the provisioned login. [UniXNU and account provisioning](unixnu.md) · [Hardware acceptance](hardware-matrix.md)
