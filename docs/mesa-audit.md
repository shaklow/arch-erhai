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

The two forward-applying fixes also pass a combined `git apply --check` on the pristine source tree. Compare the installed Arch package's build recipe before choosing patches for a test package. Playback, rendering and suspend acceptance require an OPD2413 baseline with the stock Arch packages.

```sh
cd mesa-26.3.1
git apply --check /path/to/ubuntu-erhai/packaging/mesa/patches/NAME
git apply --reverse --check /path/to/ubuntu-erhai/packaging/mesa/patches/NAME
```
