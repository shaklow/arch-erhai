# Denial native charging with optional UFCS

The signed kernel keeps Denial's charging policy. The separate `7.3.7-perpetua-erhai-ufcs3` build adds a fixed UFCS contract to that same policy. It is for supervised OPD2413 testing on the C.34 Qualcomm QBG configuration only. Confirm a [UFCS-capable project and gauge](erhai-variants.md) before testing. The board label alone cannot establish compatibility. The previous [Ubuntu-based plc4 implementation](https://github.com/shaklow/arch-erhai/tree/charging-test-plc4-f1025ea/charging) is archived.

## What changes

- [Perpetua 0c4e7e76](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8) supplies qcom_battmgr, sc8547_charger, sc8547_svooc, board data, charging limits, low-battery recovery, PLC and thermal policy. The [integration patch](../charging/denial.patch) adds input arbitration and access to the master PHY. The normal Iris patch is included.
- The [manifest](../charging/ubuntu.files) pins 29 files under [Ubuntu's UFCS directory](https://github.com/yzddmr6/linux-sm8750/tree/e87020348141086978e542fcd9661fbf4359e82a/drivers/power/supply/ufcs). No Ubuntu battery manager, second SC8547 driver, private keys or replacement device tree is installed. Dynamic PPS and active QC negotiation are outside this build. Denial's original fixed PD remains available.
- The [UFCS worker](../charging/erhai_ufcs.inc) runs inside Denial's serial charger worker. It is disabled at module load unless explicitly requested. Only Fast with automatic battery charging on a plain DCP can proceed after both native silent retries. Allow at least 20 seconds for those retries. Any valid SuperVOOC frame blocks the fallback for that connection. Native PLC stays specific to SuperVOOC.
- The fallback requires both pumps stopped, input limited to 500 mA, exclusive D+/D− routing, valid battery and connector samples, no thermal vote or OTG request and 4.5–5.5 V measured input. Battery admission requires 15 to below 40 °C, 3.30 to below 4.35 V and less than 90% charge. A reported cable capability covering 9 V and 1.5 A is mandatory. Some adapters or cables will therefore remain at normal charging.
- Only a confirmed 9 V, 1.5 A contract with measured 8.5–9.5 V can lift the buck ceiling to 1.5 A. The 13.5 W ceiling describes input. Battery power depends on losses and system load. Higher-power pump modes and UFCS bypass are excluded.
- During charging the worker polls at 750 ms intervals with a 3 s source watchdog. Derating, lost telemetry, a mode change, controller fault, thermal limit, firmware shutdown request or disconnect causes exit. The driver requests a lower input limit, stops UFCS and waits for offline or measured 4.5–5.5 V before returning control to the normal ramp. An unresolved exit blocks suspend. Verify physical VBUS and recovery independently.

## Build and verification

Use a native ARM64 host with the [kernel dependencies](perpetua.md). Run from the repository root with a local Perpetua clone containing the pinned commit. Use a new empty output directory. Staging applies patches in a temporary worktree.

```sh
gcc -Wall -Wextra -Werror -fsanitize=undefined charging/test-ufcs.c -o /tmp/test-ufcs
/tmp/test-ufcs
gcc -Wall -Wextra -Werror -Wno-unused-parameter -fsanitize=undefined charging/test-session.c -o /tmp/test-session
/tmp/test-session
bash charging/build.sh /path/to/linux-perpetua /path/to/empty-output
```

The [candidate workflow](../.github/workflows/charging-candidate.yml) runs on a `charging-test-*` tag. The artifact includes Image, matching DTB, modules, config, release and a separate checksum. Verify with `sha256sum -c charging-candidate.sha256`. It needs a matching initramfs. Keep the known-good signed kernel and fallback intact. No automatic ESP changes, installation or signed publication occur.

## Hardware checks

1. Keep the default setting and compare boot, normal charging, low-battery policy, thresholds, USB data, headset, OTG, lid sleep and resume against the signed kernel. Test [erhai-charge](desktop.md#charging-on-opd2413) with the OPPO 100W adapter, its matching cable and a power meter. Confirm SuperVOOC and PLC separately. The adapter rating cannot establish tablet input power.
2. On the candidate only, the read-only module parameter is `sc8547_svooc.ufcs_buck=1`. Enable it for a supervised test boot only. Check `/sys/module/sc8547_svooc/parameters/ufcs_buck` and run `python3 scripts/inspect-power.py`. The attribute `/sys/class/power_supply/sc8547-svooc/device/ufcs_session` reports disabled, idle, transition or active. The SuperVOOC online field counts only the native pump session.
3. Compare a known UFCS charger with a plain 5 V source, QC and PD. Record the cable, negotiated protocol, USB voltage and current, signed pack current and [thermal snapshots](power.md). Verify the first transition to 9 V under supervision. Disconnect if voltage, temperatures or current cannot be confirmed.
4. Verify Standard, pause, threshold hold, cable removal, reconnect and suspend exit. Check the UFCS attribute separately because the ordinary pause command waits for SuperVOOC only. Ensure the route returns to idle and input drops before trying a different adapter. Repeat with the option omitted to restore native policy. Hardware acceptance remains pending.
