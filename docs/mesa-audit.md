# Mesa 26.3.1 source audit

The Arch Linux ARM mirror listed Mesa and vulkan-freedreno `1:26.3.1-3` for aarch64. This audit uses the verified Mesa 26.3.1 source tarball. Its SHA-256 is `4e4e438eac7b840a9383988cbb7c08dad8041da544b9319fc26d319fa7348961`. The six inputs are the patches in Ubuntu Erhai's `v0.7.0` source manifest. All six match the published hashes. [Mesa release checksums](https://docs.mesa3d.org/relnotes/26.3.1.html) · [Ubuntu patch manifest](https://github.com/yzddmr6/onepluspad-2pro-mainline/blob/v0.7.0/packaging/mesa/source.json)

| Change | Forward check | Reverse check | Result |
| --- | --- | --- | --- |
| Adreno A830v1 device entry | Fails | Passes | Present in the source release. |
| Freedreno sampler sequence allocator | Passes | Fails | Candidate for a Freedreno backport. |
| EGL shared-context publication | Passes | Fails | Candidate for a context-initialization backport. |
| Turnip Gen8 texture line offset | Fails | Passes | Present in the source release. |
| Turnip A8xx runtime loop unrolling | Fails | Fails | The rebased patch is available in the `1:26.3.1-3.2` candidate recipe. |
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

## A8xx runtime-unroll candidate

Stage the `1:26.3.1-3.2` recipe with the opt-in flag. The same command without the flag still stages the `1:26.3.1-3.1` comparison baseline.

```sh
scripts/stage-mesa.sh --a8xx-runtime-unroll build/mesa-a8xx
```

The port runs the Gen8 compute-only pass after vector shrinking and before load/store vectorization. The expanded-loop register-pressure cap stays within the allocator's existing register limit. The original NIR test evaluator passed the result width to constant evaluation, which made comparisons with 32-bit inputs evaluate as 1-bit integers. The port derives the width the same way as NIR constant folding and adds a regression that checks the two expected memory offsets across a 32-bit wrap. The local x86-64 build passed 37 focused tests and all 6,203 enabled tests in `nir_tests`.

The ARM64 build ran the same 37 focused tests with NIR assertions enabled. It then upgraded the four `1:26.3.1-3.2` packages together and repeated the EGL, Freedreno loader and software Vulkan checks. The downloaded ZIP, the four inner package hashes and their aarch64 version metadata passed verification. Unzip the artifact and extract `erhai-mesa-a8xx-runtime-unroll-test-packages.tar` before checking its `SHA256SUMS`. Adreno compute output and performance remain part of the device acceptance run. [Verified ARM64 run](https://github.com/shaklow/arch-erhai/actions/runs/46408989021) · [Candidate archive](https://github.com/shaklow/arch-erhai/actions/runs/46408989021/artifacts/15374976676)

## Remaining Turnip changes

The exact-width SSBO patch still conflicts in `tu_device.cc` and `tu_shader.cc` with the runtime-unroll port applied. Account for the current `compiler_options.enable_ssbo_emulation` flag and reserved descriptor set when calculating bindless constant allocation. Review descriptor limits, strides and shader lowering together. The patch uses an aligned typed read and an untyped fallback when the actual SSBO base is misaligned. Reference tests need both descriptor indexing and unaligned buffer ranges on Adreno.
