# Iris video decoding on Erhai

The Phonewave desktop uses Denial's FFmpeg V4L2 M2M decoders. The pinned [Erhai report](https://github.com/denialwm/phonewave/blob/7fc169f5ae505829e17e30a3c6b4b44147abbb69/devices/erhai/README.md#video) covers H.264, HEVC, VP9 and AV1 through FFmpeg and H.264 and HEVC in Firefox. The report applies to the upstream tablet. OPD2413 on UniXNU still needs physical tests.

## Installation and checks

New desktop builds include mpv and the GStreamer base, good and bad plugins. The optional [diagnostic script](../scripts/erhai-video.py) runs from a checkout of the arch-erhai-unixnu branch. Upgrading erhai-overrides from 1-5 to 1-6 removes `/usr/bin/erhai-video` automatically. Existing Phonewave installs can add the players and update in one transaction. Firefox is optional.

```sh
sudo pacman -Syu --needed erhai-overrides ffmpeg-denial mpv gst-plugins-base gst-plugins-good gst-plugins-bad
```

From the repository root, run `python3 scripts/erhai-video.py status` as the logged-in user. Check for the private OPD2413 firmware at `/usr/lib/firmware/qcom/sm8750/erhai/vpu35_4v.mbn` and Iris video nodes. The firmware comes from local provisioning. Device numbers can vary. Decoder listings show compiled support or registered elements. Only testing a clip confirms decoding.

Use a short local single-video MP4 or WebM with a known codec. Start with 1080p H.264, then repeat with HEVC, VP9, AV1 and 10-bit HEVC.

```sh
python3 scripts/erhai-video.py verify sample.mp4
python3 scripts/erhai-video.py mpv sample.mp4
python3 scripts/erhai-video.py gst sample.mp4
```

- `verify` explicitly selects a software decoder and the matching V4L2 decoder. It compares up to 60 decoded frames in order, converted to NV12 or P010. Missing devices, empty output and mismatches fail. This tests decoded pixels. Check timing and display separately.
- `mpv` skips user configuration for this invocation and prefers the matching FFmpeg V4L2 decoder. Check the selected decoder in the verbose log for a possible software fallback. Check seeking, audio sync, colour and dropped frames. Ordinary mpv launches retain their defaults.
- `gst` explicitly selects the stateful V4L2 element and sends at most 60 buffers to a test sink. Check for raw video caps and actual buffer chain messages. An absent element indicates that GStreamer could not register that path. It can differ from FFmpeg support. This test does not display frames.

## Optional Iris VA support

The [ARM64 driver recipe and launcher](https://github.com/shaklow/my-arch-repo/tree/main/pkgs/erhai-iris-vaapi) live in the signed package repository. The [0.4.0-2 build](https://github.com/shaklow/my-arch-repo/actions/runs/49224216277/job/151432631805) uses the preserved 4125b11 archive and [Ubuntu integration patches](https://github.com/yzddmr6/onepluspad-2pro-mainline/tree/c0285888fde6e0a6e980d8f86f8dc9eef89f9d1a/packaging/iris-vaapi). It includes GPU copy and RGB to NV12 conversion. AV1 remains on the Denial V4L2 path.

Use the regular UniXNU kernel starting with `7.3.7-perpetua-erhai-2`. Its [Iris patch](../kernel/iris-decode-order.patch) exposes the two decoder display-delay controls. Clients can request decode order before streaming. Synchronous VA clients can stall on earlier kernels. The isolated plc5 charging build includes the same controls.

With the signed [myarchrepo feed](https://github.com/shaklow/my-arch-repo) configured, update and install the optional packages together. Follow the [UniXNU upgrade procedure](unixnu.md) for a kernel change. Verify the running version and select your MSM render node below.

```sh
sudo pacman -Syu --needed linux-erhai erhai-iris-vaapi libva-utils gst-plugin-va gst-plugins-base gst-plugins-good gst-plugins-bad
uname -r
ls -l /dev/dri/by-path/ /dev/dri/renderD*
node=/dev/dri/renderD128
LIBVA_DRIVER_NAME=v4l2 vainfo --display drm --device "$node"
erhai-gst-va gst-inspect-1.0 va
python3 scripts/erhai-video.py gst-va sample.mp4
erhai-gst-va gst-play-1.0 sample.mp4
```

The driver installs the libva MSM discovery symlink, so VA-aware programs may discover it automatically. GStreamer uses Arch's separate `gst-plugin-va`. The launcher admits Iris through the vendor filter and gives `vah264dec`, `vah265dec` and `vavp9dec` rank 512 for one command. It preserves an existing rank or driver override and uses a temporary plugin registry. Run it with the player fully closed. No global environment or Firefox preferences are installed.

Test H.264, HEVC and VP9 separately. The `gst-va` check forces a VA element and fails if no sink buffer is reported. Check seeking near the beginning and end, resume after suspend and compare dropped frames and power with the same clip, brightness and duration on the original path. A listed profile alone cannot establish playback. To stop using the launcher, open the player normally. To remove the VA driver and its discovery link, close VA clients and run `sudo pacman -R erhai-iris-vaapi`. Keep the Denial FFmpeg and kernel packages.

### Encoder checks

Check `vainfo` for the requested profile with `VAEntrypointEncSlice` and `ffmpeg -encoders` for the VA encoder. Run the following with the MSM node selected above. Each command generates 60 NV12 frames at 720p, requests a specific VA encoder and checks that the software decoder returns all 60 frames from the temporary file. Verify the Iris interrupt count in `/proc/interrupts` increases during an otherwise idle run. Record the profile, output quality and sustained rate separately before relying on recording or streaming.

```sh
python3 scripts/erhai-video.py encode-h264 --device "$node"
python3 scripts/erhai-video.py encode-hevc --device "$node"
```

## Browsers

Install Firefox with `sudo pacman -Syu --needed firefox`. Close existing instances and launch from a Wayland terminal with `MOZ_LOG=FFmpegVideo:5,Dmabuf:4 firefox`. Play a known H.264 or HEVC clip. Look for the V4L2 decoder, DRM PRIME negotiation and repeated `V4L2 Got one frame` messages as described in the [Phonewave tests](https://github.com/denialwm/phonewave/blob/7fc169f5ae505829e17e30a3c6b4b44147abbb69/image/recipes/ffmpeg-denial/patches/README.md). Record the browser version and dropped frames. Keep logs local as they can contain browsing data.

For a separate Firefox VA trial, close Firefox and run `LIBVA_DRIVER_NAME=v4l2 MOZ_LOG=FFmpegVideo:5,Dmabuf:4 firefox --no-remote -P` with a disposable profile. Compare the same clips and verify VA selection and decoded frames in the log. The environment selects a libva driver only if Firefox actually chooses VA. Keep sandboxing enabled.

Chromium remains unverified. Check the playing stream in `chrome://media-internals` for the decoder implementation and platform decoder flag. GPU compositing alone cannot establish hardware video decoding. Keep the sandbox enabled. No global VA-API driver override or browser flags are installed.
