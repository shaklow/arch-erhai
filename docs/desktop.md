# Denial desktop image

The `denial` profile adds Denial `0.7.0`, its matching Flutter engine, SDDM and its Qt virtual keyboard to the minimal ARM64 userspace. SDDM uses its Xorg greeter and lists Denial as a Wayland session. Denial uses the mobile shell after login. The profile also includes PipeWire, WirePlumber, the desktop portals, and Fcitx5 with the Chinese input add-ons. It uses Arch Linux ARM's Mesa, Freedreno and software Vulkan packages. Use this profile for desktop login checks before comparing the experimental Mesa builds. [Mesa candidates](mesa-audit.md)

## Verified ARM64 artifacts

The native run installed Denial `0.7.0-1`, Flutter engine `1:0.7.0-1`, `erhai-sensors 0.7.0-2` and `erhai-steinerd 0.1.0-1`. The signed archive replay matched the original package manifest. Both builds verified the mobile session setting, AArch64 library linkage, per-user output defaults and the offscreen SDDM login view with its Qt keyboard. The file-backed 5 GiB ext4 image passed a read-only filesystem check. [ARM64 CI](https://github.com/shaklow/arch-erhai/actions/runs/48720628253)

Unzip each artifact and run `sha256sum --check *.sha256` in the extracted directory. The rootfs artifact also includes the installed package manifest. The build inputs include the signed `package-bundle` and the three project archives in `local-packages`. [Rootfs](https://github.com/shaklow/arch-erhai/actions/runs/48720628253/artifacts/16489358811) · [5 GiB ext4 image](https://github.com/shaklow/arch-erhai/actions/runs/48720628253/artifacts/16489743445) · [Signed build inputs](https://github.com/shaklow/arch-erhai/actions/runs/48720628253/artifacts/16489498700)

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

## Rolling updates

The Denial image ships a setup script and two public keys. Provisioning runs it after the target initializes its own keyring. On an existing Arch Erhai desktop with a populated keyring, run the following once from the current arch-erhai-unixnu checkout.

```sh
sudo bash profiles/denial/repos/enable.sh
sudo pacman -Syu
```

The helper preserves existing sections and saves the original pacman.conf as pacman.conf.before-erhai on the first edit. It verifies the bundled [myarchrepo key](https://github.com/shaklow/my-arch-repo/blob/e502874395913d3b4a73411772b2aca051bed60e/myarchrepo.gpg) and [Denial key](https://packages.denialwm.org/denial-repo-key.asc) before locally signing their fingerprints. New sections require signed databases and packages. The official [denial] repository supplies the shell and Flutter engine together. The build inputs remain pinned for replay.

Use the [reviewed ARM64 packages](https://github.com/shaklow/my-arch-repo/blob/main/pkgs/denial-phone.json) from myarchrepo. Leave the full [denial-phone] repository disabled. Install only the packages you need, for example `sudo pacman -Syu battery-stats stylus-link weatherd`. Subsequent upgrades use `sudo pacman -Syu`. The system units battery-statsd.service and stylus-link.service are optional. Enable them only when testing the corresponding hardware. The weather service starts on user D-Bus requests. No peripheral behavior has been verified on OPD2413.
