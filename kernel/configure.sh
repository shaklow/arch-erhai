#!/usr/bin/env bash
# Sourced by scripts/build-kernel.sh. Keep the upstream merge order.
python3 "$project/kernel/check-msm-priority.py" "$source_dir"
(
    cd "$source_dir"
    fragments=$(devices/config --fragments erhai)
    mapfile -t inputs <<< "$fragments"
    scripts/kconfig/merge_config.sh -m -O "$out" "${inputs[@]}" "$project/kernel/unixnu.config"
)
make "${args[@]}" olddefconfig
grep -qx '# CONFIG_ARM64_FDT_HANDOFF is not set' "$out/.config"
for option in KEYBOARD_ONEPLUS_POGO TOUCHSCREEN_NT36536_SPI SND_SOC_AW88261 SND_SOC_WCD939X SND_SOC_WCD939X_SDW SND_SOC_WCD_MBHC TYPEC_MUX_WCD939X_USBSS; do
    grep -Eq "^CONFIG_$option=(y|m)$" "$out/.config" || {
        echo "Missing device support CONFIG_$option." >&2
        exit 1
    }
done
for option in PHY_QCOM_QMP_UFS BLK_DEV_SD RD_ZSTD EXT4_FS NVMEM_SPMI_SDAM DRM_PANEL_ONEPLUS_ICELAND_NT36536 TYPEC EFI EFI_STUB EFI_ARMSTUB_DTB_LOADER BLK_DEV_INITRD SCSI_UFSHCD SCSI_UFS_QCOM DEBUG_INFO_BTF DEBUG_INFO_BTF_MODULES FRAMEBUFFER_CONSOLE VT_HW_CONSOLE_BINDING; do
    if ! grep -qx "CONFIG_$option=y" "$out/.config"; then
        echo "Kernel configuration did not enable CONFIG_$option." >&2
        exit 1
    fi
done
