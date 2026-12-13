// SPDX-License-Identifier: GPL-2.0-only
// Host substitutes for the codec and power interfaces used by measurement.h.
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
typedef uint32_t u32;
typedef int32_t s32;
typedef int16_t s16;
typedef uint16_t u16;
#define BIT(n) (1U << (n))
#define GENMASK(h, l) (((1U << ((h) + 1)) - 1) & ~((1U << (l)) - 1))
#define __ffs __builtin_ctz
#define dev_dbg(...)
#define dev_warn_ratelimited(...)
#define usleep_range(...)
#define mdelay(...)
struct wcd939x_priv {
    void *regmap, *txdev, *wcd_mbhc;
    struct {
        bool hphl_swh;
    } mbhc_cfg;
};
struct snd_soc_component {
    struct wcd939x_priv *dev;
};
#define dev_get_drvdata(x) (x)
static int refs, reads, fault, pm, classification, fields[256], sample;
static int pm_runtime_resume_and_get(void *dev) {
    if (!pm)
        refs++;
    return pm;
}
static void pm_runtime_put_autosuspend(void *dev) {
    assert(refs == 1);
    refs--;
}
#define snd_soc_component_write_field(c, r, field, v) (fields[field] = (v))
#define snd_soc_component_read_field(c, r, field) (fields[field])
#define snd_soc_component_update_bits(...)
#define snd_soc_component_write(...)
#define snd_soc_component_read(c, r) 0
#define wcd_mbhc_set_hph_type(m, t) (classification++)

#include "fields.h"

static int regmap_read(void *map, unsigned int reg, unsigned int *v) {
    assert(refs == 1 || pm == -EACCES);
    ++reads;
    assert(reads <= 13);
    if (reads == fault)
        return -EIO;
    if (reads == 1) {
        *v = 0;
        return 0;
    }
    int phase = (reads - 2) % 4;
    if (phase == 0 || phase == 3)
        assert(reg == WCD939X_ANA_MBHC_RESULT_2);
    else
        assert(reg == WCD939X_ANA_MBHC_RESULT_1);
    *v = phase == 0 ? sample >> 8 : phase == 1 ? sample & 255 : 0;
    return 0;
}

#include "measurement.h"

int main(void) {
    struct wcd939x_priv device = {0};
    struct snd_soc_component c = {&device};
    // 32 ohms, each of 13 read failures, resume failure, disabled PM with
    // an unreadable register, and an open circuit on both channels.
    for (int i = 0; i <= 16; i++) {
        pm = i == 14 ? -EIO : i == 15 ? -EACCES : 0;
        sample = i == 16 ? 0x8001 : 0x8660;
        fault = i == 15 ? 1 : i;
        reads = classification = 0;
        fields[WCD939X_EN_EN_SURGE_PROTECTION_HPHR] = 1;
        fields[WCD939X_EN_EN_SURGE_PROTECTION_HPHL] = 1;
        fields[WCD939X_MBHC_ELECT_FSM_EN] = 1;
        u32 l = 99, r = 99;
        wcd939x_wcd_mbhc_calc_impedance(&c, &l, &r);
        assert(refs == 0);
        assert(fields[WCD939X_EN_EN_SURGE_PROTECTION_HPHR]);
        assert(fields[WCD939X_EN_EN_SURGE_PROTECTION_HPHL]);
        assert(fields[WCD939X_MBHC_ELECT_FSM_EN]);
        assert(!fields[WCD939X_MBHC_ZDET_ZDET_CHG_EN]);
        assert(!fields[WCD939X_MBHC_ZDET_ZDET_L_MEAS_EN]);
        assert(!fields[WCD939X_MBHC_ZDET_ZDET_R_MEAS_EN]);
        assert(!fields[WCD939X_R_ATEST_HPH_GND_OVR]);
        assert(!fields[WCD939X_PA_CTL2_HPHPA_GND_R]);
        if (i == 0)
            assert(l == 32 && r == 32 && reads == 13 && classification == 1);
        else if (i == 16)
            assert(l == WCD939X_ZDET_FLOATING_IMPEDANCE && l == r && reads == 9);
        else {
            assert(!l && !r && !classification);
            assert(reads == (i == 14 ? 0 : fault));
        }
    }
    puts("17 impedance cases passed");
}
