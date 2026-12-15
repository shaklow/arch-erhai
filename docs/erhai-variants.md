# Erhai hardware variants

Keep one Perpetua kernel for OPD2413 and reuse Phonewave's Erhai userspace. Check the running board and firmware before adopting a charging profile or changing reserved memory. The evidence below covers published sources and firmware inventories. We have no paired live device trees, measurements or verified regional parts lists.

## Reproduce the OnePlus comparison

Run `bash scripts/audit-erhai-variants.sh` with Git and network access, or pass a local OnePlusOSS clone containing the four pinned commits. The script compares Git root trees, prints the ten board overlays per release, checks sensor and touch includes and lists charging protocols. It exits on a tree mismatch. Review the printed values when updating the pins.

[OnePlusOSS modules and device trees](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750) publishes separate pad_2_pro and pad_3 branches. Each pair has identical tracked content, including file modes and paths.

| Android | Pad 2 Pro | Pad 3 | Shared root tree | Entries (recursive) |
|---|---|---|---|---:|
| 15.0.1 | 7d01699867ef | e88857998f11 | `3463fcc0681fcac972d67ca8128c1322fcfb4101` | 19,393 |
| 16.0.0 | cc463675855a | 1328964c6541 | `bcde3b9aaa448501e010237e64dcd089b2891c61` | 20,684 |

The [board overlays](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750/tree/cc463675855afb8702a263f415330a240f5cd919/kernel_platform/qcom/opensource/devicetree/oplus) select by project, hardware revision, gauge and sometimes region. The 24926 and non-EU 24976 DVT files differ only in project ID and charging include. The [charging sources](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750/tree/cc463675855afb8702a263f415330a240f5cd919/kernel_platform/qcom/opensource/devicetree/oplus/oplus_chg/erhai) declare the following protocol values in watts. Actual negotiated power depends on the device and charger.

| Project | Gauge ID and source | VOOC | UFCS | PPS |
|---|---|---:|---:|---:|
| 24924, 24926 | 1, Qualcomm QBG | 67 | 44 | 33 |
| 24974, 24976 standard | 1, Qualcomm QBG | 80 | absent | 33, regional override 55 for 0xA7 |
| 24974, 24976 EU | 2, pack gauge BQ27Z561 at 0x55 | 80 | absent | 55 |

The EU keyboard include also switches from a battery support flag to firmware update flags. These are concrete configuration variants. The retail model alone cannot identify the selected overlay. The C.34 pen firmware path contains 24926 and Phonewave records 24976. Neither path establishes a universal model-to-project mapping.

## Cross-checks and local decisions

Compare the OPD2413 C.34 [sensor inventory](https://github.com/yzddmr6/onepluspad-2pro-mainline/blob/c0285888fde6e0a6e980d8f86f8dc9eef89f9d1a/packaging/sensors/rom-config.json) and [firmware manifest](https://github.com/yzddmr6/onepluspad-2pro-mainline/blob/c0285888fde6e0a6e980d8f86f8dc9eef89f9d1a/packaging/firmware-manifest.json) with the [Phonewave device notes](https://github.com/denialwm/phonewave/blob/7fc169f5ae505829e17e30a3c6b4b44147abbb69/devices/erhai/README.md) and [stock hashes](https://github.com/denialwm/phonewave/blob/7fc169f5ae505829e17e30a3c6b4b44147abbb69/devices/erhai/boot/tail/stock-firmware.sha256).

- All ten overlays include the same sensor and touch files. Both inventories describe BMI3x0, MXG4300, STK3B6x and BU52053NVX. Keep steinerd, load the unit's own Android registry and verify rotation and touch alignment in all four orientations.
- The touch node maps all four projects to NT36536 firmware 0x2XN242CN00. The Android 16 display include files for 24924 and 24926 differ by a blank line. Keep Perpetua's display and touch drivers. Test pen input and CPS8601 charging separately.
- The later audio overlay, camera overlay and Wi-Fi overlay each list all four projects. Camera factory checks include 0xc658 and 0xd154. Actuator and EEPROM nodes alone cannot confirm populated part numbers. Retain local amplifier files, UCM aliases and Wi-Fi board data. Test audio routing and autofocus independently.
- The SHA-256 values for adsp.mdt, adsp_dtb.mdt, cdsp.mdt and cdsp_dtb.mdt all differ between the two inventories. Builds may differ by release. Keep matched firmware sets and private calibration on each device.
- The [Perpetua DTS](https://github.com/denialwm/linux-perpetua/blob/f5ece4d2cb837a652958237e3c547c28bac0ee2f/arch/arm64/boot/dts/qcom/sm8750-oneplus-erhai.dts) marks the external gauge for probing and carries a SuperVOOC strategy referencing an 80 W adapter. Its [config](https://github.com/denialwm/linux-perpetua/blob/f5ece4d2cb837a652958237e3c547c28bac0ee2f/devices/erhai/kernel.config) selects SC8547 and SVOOC modules. Our board patch does not select an OEM project-specific strategy. Review the current and thermal limits for the actual board before fast-charge tests. Adapter rating alone cannot determine cell current.
- Keep [UniXNU boot handling and C.34 reservations](perpetua.md). EFI handoff, Android slot policy, firmware paths, RTC offset and ramoops placement require separate validation. Shared sources cannot establish matching partition layouts, bootloader policy or reserved memory.

## Evidence needed on hardware

Record the original Android project, PCB revision, gauge and region from the selected stock device tree where available. Record build and slot separately. Compare live reserved-memory ranges and partition names and sizes with the UniXNU layout before changing reservations. Check gauge detection, battery temperature and ordinary charging first. Record results in the [hardware matrix](hardware-matrix.md). Never upload raw persist, identifiers, full boot arguments or proprietary blobs.
