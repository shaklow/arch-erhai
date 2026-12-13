# OPD2413 charging candidate

This is a separate kernel build for the C.34 QBG board. The normal UniXNU kernel and its package workflow still use the original Denial charging drivers. Never mix the candidate DTB or modules with that kernel. Do not use the candidate on a pack-gauge board. Check [project and gauge variants](erhai-variants.md) first.

## Implementation

- [Perpetua](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8) supplies Linux 7.3.7, the PMIC GLINK transport, WCD939x USB switch and pen charging. The build disables both Perpetua SC8547 drivers. The Ubuntu GLINK wake filter API is unavailable here, so cable wake requires independent testing.
- [Ubuntu's power supply stack](https://github.com/yzddmr6/linux-sm8750/tree/e87020348141086978e542fcd9661fbf4359e82a/drivers/power/supply) supplies the battery manager, SC8547A dual pump driver, SUPERVOOC curves, UFCS, PPS, fixed PD and QC arbitration. Each of the 39 imported files is verified against [its Git blob ID](../charging/ubuntu.files). The UFCS driver retains its unauthenticated current limit for applicable adapters when private authentication data is absent. No keys are included. Protocol support does not establish negotiated wattage.
- The [integration patch](../charging/ubuntu-plc.patch) uses Perpetua's DPDM mux. By default any nonzero cooling request pauses charging. See the optional graded test below. The connector sensors, firmware gate, cell curves, voltage, full-charge and watchdog exits remain in force. The candidate uses Ubuntu threshold handling with the Arch 20–100% end range. The original Denial low-SOC charge override is absent. Avoid unattended discharge while holding.
- [PLC feedback](../charging/erhai_plc.h) adapts [Denial's controller](https://github.com/denialwm/linux-perpetua/commit/eef287c3636) to Ubuntu's 100 mA request units. It targets +100 mA at the pack with a ±200 mA dead band, updates at most once per second and stays within 1–3.5 A on the adapter side. The stock request ceiling always wins. A ceiling below 1 A or reaching the configured end threshold exits PLC. At minimum current the battery may still gain charge.

## Build and check

Use the [native build dependencies](perpetua.md) and a Linux checkout containing the pinned Perpetua commit. Use an empty output directory outside the checkout. Staging downloads source over HTTPS and changes only a disposable worktree.

```sh
gcc -Wall -Werror charging/test-plc.c -o /tmp/test-plc
/tmp/test-plc
python3 -m unittest discover -s tests
bash charging/build.sh /path/to/linux-perpetua /path/to/output
```

The [isolated workflow](../.github/workflows/charging-candidate.yml) can run from a `charging-test-*` tag on the integration commit. The resulting `charging-candidate.tar.zst` contains Image, DTB, config and matching modules for `7.3.7-perpetua-erhai-plc2`. It requires a matching initramfs. It does not publish packages, modify an ESP or install a boot entry.

The [native plc2 build](https://github.com/shaklow/arch-erhai/actions/runs/49089204079) passed on 2026-12-13 after importing the IIO_CONSUMER namespace for SC8547A. The test archive is separate from the signed Perpetua packages. Runtime charging behaviour still requires supervised device tests.

## Controls and hardware acceptance

Use `erhai-overrides 1-3` or later. The command `erhai-charge` reports the requested mode and the kernel's USB charge_contract. Settings are restored after reboot. A request readback alone cannot verify actual current.

1. Verify the board and gauge, preserve a known bootable fallback and check temperature sensors before attaching a charger. Start with `sudo erhai-charge standard` to exclude pump protocols. Verify normal USB, headset, OTG, pen, thermal response and suspend/resume.
2. Select `sudo erhai-charge auto` and record the contract and battery current for each compatible source. Verify return to ordinary charging after disconnects and failed negotiations.
3. Only during an established SUPERVOOC session, select `sudo erhai-charge plc`. Check `plc_active=1`, both pump legs, signed pack current, temperature and SOC under varying load. A paused request on PPS, UFCS, another source or a fresh attachment stays on ordinary input. To re-enter PLC, return to auto and wait for serial delivery before requesting PLC again.
4. Use `sudo erhai-charge pause` to exit pump charging and request firmware inhibit. Test unplug, replug, reboot, the end threshold, and recovery after a failed route change. Reset with `sudo erhai-charge auto` and `sudo erhai-charge limit 100`. Log evidence in the [hardware matrix](hardware-matrix.md).

## Optional graded cooling test

Keep the default pause policy until supervised tests are possible. Only the isolated plc2 build accepts the load-time option `qcom_battmgr.graded_cooling=1`. Check `graded=1` in `charge_contract` to confirm the module received it. Remove the option and reboot to restore defaults.

The [cooling patch](../charging/cooling.patch) uses the Erhai board thermistor through the kernel cooling device. Trips at 42, 44, 46, 48, 50 and 52 °C map to states 1–6 with battery current ceilings of 3.9, 3.4, 2.9, 2.4, 1.9 and 1.4 A. State 7 (54 °C) stops charging. The thermal governor controls transitions with hysteresis. Cell policy, the saved limit and firmware maximum can lower each ceiling further.

A cooling vote requests release of fast charging and PLC. Only normal buck charging can resume after source checks including 4.5–5.5 V VBUS and a positive FCC readback within the ceiling. The worker checks subsequent battery samples against the previous readback. A failed FCC check or buck supervision error requests output disable and latches `thermal_fault=1` until state zero. Lost communication can prevent a disable command reaching firmware. Readback cannot prove physical enforcement.

Record [power snapshots](power.md), VBUS and signed battery current at baseline, under ordinary load, after a cable change and on recovery. Verify user hold and end thresholds still win. Stop if current exceeds the cap, a pump remains active, or telemetry fails. Never force thermal trips or bypass protections. Keep the production kernel available.
