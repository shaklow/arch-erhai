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

## Browsers

Install Firefox with `sudo pacman -Syu --needed firefox`. Close existing instances and launch from a Wayland terminal with `MOZ_LOG=FFmpegVideo:5,Dmabuf:4 firefox`. Play a known H.264 or HEVC clip. Look for the V4L2 decoder, DRM PRIME negotiation and repeated `V4L2 Got one frame` messages as described in the [Phonewave tests](https://github.com/denialwm/phonewave/blob/7fc169f5ae505829e17e30a3c6b4b44147abbb69/image/recipes/ffmpeg-denial/patches/README.md). Record the browser version and dropped frames. Keep logs local as they can contain browsing data.

Chromium remains unverified. Check the playing stream in `chrome://media-internals` for the decoder implementation and platform decoder flag. GPU compositing alone cannot establish hardware video decoding. Keep the sandbox enabled. The older erhai-iris-vaapi recipe remains separate. No global VA-API driver override or browser flags are installed.
