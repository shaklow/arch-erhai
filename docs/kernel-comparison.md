# Kernel comparison

This comparison records the original Ubuntu and Omarchy candidates. The current [UniXNU kernel](kernel-7.4-rc2.md) uses the Ubuntu Erhai v1.0.2 shared source. The original Ubuntu tree includes the merge of Linux 7.2.15 at `738c13815c76`, whose stable parent is `497791a0a96b`. The Omarchy source-comparison tree starts immediately after Linux 7.3.4 at `7595a62d45ee`.

The final tree comparison excludes each stable base. For patch IDs, Ubuntu uses its first-parent series after Linux 7.2 and omits merges that import stable updates. Omarchy uses its first-parent commits after Linux 7.3.4. Both series include device reverts and packaging patches. Exact patch-ID matches detect identical normalized diffs. Rebases, squashes, adapted fixes and merge resolutions require manual comparison. The final path inventories account for cumulative differences.

| Series | First-parent non-merge commits | Exact matches | Manual review | Paths changed against stable |
| --- | ---: | ---: | ---: | ---: |
| [Ubuntu](kernel-audit/ubuntu-series.tsv) | 356 | 8 | 348 | 214 |
| [Omarchy](kernel-audit/omarchy-series.tsv) | 85 | 8 | 77 | 3,344 |

Seven matched patches cover WCN7860/ath12k, including initial hardware definitions, PCI pwrseq, QDSS behavior, RX buffer replenishment and recovery. The eighth is the TSENS system-suspend IRQ patch. The Omarchy series first imports a large vendor Wi-Fi tree and later binds WCN7860 to mainline ath12k. The final paths do not show which code runs. Keep the Ubuntu configuration until the firmware and driver pairing can be tested.

| Area | Classification and dependency |
| --- | --- |
| Board DTS and reserved memory | Conflicting bindings. Ubuntu's `qcom/sm8750-erhai.dtb` identifies OnePlus Pad 2 Pro and uses Ubuntu-specific firmware paths. Omarchy's `qcom/erhai.dtb` identifies OnePlus Pad 3 and has a distinct reserved-memory layout. Both advertise `oneplus,erhai`. Use each DTB with its source tree and firmware set. |
| Display, touch, pogo and lid | Different implementations and firmware paths. Ubuntu's selected tip `e69430234491` restricts the Novatek panel to the verified 120 Hz mode. Its cover switch comes from `12e2323da460`. Preserve its panel, input and GPIO changes together. Omarchy's display-sequencer series `191c922fca1b` and `c3f7cc5b1b1d` needs separate suspend validation. |
| UFS | Ubuntu's `dd59db496b9c` addresses a lock ordering problem between clock scaling and device commands. The DTS MCQ-window fix is `35087abeb63b`. Omarchy's `ab2cd8f` fast-aborts rejected queries and disables rejected timestamps. These fixes address different behaviors. Verify GCC configuration, root-device enumeration and sustained I/O before importing any separate Omarchy changes. |
| Iris | Ubuntu carries H.264/H.265 keyframe handling at `797b9711e8be` and drain fixes at `c39f6225662c`. Omarchy has separate AV1/VP9 capture and buffer-fence commits. Keep the selected kernel driver and its matching firmware and VA-API backend. |
| FastRPC | The Omarchy 7.3.4 tree explicitly uses upstream 7.3.4 PCI/FastRPC code at `39af109cecfa`. Validate API/firmware compatibility before replacing Ubuntu's downstream copies. Do the same for remoteproc, charging and DSP differences. |
| Boot | Omarchy `81a118864769` changes UKI naming on its newer source line. The 4.5.0 binary package rebuilds a versioned UKI under `/boot` using the Omarchy DTB. The ESP holds rEFInd and filesystem drivers. Use an independent build directory and explicit root PARTUUID for the Ubuntu candidate, and compare both boot paths with their own DTBs. |

The generated reports mark 425 entries for manual review. Comparing the zero-context patches identified two more pairs with identical changed lines and different surrounding context.

| Ubuntu | Omarchy | Result |
| --- | --- | --- |
| `8c4a79d49e9a` | `c0b9c521c69a` | The WCN7860 power sequencer adds the same regulator list and initial 50 ms power-up delay. Omarchy later increased its final delay to 100 ms in `8502547d`. Keep the original timing until the boards can be compared. |
| `d230717a8a2f` | `e786ad46fac5` | The ath12k QDSS download changes are identical across the three affected files. |

These four records leave 421 entries to classify. A different patch hash alone does not establish that a fix is absent.

## Reproduce

Fetch the source histories into one comparison repository. Include the locked bases, using full commit ancestry when shallow boundaries hide a base. Partial clone filters can reduce transfer and let Git fetch blobs on demand.

```sh
git init build/kernel-audit
git -C build/kernel-audit fetch --no-tags --filter=blob:none --depth=385 \
  https://github.com/yzddmr6/linux-sm8750-erhai.git \
  e69430234491e2a02e6898cedbf02c57f296fbd1:refs/heads/ubuntu
git -C build/kernel-audit fetch --no-tags --filter=blob:none --depth=90 \
  https://github.com/TheMojoMan/oneplus-erhai-linux.git \
  2ed689f10eecdd5f6c8b4247e113213e75f80053:refs/heads/omarchy
scripts/audit-kernel.py build/kernel-audit build/audit
```
