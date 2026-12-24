/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* Host unit tests for firmware/ErhaiSavedDefault.h. */
#include <assert.h>
#include <string.h>

#include "../firmware/ErhaiSavedDefault.h"

struct sim_nvram {
	erhai_saved_u8 slots[ERHAI_SAVED_SLOTS][ERHAI_SAVED_RECORD_BYTES];
	unsigned read_calls;
	unsigned write_calls;
	int fail_read_slot;
	int fail_write;
};

static int sim_read(void *ctx, unsigned slot, erhai_saved_u8 record[ERHAI_SAVED_RECORD_BYTES])
{
	struct sim_nvram *nv = (struct sim_nvram *)ctx;

	assert(slot < ERHAI_SAVED_SLOTS);
	nv->read_calls++;
	if (nv->fail_read_slot == (int)slot)
		return -1;
	memcpy(record, nv->slots[slot], ERHAI_SAVED_RECORD_BYTES);
	return 0;
}

static int sim_write(void *ctx, unsigned slot, const erhai_saved_u8 record[ERHAI_SAVED_RECORD_BYTES])
{
	struct sim_nvram *nv = (struct sim_nvram *)ctx;

	assert(slot < ERHAI_SAVED_SLOTS);
	nv->write_calls++;
	if (nv->fail_write)
		return -1;
	memcpy(nv->slots[slot], record, ERHAI_SAVED_RECORD_BYTES);
	return 0;
}

static struct erhai_saved_io sim_io(struct sim_nvram *nv)
{
	struct erhai_saved_io io = { sim_read, sim_write, nv };
	return io;
}

static void test_names_and_ids(void)
{
	assert(erhai_saved_id_from_name("android") == ERHAI_SAVED_TARGET_ANDROID);
	assert(erhai_saved_id_from_name("macos") == ERHAI_SAVED_TARGET_MACOS);
	assert(erhai_saved_id_from_name("linux") == ERHAI_SAVED_TARGET_LINUX);

	/* Non-OS and recovery entries must never become the saved default. */
	assert(erhai_saved_id_from_name("installer") == ERHAI_SAVED_TARGET_NONE);
	assert(erhai_saved_id_from_name("linux-fallback") == ERHAI_SAVED_TARGET_NONE);
	assert(erhai_saved_id_from_name("reset") == ERHAI_SAVED_TARGET_NONE);
	assert(erhai_saved_id_from_name("shutdown") == ERHAI_SAVED_TARGET_NONE);
	assert(erhai_saved_id_from_name("fastboot") == ERHAI_SAVED_TARGET_NONE);
	assert(erhai_saved_id_from_name("tools") == ERHAI_SAVED_TARGET_NONE);
	assert(erhai_saved_id_from_name("") == ERHAI_SAVED_TARGET_NONE);
	assert(erhai_saved_id_from_name(NULL) == ERHAI_SAVED_TARGET_NONE);

	assert(strcmp(erhai_saved_name_from_id(ERHAI_SAVED_TARGET_ANDROID), "android") == 0);
	assert(strcmp(erhai_saved_name_from_id(ERHAI_SAVED_TARGET_MACOS), "macos") == 0);
	assert(strcmp(erhai_saved_name_from_id(ERHAI_SAVED_TARGET_LINUX), "linux") == 0);
	assert(erhai_saved_name_from_id(ERHAI_SAVED_TARGET_NONE) == NULL);
	assert(erhai_saved_name_from_id(4u) == NULL);
}

static void test_nvram_rotation_and_idempotence(void)
{
	struct sim_nvram nv;
	struct erhai_saved_io io = sim_io(&nv);
	struct erhai_saved_state st;

	memset(&nv, 0, sizeof(nv));
	nv.fail_read_slot = -1;

	/* Fresh zeroed NVRAM has no saved selection. */
	erhai_saved_load(&io, &st);
	assert(st.slot == -1);
	assert(st.target == ERHAI_SAVED_TARGET_NONE);
	assert(st.sequence == 0u);
	assert(erhai_saved_read(&io) == ERHAI_SAVED_TARGET_NONE);

	/* First write lands in slot 0 with sequence 1. */
	assert(erhai_saved_write(&io, ERHAI_SAVED_TARGET_LINUX) == 0);
	assert(nv.write_calls == 1u);
	erhai_saved_load(&io, &st);
	assert(st.slot == 0);
	assert(st.target == ERHAI_SAVED_TARGET_LINUX);
	assert(st.sequence == 1u);

	/* Repeated boot of the same OS must not wear flash. */
	assert(erhai_saved_write(&io, ERHAI_SAVED_TARGET_LINUX) == 0);
	assert(nv.write_calls == 1u);

	/* Switching to macOS alternates to slot 1 with sequence 2. */
	assert(erhai_saved_write(&io, ERHAI_SAVED_TARGET_MACOS) == 0);
	assert(nv.write_calls == 2u);
	erhai_saved_load(&io, &st);
	assert(st.slot == 1);
	assert(st.target == ERHAI_SAVED_TARGET_MACOS);
	assert(st.sequence == 2u);

	/* Switching to Android alternates back to slot 0 with sequence 3. */
	assert(erhai_saved_write(&io, ERHAI_SAVED_TARGET_ANDROID) == 0);
	assert(nv.write_calls == 3u);
	erhai_saved_load(&io, &st);
	assert(st.slot == 0);
	assert(st.target == ERHAI_SAVED_TARGET_ANDROID);
	assert(st.sequence == 3u);

	/* Invalid targets are rejected without writing. */
	assert(erhai_saved_write(&io, ERHAI_SAVED_TARGET_NONE) == -1);
	assert(erhai_saved_write(&io, 4u) == -1);
	assert(nv.write_calls == 3u);
}

static void test_corruption_and_io_errors(void)
{
	struct sim_nvram nv;
	struct erhai_saved_io io = sim_io(&nv);
	struct erhai_saved_state st;
	erhai_saved_u8 rec[ERHAI_SAVED_RECORD_BYTES];
	erhai_saved_u8 target = 0u;
	erhai_saved_u32 seq = 0u;

	memset(&nv, 0, sizeof(nv));
	nv.fail_read_slot = -1;

	/* Slot 0 = linux (seq 1), slot 1 = macos (seq 2). */
	assert(erhai_saved_write(&io, ERHAI_SAVED_TARGET_LINUX) == 0);
	assert(erhai_saved_write(&io, ERHAI_SAVED_TARGET_MACOS) == 0);
	assert(erhai_saved_read(&io) == ERHAI_SAVED_TARGET_MACOS);

	/* Flip a bit in slot 1 (newer) -> must fall back to slot 0 (linux). */
	nv.slots[1][12] ^= 0x01u;
	assert(erhai_saved_read(&io) == ERHAI_SAVED_TARGET_LINUX);

	/* Restore slot 1, then simulate unreadable slot 1 -> falls back to slot 0. */
	nv.slots[1][12] ^= 0x01u;
	nv.fail_read_slot = 1;
	assert(erhai_saved_read(&io) == ERHAI_SAVED_TARGET_LINUX);
	nv.fail_read_slot = -1;

	/* Non-zero reserved byte even with recomputed CRC must be rejected. */
	erhai_saved_encode(ERHAI_SAVED_TARGET_MACOS, 9u, rec);
	rec[20] = 0x55u;
	erhai_saved_put32(rec + ERHAI_SAVED_RECORD_BODY,
			  erhai_saved_crc32(rec, ERHAI_SAVED_RECORD_BODY));
	assert(!erhai_saved_decode(rec, &target, &seq));

	/* Invalid target ID even with valid CRC must be rejected. */
	erhai_saved_encode(4u, 9u, rec);
	assert(!erhai_saved_decode(rec, &target, &seq));

	/* Corrupt both slots -> empty state. */
	nv.slots[0][0] ^= 0xFFu;
	nv.slots[1][0] ^= 0xFFu;
	assert(erhai_saved_read(&io) == ERHAI_SAVED_TARGET_NONE);

	/* Sequence wrap-around across 0xFFFFFFFF -> 0 -> 1. */
	erhai_saved_encode(ERHAI_SAVED_TARGET_LINUX, 0xFFFFFFFFu, nv.slots[0]);
	erhai_saved_encode(ERHAI_SAVED_TARGET_MACOS, 0u, nv.slots[1]);
	erhai_saved_load(&io, &st);
	assert(st.slot == 1 && st.target == ERHAI_SAVED_TARGET_MACOS && st.sequence == 0u);

	/* Write error must not mutate caller state. */
	nv.fail_write = 1;
	assert(erhai_saved_store(&io, &st, ERHAI_SAVED_TARGET_ANDROID) == -1);
	assert(st.slot == 1 && st.target == ERHAI_SAVED_TARGET_MACOS && st.sequence == 0u);
}

static void test_apply_default_and_oneshot_policy(void)
{
	const char *entries[] = { "macos", "linux", "linux-fallback", "android", "installer", "reset" };
	const char *no_macos[] = { "linux", "android", "installer", "reset" };
	erhai_saved_u8 skip;

	/* Empty saved default keeps unixnu.toml default. */
	assert(erhai_saved_apply_default(entries, 6u, 0u, ERHAI_SAVED_TARGET_NONE) == 0u);

	/* Saved top-level OS selects matching entry index. */
	assert(erhai_saved_apply_default(entries, 6u, 0u, ERHAI_SAVED_TARGET_LINUX) == 1u);
	assert(erhai_saved_apply_default(entries, 6u, 0u, ERHAI_SAVED_TARGET_ANDROID) == 3u);
	assert(erhai_saved_apply_default(entries, 6u, 1u, ERHAI_SAVED_TARGET_MACOS) == 0u);

	/* Uninstalled saved OS falls back to unixnu.toml default. */
	assert(erhai_saved_apply_default(no_macos, 4u, 0u, ERHAI_SAVED_TARGET_MACOS) == 0u);

	/* One-shot `boot-switch next macos` auto-boot skips persisting macOS once. */
	skip = erhai_saved_should_skip_oneshot(ERHAI_SAVED_TARGET_MACOS, 0);
	assert(skip == ERHAI_SAVED_TARGET_MACOS);
	assert(erhai_saved_decide_write(&skip, "macos") == ERHAI_SAVED_TARGET_NONE);
	assert(skip == ERHAI_SAVED_TARGET_NONE);
	/* If the one-shot boot failed and user manually picked macOS, it now saves. */
	assert(erhai_saved_decide_write(&skip, "macos") == ERHAI_SAVED_TARGET_MACOS);

	/* `boot-switch next macos` with volume key / pause (countdown < 0) is interactive -> saves. */
	skip = erhai_saved_should_skip_oneshot(ERHAI_SAVED_TARGET_MACOS, -1);
	assert(skip == ERHAI_SAVED_TARGET_NONE);
	assert(erhai_saved_decide_write(&skip, "macos") == ERHAI_SAVED_TARGET_MACOS);

	/* `boot-switch next menu` (target 4) or normal timeout=0 boot (target 0) never skips. */
	assert(erhai_saved_should_skip_oneshot(4u, -1) == ERHAI_SAVED_TARGET_NONE);
	assert(erhai_saved_should_skip_oneshot(4u, 0) == ERHAI_SAVED_TARGET_NONE);
	assert(erhai_saved_should_skip_oneshot(0u, 0) == ERHAI_SAVED_TARGET_NONE);

	/* Non-OS actions never overwrite saved default; Arch Advanced still resolves to "linux". */
	skip = ERHAI_SAVED_TARGET_NONE;
	assert(erhai_saved_decide_write(&skip, "installer") == ERHAI_SAVED_TARGET_NONE);
	assert(erhai_saved_decide_write(&skip, "reset") == ERHAI_SAVED_TARGET_NONE);
	assert(erhai_saved_decide_write(&skip, "fastboot") == ERHAI_SAVED_TARGET_NONE);
	assert(erhai_saved_decide_write(&skip, "linux") == ERHAI_SAVED_TARGET_LINUX);
}

int main(void)
{
	test_names_and_ids();
	test_nvram_rotation_and_idempotence();
	test_corruption_and_io_errors();
	test_apply_default_and_oneshot_policy();
	return 0;
}
