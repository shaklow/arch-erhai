# Ubuntu Erhai v1.0.2 kernel for OPD2413

This UniXNU branch uses `yzddmr6/linux-sm8750` at `e87020348141086978e542fcd9661fbf4359e82a`, the kernel pinned by Ubuntu Erhai v1.0.2. The base is Linux 7.4-rc2. The new build uses `7.4.0-rc2-erhai-dev-arch-erhai-v102` as its module ABI and pacman package suffix. [Ubuntu kernel pin](https://github.com/yzddmr6/onepluspad-2pro-mainline/blob/v1.0.2/kernel/source.json) · [Shared kernel source](https://github.com/yzddmr6/linux-sm8750/tree/e87020348141086978e542fcd9661fbf4359e82a)

The shared source reserves the ABL splash framebuffer and preserves the bootloader's panel supply voltage during handoff. It also brings USB-C, dock, GPU, Wi-Fi and pen charging fixes. [Changes since the previous Arch candidate](https://github.com/yzddmr6/linux-sm8750/compare/658c139dd9f3f51acd019545febb65f7a7956be2...e87020348141086978e542fcd9661fbf4359e82a)

## Build and installation

The native ARM64 workflow enables the EFI stub, initrd support and BTF, and builds the Image, OPD2413 DTB, modules and external-module headers together. Local kernel builds require `pahole` as well as the usual Linux ARM64 build tools. The packaging job generates the UniXNU split files for the new release and checks the installed kernel and its matching modules. [ARM64 build and packaging](https://github.com/shaklow/arch-erhai/actions/runs/47632855144)

Use the [UniXNU installation guide](unixnu.md) for a fresh rootfs with the shared kernel as the sole installed release. Build `erhai-firmware-local` from the [v1.0.2 firmware manifest](package-migration.md) to include the stock Bluetooth firmware pair. `linux-erhai-headers-7.4.0-rc2-erhai-dev-arch-erhai-v102` is needed for building external modules.

Record the ABL display handoff, cold boots, Bluetooth, USB-C and pen charging in the [hardware matrix](hardware-matrix.md) for physical-device acceptance. The signed feed tracks this build through the `linux-erhai` and `linux-erhai-headers` selectors.
