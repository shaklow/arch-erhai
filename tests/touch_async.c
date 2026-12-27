/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

/* Minimal Nt36536Protocol.h + TouchSpiTiming.h host mock so ErhaiTouchAsync.h
 * is tested standalone without requiring an upstream checkout. */
#define NT36536_SETTLE_MS       500u
#define NT36536_HOST_COMMAND    0x130950u
#define NT36536_RESET_STATE     0x130960u
#define NT36536_FIRMWARE_INFO   0x130978u
#define NT36536_BOOTLOADER      0x1fb43eu
#define NT36536_AUTO_COPY       0x1fc825u
#define NT36536_INFO_BYTES      38u

enum touch_spi_pin { TOUCH_SPI_MISO, TOUCH_SPI_MOSI, TOUCH_SPI_CLK, TOUCH_SPI_CS };

struct touch_spi_levels {
    unsigned high, low, mismatched;
};

struct nt36536_trim {
    uint8_t id[6];
    uint8_t address_rx, dummy_rx;
};

struct nt36536_reply {
    uint8_t  bytes[NT36536_INFO_BYTES];
    unsigned length;
};

struct touch_spi {
    /* Fault injection / chip simulation state */
    uint8_t  trim_id[6];
    uint8_t  cascade_reg;
    unsigned auto_copy_busy_polls;
    unsigned boot_state_busy_polls;
    uint8_t  fw_ver;
    uint8_t  fw_ver_bar;
    uint8_t  wide_flag;

    /* Exchange / transaction tracking */
    unsigned exchange_idx;
    unsigned bootloader_resets;
    unsigned write_blocks;
    uint32_t total_fw_bytes;
    uint32_t fw_checksum;
    unsigned crc_regs_written;
    int      auto_copy_armed;
    int      boot_ready_issued;
    unsigned ms_per_write_block;
};

static uint64_t g_now_ms = 1000;

static uint64_t fake_now_ms(void)
{
    return g_now_ms;
}

static inline int nt36536_reset_complete(uint8_t state)
{
    return state >= 0xa0 && state <= 0xaf;
}

static inline void touch_spi_sample(struct touch_spi *spi, struct touch_spi_levels *levels, unsigned expected)
{
    (void)spi;
    levels->high |= expected;
}

static inline void touch_spi_begin(struct touch_spi *spi)
{
    spi->exchange_idx = 0;
}

static inline void touch_spi_end(struct touch_spi *spi)
{
    (void)spi;
}

static inline uint8_t touch_spi_exchange_byte(struct touch_spi *spi, uint8_t tx, struct touch_spi_levels *levels)
{
    (void)tx;
    (void)levels;
    unsigned idx = spi->exchange_idx++;
    if (idx < 2) {
        return 0;
    }
    return spi->trim_id[idx - 2];
}

static inline void nt36536_write(struct touch_spi *spi, uint32_t address, const uint8_t *data, unsigned size)
{
    if (address == 0x1fb104u && size == 6u) {
        return;
    }
    if (address == NT36536_BOOTLOADER && size == 1u && data[0] == 0x69u) {
        spi->bootloader_resets++;
        return;
    }
    if ((address >= 0x1fcc30u && address < 0x1fcc50u) && (size == 3u || size == 4u)) {
        spi->crc_regs_written++;
        return;
    }
    if (address == NT36536_AUTO_COPY && size == 1u && data[0] == 0x56u) {
        spi->auto_copy_armed = 1;
        return;
    }
    if (address == 0x1fb50du && size == 1u && data[0] == 1u) {
        spi->boot_ready_issued = 1;
        return;
    }
    if (address == NT36536_RESET_STATE || address == NT36536_HOST_COMMAND) {
        return;
    }
    /* Firmware SRAM write */
    assert(size > 0 && size <= 1024u);
    spi->write_blocks++;
    spi->total_fw_bytes += size;
    for (unsigned i = 0; i < size; ++i) {
        spi->fw_checksum = spi->fw_checksum * 31u + data[i] + (address + i);
    }
    g_now_ms += spi->ms_per_write_block;
}

static inline void nt36536_write_word(struct touch_spi *spi, uint32_t address, uint32_t value, unsigned size)
{
    uint8_t data[4];
    for (unsigned i = 0; i < size; ++i) {
        data[i] = (uint8_t)(value >> (8u * i));
    }
    nt36536_write(spi, address, data, size);
}

static inline void nt36536_read(struct touch_spi *spi, uint32_t address, uint8_t *data, unsigned size)
{
    if (address == 0x1fb12cu && size == 1u) {
        data[0] = spi->cascade_reg;
        return;
    }
    if (address == NT36536_AUTO_COPY && size == 1u) {
        if (spi->auto_copy_busy_polls > 0) {
            spi->auto_copy_busy_polls--;
            data[0] = 0x56u;
        } else {
            data[0] = 0x00u;
        }
        return;
    }
    if (address == NT36536_RESET_STATE && size == 1u) {
        if (spi->boot_state_busy_polls > 0) {
            spi->boot_state_busy_polls--;
            data[0] = 0x00u;
        } else {
            data[0] = 0xa1u;
        }
        return;
    }
    if (address == NT36536_FIRMWARE_INFO && size == NT36536_INFO_BYTES) {
        memset(data, 0, size);
        data[0]  = spi->fw_ver;
        data[1]  = spi->fw_ver_bar;
        data[12] = spi->wide_flag;
        return;
    }
    assert(0 && "unexpected nt36536_read address");
}

#include "../firmware/ErhaiTouchAsync.h"

static uint8_t g_image[258048];

static void init_image(void)
{
    for (unsigned i = 0; i < sizeof(g_image); ++i) {
        g_image[i] = (uint8_t)((i * 73u + 19u) & 0xffu);
    }
}

static void init_good_spi(struct touch_spi *spi)
{
    memset(spi, 0, sizeof(*spi));
    spi->trim_id[0]            = 0x15u;
    spi->trim_id[1]            = 0x0eu;
    spi->trim_id[2]            = 0x42u; /* unmasked byte */
    spi->trim_id[3]            = 0x23u;
    spi->trim_id[4]            = 0x65u;
    spi->trim_id[5]            = 0x03u;
    spi->cascade_reg           = 0x00u;
    spi->auto_copy_busy_polls  = 3u;
    spi->boot_state_busy_polls = 2u;
    spi->fw_ver                = 0x35u;
    spi->fw_ver_bar            = (uint8_t)(255u - 0x35u);
    spi->wide_flag             = 0xf1u;
    spi->ms_per_write_block    = 2u;
}

static void test_normal_chunked_startup(void)
{
    struct touch_spi         spi;
    struct erhai_touch_async st;
    init_good_spi(&spi);
    erhai_touch_async_reset(&st);
    g_now_ms = 1000;

    /* First call only arms settle timer without touching SPI */
    assert(erhai_touch_async_step(&st, &spi, g_image, fake_now_ms, 12u, 8u) == ERHAI_TOUCH_ASYNC_BUSY);
    assert(st.phase == ERHAI_TOUCH_ASYNC_SETTLE);
    assert(spi.bootloader_resets == 0);
    assert(spi.write_blocks == 0);

    /* Calling repeatedly before 500 ms stays in SETTLE with zero SPI work */
    g_now_ms += 499;
    assert(erhai_touch_async_step(&st, &spi, g_image, fake_now_ms, 12u, 8u) == ERHAI_TOUCH_ASYNC_BUSY);
    assert(st.phase == ERHAI_TOUCH_ASYNC_SETTLE);
    assert(spi.bootloader_resets == 0);

    /* At 500 ms, sends first bootloader reset and transitions to TRIM_WAIT */
    g_now_ms += 1;
    assert(erhai_touch_async_step(&st, &spi, g_image, fake_now_ms, 12u, 8u) == ERHAI_TOUCH_ASYNC_BUSY);
    assert(st.phase == ERHAI_TOUCH_ASYNC_TRIM_WAIT);
    assert(spi.bootloader_resets == 1);

    /* Drive to completion in 5 ms ticks and verify each LOAD_WRITE step respects budget */
    unsigned load_steps = 0;
    unsigned max_blocks_in_step = 0;
    enum erhai_touch_async_rc rc = ERHAI_TOUCH_ASYNC_BUSY;
    for (unsigned iter = 0; iter < 500 && rc == ERHAI_TOUCH_ASYNC_BUSY; ++iter) {
        g_now_ms += 5;
        unsigned before_blocks = spi.write_blocks;
        rc = erhai_touch_async_step(&st, &spi, g_image, fake_now_ms, 12u, 8u);
        unsigned delta = spi.write_blocks - before_blocks;
        if (delta > 0) {
            load_steps++;
            if (delta > max_blocks_in_step) {
                max_blocks_in_step = delta;
            }
        }
    }

    assert(rc == ERHAI_TOUCH_ASYNC_OK);
    assert(st.phase == ERHAI_TOUCH_ASYNC_READY);
    assert(st.failed == 0);
    assert(spi.bootloader_resets == 2);
    assert(spi.crc_regs_written == 6);
    assert(spi.auto_copy_armed == 1);
    assert(spi.boot_ready_issued == 1);
    /* 0x1fe44 + 0x159f8 + 0x100 + 0x100 = 219708 bytes across 217 blocks */
    assert(spi.total_fw_bytes == (0x1fe44u + 0x159f8u + 0x100u + 0x100u));
    assert(spi.write_blocks == 217u);
    /* With 2 ms/block and 12 ms budget, each step writes 6 blocks (<= 8) */
    assert(max_blocks_in_step <= 6u);
    assert(load_steps >= 30u);
    assert(st.reply.length == NT36536_INFO_BYTES);
    assert(st.reply.bytes[0] == 0x35u && st.reply.bytes[12] == 0xf1u);

    /* Subsequent call stays READY immediately */
    assert(erhai_touch_async_step(&st, &spi, g_image, fake_now_ms, 12u, 8u) == ERHAI_TOUCH_ASYNC_OK);
}

static void test_abort_and_restart(void)
{
    struct touch_spi         spi;
    struct erhai_touch_async st;
    init_good_spi(&spi);
    erhai_touch_async_reset(&st);
    g_now_ms = 2000;

    /* Advance halfway into LOAD_WRITE, then abort as if user hit Power early */
    assert(erhai_touch_async_step(&st, &spi, g_image, fake_now_ms, 12u, 8u) == ERHAI_TOUCH_ASYNC_BUSY);
    g_now_ms += 500;
    for (unsigned i = 0; i < 10; ++i) {
        g_now_ms += 5;
        assert(erhai_touch_async_step(&st, &spi, g_image, fake_now_ms, 12u, 8u) == ERHAI_TOUCH_ASYNC_BUSY);
    }
    assert(st.phase == ERHAI_TOUCH_ASYNC_LOAD_WRITE);
    assert(spi.write_blocks > 0 && spi.write_blocks < 217u);

    /* Simulate ErhaiTouchRelease() resetting state on early abort */
    erhai_touch_async_reset(&st);
    init_good_spi(&spi);
    assert(st.phase == ERHAI_TOUCH_ASYNC_IDLE);

    enum erhai_touch_async_rc rc = ERHAI_TOUCH_ASYNC_BUSY;
    for (unsigned i = 0; i < 600 && rc == ERHAI_TOUCH_ASYNC_BUSY; ++i) {
        rc = erhai_touch_async_step(&st, &spi, g_image, fake_now_ms, 12u, 8u);
        g_now_ms += 5;
    }
    assert(rc == ERHAI_TOUCH_ASYNC_OK);
    assert(spi.write_blocks == 217u);
}

static void test_failure_paths(void)
{
    struct touch_spi         spi;
    struct erhai_touch_async st;
    enum erhai_touch_async_rc rc;

    /* 1. Trim mismatch */
    init_good_spi(&spi);
    spi.trim_id[0] = 0x00u;
    erhai_touch_async_reset(&st);
    g_now_ms = 100;
    rc = ERHAI_TOUCH_ASYNC_BUSY;
    for (unsigned i = 0; i < 200 && rc == ERHAI_TOUCH_ASYNC_BUSY; ++i) {
        rc = erhai_touch_async_step(&st, &spi, g_image, fake_now_ms, 12u, 8u);
        g_now_ms += 5;
    }
    assert(rc == ERHAI_TOUCH_ASYNC_ERR);
    assert(strcmp(st.failed, "trim") == 0);

    /* 2. Cascade failure */
    init_good_spi(&spi);
    spi.cascade_reg = 0x01u;
    erhai_touch_async_reset(&st);
    g_now_ms = 100;
    rc = ERHAI_TOUCH_ASYNC_BUSY;
    for (unsigned i = 0; i < 200 && rc == ERHAI_TOUCH_ASYNC_BUSY; ++i) {
        rc = erhai_touch_async_step(&st, &spi, g_image, fake_now_ms, 12u, 8u);
        g_now_ms += 5;
    }
    assert(rc == ERHAI_TOUCH_ASYNC_ERR);
    assert(strcmp(st.failed, "cascade") == 0);

    /* 3. SRAM copy timeout */
    init_good_spi(&spi);
    spi.auto_copy_busy_polls = 1000u;
    erhai_touch_async_reset(&st);
    g_now_ms = 100;
    rc = ERHAI_TOUCH_ASYNC_BUSY;
    for (unsigned i = 0; i < 600 && rc == ERHAI_TOUCH_ASYNC_BUSY; ++i) {
        rc = erhai_touch_async_step(&st, &spi, g_image, fake_now_ms, 12u, 8u);
        g_now_ms += 5;
    }
    assert(rc == ERHAI_TOUCH_ASYNC_ERR);
    assert(strcmp(st.failed, "SRAM copy") == 0);

    /* 4. Boot state timeout */
    init_good_spi(&spi);
    spi.boot_state_busy_polls = 1000u;
    erhai_touch_async_reset(&st);
    g_now_ms = 100;
    rc = ERHAI_TOUCH_ASYNC_BUSY;
    for (unsigned i = 0; i < 600 && rc == ERHAI_TOUCH_ASYNC_BUSY; ++i) {
        rc = erhai_touch_async_step(&st, &spi, g_image, fake_now_ms, 12u, 8u);
        g_now_ms += 5;
    }
    assert(rc == ERHAI_TOUCH_ASYNC_ERR);
    assert(strcmp(st.failed, "boot state") == 0);

    /* 5. Firmware info complement mismatch */
    init_good_spi(&spi);
    spi.fw_ver_bar = 0x00u;
    erhai_touch_async_reset(&st);
    g_now_ms = 100;
    rc = ERHAI_TOUCH_ASYNC_BUSY;
    for (unsigned i = 0; i < 600 && rc == ERHAI_TOUCH_ASYNC_BUSY; ++i) {
        rc = erhai_touch_async_step(&st, &spi, g_image, fake_now_ms, 12u, 8u);
        g_now_ms += 5;
    }
    assert(rc == ERHAI_TOUCH_ASYNC_ERR);
    assert(strcmp(st.failed, "firmware info") == 0);
}

int main(void)
{
    init_image();
    test_normal_chunked_startup();
    test_abort_and_restart();
    test_failure_paths();
    printf("touch_async: all tests passed\n");
    return 0;
}
