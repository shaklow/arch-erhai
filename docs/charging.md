# OPD2413 charging

The default [linux-erhai](kernel-series.md) uses the former testing series' Ubuntu fast charging with Denial PLC. The device owner tested this configuration. The fallback linux-erhai-lts retains Denial's original charging drivers. Keep each kernel paired with its own DTB and modules.

Use the default only on the C.34 QBG board. Do not use this charging stack on a pack-gauge board. Check [project and gauge variants](erhai-variants.md) before upgrading.

## Battery discovery at boot

Starting with `linux-erhai 1:7.3.7-9`, the [last staging patch](../charging/service-ready.patch) restores Perpetua's initial service wait in Ubuntu's replacement qcom_battmgr. LTS uses Perpetua directly. A shared 15-second deadline starts after GLINK client registration. Battery, AC, USB and wireless property reads can wait until the first service announcement. Probe reads return immediately, teardown wakes waiters and later firmware restarts do not restart the timer. No voltage polling or UPower restart service is installed.

For a cold-boot check, leave UPower running without restarting it. Compare the first charger service notification with UPower warnings, then inspect the internal battery.

```sh
uname -r
sudo journalctl -b -o short-monotonic --no-pager -g 'charger_pd|assuming 10V|without usb_type|qcom_battmgr'
upower -d
```

Look for nonzero energy-full and valid voltage on qcom-battmgr-bat. A fully charged or idle battery may report zero energy-rate. Repeat with and without a charger. If energy-full remains zero after the service announcement, capture the boot log and the battery sysfs values before restarting UPower. A service announcement alone cannot guarantee valid gauge data.

## Historical builds

The [plc6 build](https://github.com/shaklow/arch-erhai/actions/runs/49453959105) rebases plc5 onto Perpetua f5ece4d2. It retains the [plc4 charging code](https://github.com/shaklow/arch-erhai/tree/charging-test-plc4-f1025ea/charging) and includes [Iris decode-order support](video.md). Its new release suffix keeps the modules separate. The [native UFCS experiment](https://github.com/shaklow/arch-erhai/tree/charging-test-ufcs3-1e71910/charging) remains available for comparison. Its `sc8547_svooc.ufcs_buck` option does not apply to plc6.

## Implementation

- [Perpetua](https://github.com/denialwm/linux-perpetua/tree/6aadb3824a35efd1964d60d941b2f5b6ea5fe9c0) supplies Linux 7.3.10, the PMIC GLINK transport, WCD939x USB switch and pen charging. The build disables both Perpetua SC8547 drivers. The Ubuntu GLINK wake filter API is unavailable here, so cable wake requires independent testing.
- [Ubuntu's power supply stack](https://github.com/yzddmr6/linux-sm8750/tree/e87020348141086978e542fcd9661fbf4359e82a/drivers/power/supply) supplies the battery manager, SC8547A dual pump driver, SUPERVOOC curves, UFCS, PPS, fixed PD and QC arbitration. Each of the 39 imported files is verified against [its Git blob ID](../charging/ubuntu.files). The UFCS driver retains its unauthenticated current limit for applicable adapters when private authentication data is absent. No keys are included. Protocol support does not establish negotiated wattage.
- The [integration patch](../charging/ubuntu-plc.patch) uses Perpetua's DPDM mux. By default any nonzero cooling request pauses charging. See the optional graded test below. The connector sensors, firmware gate, cell curves, voltage, full-charge and watchdog exits remain in force. The candidate uses Ubuntu threshold handling with the Arch 20–100% end range. The plc6 candidate retains a supervised low-battery override for pause and PLC. Avoid unattended discharge while holding.
- [PLC feedback](../charging/erhai_plc.h) adapts [Denial's controller](https://github.com/denialwm/linux-perpetua/commit/eef287c3636) to Ubuntu's 100 mA request units. It targets +100 mA at the pack with a ±200 mA dead band, updates at most once per second and stays within 1–3.5 A on the adapter side. The stock request ceiling always wins. A ceiling below 1 A or reaching the configured end threshold exits PLC. At minimum current the battery may still gain charge.

## Build and check

Use the [native build dependencies](perpetua.md) and a Linux checkout containing the pinned Perpetua commit. Use an empty output directory outside the checkout. Staging downloads source over HTTPS and changes only a disposable worktree.

```sh
for test in plc thermal floor; do
    gcc -Wall -Wextra -Werror "charging/test-$test.c" -o "/tmp/test-$test" || exit 1
    "/tmp/test-$test" || exit 1
done
python3 -m unittest discover -s tests
bash charging/build.sh /path/to/linux-perpetua /path/to/output
```

The [isolated workflow](../.github/workflows/charging-candidate.yml) can run from a `charging-test-*` tag on the integration commit. The resulting `charging-candidate.tar.zst` contains Image, DTB, config and matching modules for `7.3.10-perpetua-erhai-1`. It requires a matching initramfs. It does not publish packages, modify an ESP or install a boot entry.

The [native plc2 build](https://github.com/shaklow/arch-erhai/actions/runs/49089204079) passed on 2026-12-13 after importing the IIO_CONSUMER namespace for SC8547A. The test archive is separate from the signed Perpetua packages. Runtime charging behaviour still requires supervised device tests.

## Low-battery recovery in plc6

The [floor patch](../charging/floor.patch) follows [Denial’s default thresholds](https://github.com/denialwm/linux-perpetua/blob/3f760a0959937f11f4a8e52587633eee51fa2f71/drivers/power/supply/qcom_battmgr.c#L947-L973). During a pause or PLC request, a valid charge reading below 15% latches recovery until the reading reaches 20%. A first sample of 15–19% leaves the hold in place. Releasing the hold clears the latch on the next policy pass. The latch lives in RAM. The saved user request stays unchanged.

Only the normal buck controller may resume charging. The driver first withdraws PLC and requests release of the pump and fixed-voltage routes. It requires an online source, 4.5–5.5 V input, connector clearance and a valid charge reading. A cooling vote, OTG, suspend preparation, charge timeout, pending end-of-charge handoff or failed contract release blocks permission. A failed battery read preserves the latch but withdraws permission. The worker checks the conditions again each pass. The normal cell, temperature and current checks still apply.

In `erhai-charge` and [power snapshots](power.md), read `floor_low` as the latch, `floor_valid` as a valid sample for a hold and `floor_recovery` as policy permission. Check `buck_enable`, `buck_error` and signed pack current separately. A blocked or weak input can still let the battery discharge. Active recovery vetoes suspend. The freezable worker cannot promise a threshold wake while the tablet is already asleep. Recheck after resume. At 20% the hold resumes. To restart PLC, establish a new SuperVOOC session in auto mode first.

## Controls and hardware acceptance

Use `erhai-overrides 1-3` or later. The command `erhai-charge` reports the requested mode and the kernel's USB charge_contract. Settings are restored after reboot. A request readback alone cannot verify actual current.

1. Verify the board and gauge, preserve a known bootable fallback and check temperature sensors before attaching a charger. Start with `sudo erhai-charge standard` to exclude pump protocols. Verify normal USB, headset, OTG, pen, thermal response and suspend/resume.
2. Select `sudo erhai-charge auto` and record the contract and battery current for each compatible source. Verify return to ordinary charging after disconnects and failed negotiations.
3. Only during an established SUPERVOOC session, select `sudo erhai-charge plc`. Check `plc_active=1`, both pump legs, signed pack current, temperature and SOC under varying load. A paused request on PPS, UFCS, another source or a fresh attachment stays on ordinary input. To re-enter PLC, return to auto and wait for serial delivery before requesting PLC again.
4. Use `sudo erhai-charge pause` to exit pump charging and request firmware inhibit. Test unplug, replug, reboot, the end threshold, and recovery after a failed route change. Reset with `sudo erhai-charge auto` and `sudo erhai-charge limit 100`. Log evidence in the [hardware matrix](hardware-matrix.md).

### Adapter and transition checks

- For an OPPO 100 W adapter use the matching cable. Record the port, `protocol`, `state`, both pump currents and battery power. Confirm delivery before requesting PLC. Adapter rating alone cannot predict the negotiated power.
- Test the UFCS adapter separately in auto mode. Record whether `protocol=ufcs` is sustained or the source falls back to PPS, fixed PD or ordinary input. PLC must remain inactive on UFCS and PPS. The [adapter authentication path](https://github.com/yzddmr6/linux-sm8750/blob/e87020348141086978e542fcd9661fbf4359e82a/drivers/power/supply/sc8547a.c#L3622-L3647) caps applicable unverified sources at 4 A. Other limits still apply.
- Observe normal threshold crossings under supervision. Verify that the fast route exits before recovery, and that `plc_active` and `floor_recovery` never read 1 together. Compare recovery, unplug and reconnect, a charger swap, and a separate suspend/resume test at a safe charge level. Never force a deep discharge, sensor fault or thermal trip. Stop if readings disappear, temperatures rise unexpectedly or charge continues despite a stop request.

## Optional graded cooling test

Keep the default pause policy until supervised tests are possible. The default fast-charging kernel accepts the load-time option `qcom_battmgr.graded_cooling=1`. Check `graded=1` in `charge_contract` to confirm the module received it. Remove the option and reboot to restore defaults.

The [cooling patch](../charging/cooling.patch) uses the Erhai board thermistor through the kernel cooling device. Trips at 42, 44, 46, 48, 50 and 52 °C map to states 1–6 with battery current ceilings of 3.9, 3.4, 2.9, 2.4, 1.9 and 1.4 A. State 7 (54 °C) stops charging. The thermal governor controls transitions with hysteresis. Cell policy, the saved limit and firmware maximum can lower each ceiling further.

A cooling vote requests release of fast charging and PLC. Only normal buck charging can resume after source checks including 4.5–5.5 V VBUS and a positive FCC readback within the ceiling. The worker checks subsequent battery samples against the previous readback. A failed FCC check or buck supervision error requests output disable and latches `thermal_fault=1` until state zero. Lost communication can prevent a disable command reaching firmware. Readback cannot prove physical enforcement.

Record [power snapshots](power.md), VBUS and signed battery current at baseline, under ordinary load, after a cable change and on recovery. Verify user hold and end thresholds still win. Stop if current exceeds the cap, a pump remains active, or telemetry fails. Never force thermal trips or bypass protections. Keep the production kernel available.
