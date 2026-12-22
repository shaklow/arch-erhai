# Erhai Mesa

The daily Perpetua workflow also checks the stable Arch Linux ARM extra/mesa recipe. A newer numeric version or packaging revision dispatches the ARM64 build. The tested patch stack stays pinned. A changed Ubuntu source manifest requires review. The full patch set must apply with zero fuzz. The build checks NIR, a pacman upgrade, EGL and Vulkan before recording the verified lock in a separate job. The publisher forwards all four packages to the signed ARM64 main repository and R2. Failed checks leave the published set unchanged.

The upstream package revision N starts at N.3 in the complete build. The same daily check reads the libdisplay-info SONAME provided by the ARM64 extra database. A newer ABI alone advances the local revision, even when the ALARM Mesa recipe has not changed. Both Freedreno and Lavapipe declare the exact 64-bit SONAME dependency. The runner checks both ELF libraries, loads both ICDs, and verifies software Vulkan enumeration before publishing. If a future upgrade would break this dependency, wait for the matching build or switch the four packages together to a compatible official set. Never symlink different SONAMEs. The local .1 and .2 builds are for debugging only. To preview, run `python3 scripts/sync-mesa.py` with GitHub CLI access. To retry a new upstream version run build-mesa.yml with follow_upstream enabled. For a failed publication use publish-unixnu.yml with the successful build run ID. Only dispatch the build workflow on the integration branch for release-ready changes.


## Mesa 26.3.2

The test set `1:26.3.2-2.3` builds [the Arch Linux ARM recipe](https://github.com/archlinuxarm/PKGBUILDs/tree/273a20264540eb1105fc7e91903d2971c9120fd8/extra/mesa) with its graphics driver selection, Panfrost fix, source signature and four split packages. The [Ubuntu Erhai driver manifest](https://github.com/yzddmr6/onepluspad-2pro-mainline/blob/c0285888fde6e0a6e980d8f86f8dc9eef89f9d1a/packaging/mesa/shared/mesa/source.json) targets Mesa 26.2.6. Only its Adreno changes are in scope. Ubuntu distribution packaging, Snap and system settings stay outside this build.

| Source of the change | Coverage of the 11 Ubuntu patches |
| --- | --- |
| Already in 26.3.2 | A830v1 chip ID, imported syncobj fd lifetime, IR3 relative constant alias, float helper ordering and float saturation folding |
| Applied fixes | Shared context publication, thread-safe texture sequence numbers and explicit sync. Requesting an output fence alone no longer disables implicit synchronization. |
| Rebased A8xx passes | Runtime loop unrolling, exact-width typed SSBO reads and reuse of a read-only word across loop iterations |

All eight entries in the first two rows pass reverse patch checks on the staged source. The runtime unroll port retains the 26.3 test interpreter. The SSBO port uses the 26.3 base descriptor count plus three typed aliases on A8xx with isam.v and preserves the 64-byte set alignment. The new compute pass keeps the original byte offset as its cache key. Four tests exercise signed boundaries, writes, volatile loads and lowered signed division. In the last test 33 loads become 9 for the specified input.

Stage a new directory with `scripts/stage-mesa.sh --a8xx-typed-ssbo build/mesa`. The complete build includes the runtime-unroll and word-reuse passes. The default and `--a8xx-runtime-unroll` modes stage `-2.1` and `-2.2` for debugging. Use the manual `build-mesa.yml` workflow on `arch-erhai-unixnu` for the full set.

Keep all four packages together. Follow [main repository installation and rollback](https://github.com/shaklow/my-arch-repo#erhai-mesa-正式版). Verify the loaded renderer after restarting. Compare the same compositor, output mode and thermal conditions on both builds. Check frame pacing, suspend/resume, rendering artifacts and compute results on OPD2413 before drawing performance conclusions. The CI runner lacks an Adreno GPU.

## Historical 26.3.1 builds

The recipes and commands below refer to [the previous checkout](https://github.com/shaklow/arch-erhai/tree/2a10da4/). Use that revision when reproducing older artifacts.


The Arch Linux ARM mirror listed Mesa and vulkan-freedreno `1:26.3.1-3` for aarch64. This audit uses the verified Mesa 26.3.1 source tarball. Its SHA-256 is `4e4e438eac7b840a9383988cbb7c08dad8041da544b9319fc26d319fa7348961`. The six inputs are the patches in Ubuntu Erhai's `v0.7.0` source manifest. All six match the published hashes. [Mesa release checksums](https://docs.mesa3d.org/relnotes/26.3.1.html) · [Ubuntu patch manifest](https://github.com/yzddmr6/onepluspad-2pro-mainline/blob/v0.7.0/packaging/mesa/source.json)

| Change | Forward check | Reverse check | Result |
| --- | --- | --- | --- |
| Adreno A830v1 device entry | Fails | Passes | Present in the source release. |
| Freedreno sampler sequence allocator | Passes | Fails | Candidate for a Freedreno backport. |
| EGL shared-context publication | Passes | Fails | Candidate for a context-initialization backport. |
| Turnip Gen8 texture line offset | Fails | Passes | Present in the source release. |
| Turnip A8xx runtime loop unrolling | Fails | Fails | The rebased patch is available in the `1:26.3.1-3.2` candidate recipe. |
| Turnip exact-width read-only SSBO loads | Fails | Fails | The rebased patch is available in the `1:26.3.1-3.3` candidate recipe. |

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

## A8xx exact-width SSBO candidate

Stage `1:26.3.1-3.3` with `scripts/stage-mesa.sh --a8xx-typed-ssbo build/mesa-ssbo`. This recipe adds the exact-width SSBO port to the `3.2` runtime-unroll candidate. On A8xx with `isam.v`, Turnip appends R32, RG32 and RGBA32 aliases and uses their shared slot count throughout descriptor packing, layout sizes, indexing and the reported storage-buffer limits. The shader lowering keeps the reserved descriptor set in bindless constant allocation. It reads the actual base address from the first descriptor word without marking that read speculative. Non-aligned bases use the untyped load path, and robustness2 keeps its existing bounds-checked path. Dynamic rebasing preserves zeroed descriptors.

The local x86-64 NIR build passed 42 focused tests and all 6,208 enabled tests in `nir_tests`. The new tests check `vec3` decomposition, actual base alignment and the untyped fallback. The A830 DRM shim verified 320-byte storage descriptors with five slots, preserved aligned and misaligned addresses, the descriptor array stride and compilation of the indexed `uvec3` shader. The disassembly showed the indexed descriptor address read, two-component and one-component typed reads, and a three-component untyped fallback. Enabling robustness2 kept the original `isam.v` form for the `uvec3` read. Shim validation ends at pipeline creation. Adreno execution, robustness and performance remain device tests. [Vulkan smoke test](../tests/mesa/ssbo-smoke.c) · [Hardware acceptance](hardware-matrix.md)

The native ARM64 workflow passed the 42 focused tests with NIR assertions enabled. It built `mesa`, `vulkan-freedreno`, `vulkan-swrast` and `vulkan-mesa-implicit-layers`, upgraded all four with pacman, initialized surfaceless EGL, loaded the Freedreno ICD and enumerated llvmpipe. The downloaded ZIP SHA-256 matched the digest reported by GitHub. Extract `erhai-mesa-a8xx-typed-ssbo-test-packages.tar` from the ZIP and run `sha256sum --check --strict SHA256SUMS` in its extracted directory. All four checksums passed and all four `.PKGINFO` records reported `aarch64` and `1:26.3.1-3.3`. [ARM64 run](https://github.com/shaklow/arch-erhai/actions/runs/46416426562) · [Candidate archive](https://github.com/shaklow/arch-erhai/actions/runs/46416426562/artifacts/15377958482)

To repeat the shim test on an x86-64 build host, point `mesa_source` at the patched candidate source. Use Meson, Ninja, a C compiler, `glslangValidator`, `jq` and the Vulkan loader.

```sh
mesa_source=/absolute/path/to/patched/mesa-26.3.1
meson setup build/mesa-ssbo-check "$mesa_source" --buildtype=release \
  -Dbuild-tests=true -Db_ndebug=false -Dplatforms=[] -Dgallium-drivers=[] -Dvulkan-drivers=freedreno \
  -Dfreedreno-kmds=msm -Dtools=drm-shim,freedreno -Dopengl=false \
  -Dglx=disabled -Degl=disabled -Dllvm=disabled
build_dir=$(realpath build/mesa-ssbo-check)
driver=src/freedreno/vulkan/libvulkan_freedreno.so
manifest=src/freedreno/vulkan/freedreno_icd.x86_64.json
shim=src/freedreno/drm-shim/libfreedreno_noop_drm_shim.so
ninja -C "$build_dir" "$driver" "$manifest" "$shim"
jq --arg path "$build_dir/$driver" '.ICD.library_path = $path' \
  "$build_dir/$manifest" > "$build_dir/ssbo-smoke-icd.json"
glslangValidator -V tests/mesa/ssbo-smoke.comp -o "$build_dir/ssbo-smoke.spv"
cc -std=c11 -Wall -Wextra -Werror -I "$mesa_source/include" \
  tests/mesa/ssbo-smoke.c -Wl,-l:libvulkan.so.1 -o "$build_dir/ssbo-smoke"
(
  cd "$build_dir"
  export FD_GPU_ID=830 VK_DRIVER_FILES="$build_dir/ssbo-smoke-icd.json"
  export LD_PRELOAD="$build_dir/$shim" MESA_SHADER_CACHE_DISABLE=true IR3_SHADER_DEBUG=disasm
  ./ssbo-smoke > ssbo-disassembly.log 2>&1
  ./ssbo-smoke --robust2 > ssbo-robust2-disassembly.log 2>&1
)
grep -E 'isam\.base0|ldib\.b\.untyped' "$build_dir/ssbo-disassembly.log"
grep -F 'isam.v.base0 (u32)(xyz)' "$build_dir/ssbo-robust2-disassembly.log"
```
