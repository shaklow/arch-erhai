#!/usr/bin/env bash
set -euo pipefail
dtb=$1
test "$(fdtget "$dtb" / compatible)" = 'oneplus,erhai qcom,sm8750'
test "$(fdtget "$dtb" /sound model)" = OnePlus-Pad-2-Pro
test "$(fdtget -t x "$dtb" /reserved-memory/gunyah-hyp@80000000 reg)" = '0 80000000 0 1200000'
test "$(fdtget -t x "$dtb" /reserved-memory/ramoops@afff00000 reg)" = 'a fff00000 0 100000'
test "$(fdtget -t x "$dtb" /chosen/framebuffer@fc800000 width)" = d40
test "$(fdtget "$dtb" /soc@0/spmi@c400000/pmic@7/gpio@8800/charger-usb-therm-default-state pins)" = gpio12
test "$(fdtget "$dtb" /soc@0/spmi@c400000/pmic@7/gpio@8800/charger-board-therm-default-state pins)" = gpio18
if fdtget "$dtb" /chosen bootargs >/dev/null 2>&1 ||
   fdtget -p "$dtb" /chosen/fdt-handoff >/dev/null 2>&1 ||
   fdtget -p "$dtb" /reserved-memory/cpusys-vm-mem@80e00000 >/dev/null 2>&1 ||
   fdtget -p "$dtb" /soc@0/spmi@c400000/pmic@7/gpio@8800/charger-therm-default-state >/dev/null 2>&1 ||
   fdtget "$dtb" /thermal-sensor-batt pinctrl-0 >/dev/null 2>&1; then
    echo 'Unexpected Android boot overrides, overlapping OPD2413 memory, or SPMI-restricted thermistor pinctrl' >&2
    exit 1
fi
