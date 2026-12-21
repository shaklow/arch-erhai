# Omokage for UniXNU

![Omokage on a simulated 3392 × 2400 display](preview.png)

The preview uses the actual staged picker with a host framebuffer and a sample countdown. The [advanced menu](advanced.png) uses the same brush labels as the main picker. The asterisk marks the default kernel. The status band shows the selected kernel’s full release. On the tablet, installed systems, default, countdown, language and notices come from UniXNU.

## Build

Install Python 3.11+ and Pillow on the build host (`python-pillow` on Arch or `python3-pil` on Debian). The [source build](../../docs/unixnu.md) uses Omokage automatically. The Arch-only and Android + Arch source installers call the same staging script. Set `ERHAI_PICKER=stock` before starting a source build to retain the original cards. For the macOS layouts, `scripts/prepare-unixnu.sh --stock-picker NEW_DIRECTORY` has the same effect.

A compatible local theme ZIP can be passed with `--theme ZIP` or via `ERHAI_PICKER=/absolute/path/to/theme.zip`. This port requires one 1920 × 1080 background.png, one 540 × 70 select_c.png and a compatible GRUB PFF2 brush_menu.pf2. The compiler reads only those files. It does not run the upstream installer or interpret arbitrary theme.txt directives.

The artwork and brush font are compiled into the graphics picker. Use a new source build and the corresponding firmware update procedure for your layout. Changing unixnu.toml or updating the kernel does not replace the renderer. Prebuilt upstream firmware keeps its original UI. Do not reinstall or repartition a working device to change its theme.

The menu adapts to the landscape display. Touch and keyboard selection use the same slots. The [Chinese picker](chinese.png) combines Dersu Uzala lettering with Aa 玫瑰庄园体 for Chinese characters, including the advanced menu, countdown and hints. Kernel releases retain the regular font. Missing glyphs fall back to UniXNU's font. The stock fallback remains available for unsupported displays.

## Regenerating the Chinese menu

Normal builds read `han.bin` directly. It contains 83 character masks at 64 × 64 with two bits per pixel. To regenerate it from the repository root, install Pillow and fonttools and provide a licensed copy of Aa 玫瑰庄园体 1.000 and a pinned UniXNU checkout.

```sh
python3 scripts/omokage-han.py /path/to/aameiguizhuangyuanti.ttf "$MACOS_PROJECT/firmware/boot-manager/generated/PickerAssets.h" firmware/omokage/han.bin
```

## Asset credits

- Chinese menu glyphs from Aa 玫瑰庄园体 (AaMGZYT), © 2023 HanMeiHutong (XiaMen) Technology Co.Ltd. For non-commercial use only, per the font supplier. The original TTF is excluded. Obtain separate permission from the rights holder for commercial use.

- Original theme: [CECHAMO81/Omokage_Grub_Theme](https://github.com/CECHAMO81/Omokage_Grub_Theme/tree/8d709905d2bcb4705fa416b3e119a83ca9f50a34). The supplied GRUB ZIP is included unchanged.
- Wallpaper artwork: [Rella](https://www.pixiv.net/en/users/163536). Hatsune Miku © Crypton Future Media, INC.
- Fonts in the archive: Dersu Uzala brush and Fira Code. Only the brush menu font is embedded from this archive.
- See the [upstream usage and attribution terms](https://github.com/CECHAMO81/Omokage_Grub_Theme/blob/8d709905d2bcb4705fa416b3e119a83ca9f50a34/README.md#usage--license-terms). Respect the non-commercial artwork conditions and retain attribution. Artwork and fonts remain subject to their own terms.
