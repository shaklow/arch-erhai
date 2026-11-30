# Mesa 26.3.1 source audit

The Arch Linux ARM mirror listed Mesa and vulkan-freedreno `1:26.3.1-3` for aarch64. This audit uses the verified Mesa 26.3.1 source tarball. Its SHA-256 is `4e4e438eac7b840a9383988cbb7c08dad8041da544b9319fc26d319fa7348961`. The six inputs are the patches in Ubuntu Erhai's `v0.7.0` source manifest. All six match the published hashes. [Mesa release checksums](https://docs.mesa3d.org/relnotes/26.3.1.html) · [Ubuntu patch manifest](https://github.com/yzddmr6/onepluspad-2pro-mainline/blob/v0.7.0/packaging/mesa/source.json)

| Change | Forward check | Reverse check | Result |
| --- | --- | --- | --- |
| Adreno A830v1 device entry | Fails | Passes | Present in the source release. |
| Freedreno sampler sequence allocator | Passes | Fails | Candidate for a Freedreno backport. |
| EGL shared-context publication | Passes | Fails | Candidate for a context-initialization backport. |
| Turnip Gen8 texture line offset | Fails | Passes | Present in the source release. |
| Turnip A8xx runtime loop unrolling | Fails | Fails | The patch needs rework around IR3 NIR lowering and register allocation. |
| Turnip exact-width read-only SSBO loads | Fails | Fails | The patch needs rework around Vulkan device and shader state. |

The two forward-applying fixes pass a combined `git apply --check` with the Arch Linux ARM Panfrost patch on the pristine source tree. The Arch Linux ARM Build System key `68B3537F39A313B3E574D06777193F152BDBE6A6` verified both aarch64 packages at `1:26.3.1-3`. Their `.BUILDINFO` records share the PKGBUILD hash `aeb336668b0ebe7108590195a51774d557f8d552af9efa5409765bb252941b33`. The public recipe at the corresponding version commit has hash `15eb01a3f0c70e50f2951e26f758f81411ec3ca1c56f861aceae0b3c7112599f` and declares `arch=(x86_64)`. Use it as the starting point for an aarch64 test recipe and account for the build differences before replacing distro packages. Playback, rendering and suspend acceptance require an OPD2413 baseline with the stock Arch packages. [Arch Linux ARM recipe](https://github.com/archlinuxarm/PKGBUILDs/tree/5e261bb0fa365b81951ef8880e9dbf5b1285fcf5/extra/mesa)

```sh
cd mesa-26.3.1
git apply --check /path/to/ubuntu-erhai/packaging/mesa/patches/NAME
git apply --reverse --check /path/to/ubuntu-erhai/packaging/mesa/patches/NAME
```

## ARM64 test build

`scripts/stage-mesa.sh build/mesa` stages the verified public recipe, the two candidate patches and the upstream signing keys in a new directory. The derived recipe builds `1:26.3.1-3.1` and keeps the public recipe's driver build options. The workflow uses a disposable Arch Linux ARM chroot to upgrade `mesa`, `vulkan-freedreno`, `vulkan-swrast` and `vulkan-mesa-implicit-layers` together.

The verified ARM64 run upgraded all four packages in one pacman transaction, initialized surfaceless EGL 1.5, negotiated Freedreno loader interface 7 and enumerated llvmpipe with `vulkaninfo`. The downloaded artifact's SHA-256, its four inner package hashes and the aarch64 version metadata were checked separately. Adreno rendering and performance acceptance remain in the [OPD2413 hardware matrix](hardware-matrix.md). [Verified run](https://github.com/shaklow/arch-erhai/actions/runs/46402172365) · [Package archive](https://github.com/shaklow/arch-erhai/actions/runs/46402172365/artifacts/15370279128)

Unzip the GitHub artifact, then run these commands from an empty directory containing the extracted tar file.

```sh
tar -xf erhai-mesa-arm64-test-packages.tar
sha256sum --check --strict SHA256SUMS
```

## Remaining Turnip changes

- The runtime-unroll patch conflicts in `ir3_nir.c` and `ir3_ra.c`. Port the Gen8 compute-only pass at the point before load/store vectorization and review the register-pressure cap against the current allocator. Preserve the Ubuntu patch's signed and unsigned loop tests, serialized marker test and rejection cases for volatile loads, subgroups and side effects.
- The exact-width SSBO patch conflicts in `tu_device.cc` and `tu_shader.cc`. Review descriptor limits, strides and shader lowering together. The patch uses an aligned typed read and an untyped fallback when the actual SSBO base is misaligned. Reference tests need both descriptor indexing and unaligned buffer ranges on Adreno.
