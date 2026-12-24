/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/*
 * GRUB-style saved default top-level OS selection, stored in the tail of the
 * macos_nvram partition so it stays completely disjoint from boot_guard (first
 * two 4 KiB slots) and works while macos_esp and linux_rootfs remain read-only
 * inside UEFI.
 *   - Two 4 KiB slots at the end of macos_nvram (LastSlot - 1 and LastSlot).
 *     Each slot holds a 64-byte record followed by zeros: magic ("ESAV"),
 *     version, sequence, target_id (matching enum stage0_id: 1=android,
 *     2=macos, 3=linux), reserved zeros, and an IEEE 802.3 CRC-32 over bytes
 *     0..59, all little-endian.
 *   - Reads pick the valid slot with the newer sequence; if neither slot is
 *     valid, no saved default is applied and unixnu.toml's default stands.
 *   - Writes alternate slots with forced unit access and are no-ops when the
 *     saved target already matches, avoiding UFS wear on repeated boots.
 *   - Freestanding C11 / C++17 with no external headers so UEFI and host tests
 *     compile the exact same logic.
 */
#ifndef ERHAI_SAVED_DEFAULT_H
#define ERHAI_SAVED_DEFAULT_H

#ifdef __cplusplus
extern "C" {
#endif

#ifdef __UINT8_TYPE__
typedef __UINT8_TYPE__  erhai_saved_u8;
typedef __UINT32_TYPE__ erhai_saved_u32;
typedef __INT32_TYPE__  erhai_saved_s32;
#else
typedef unsigned char erhai_saved_u8;
typedef unsigned int  erhai_saved_u32;
typedef int           erhai_saved_s32;
#endif

#define ERHAI_SAVED_SLOT_BYTES    4096u
#define ERHAI_SAVED_SLOTS         2u
#define ERHAI_SAVED_RECORD_BYTES  64u
#define ERHAI_SAVED_RECORD_BODY   60u
#define ERHAI_SAVED_MAGIC         0x56415345u /* "ESAV" */
#define ERHAI_SAVED_VERSION       1u

/* Matches enum stage0_id in boot/stage0/handoff.h. */
#define ERHAI_SAVED_TARGET_NONE     0u
#define ERHAI_SAVED_TARGET_ANDROID  1u
#define ERHAI_SAVED_TARGET_MACOS    2u
#define ERHAI_SAVED_TARGET_LINUX    3u

struct erhai_saved_io {
	int (*read)(void *ctx, unsigned slot, erhai_saved_u8 record[ERHAI_SAVED_RECORD_BYTES]);
	int (*write)(void *ctx, unsigned slot, const erhai_saved_u8 record[ERHAI_SAVED_RECORD_BYTES]);
	void *ctx;
};

struct erhai_saved_state {
	erhai_saved_u8  target;
	erhai_saved_u32 sequence;
	int             slot;
};

static inline int erhai_saved_target_valid(unsigned target)
{
	return target == ERHAI_SAVED_TARGET_ANDROID ||
	       target == ERHAI_SAVED_TARGET_MACOS ||
	       target == ERHAI_SAVED_TARGET_LINUX;
}

static inline int erhai_saved_str_eq(const char *a, const char *b)
{
	if (!a || !b)
		return 0;
	while (*a && *a == *b) {
		++a;
		++b;
	}
	return *a == '\0' && *b == '\0';
}

static inline erhai_saved_u8 erhai_saved_id_from_name(const char *entry_id)
{
	if (erhai_saved_str_eq(entry_id, "android"))
		return ERHAI_SAVED_TARGET_ANDROID;
	if (erhai_saved_str_eq(entry_id, "macos"))
		return ERHAI_SAVED_TARGET_MACOS;
	if (erhai_saved_str_eq(entry_id, "linux"))
		return ERHAI_SAVED_TARGET_LINUX;
	return ERHAI_SAVED_TARGET_NONE;
}

static inline const char *erhai_saved_name_from_id(unsigned target)
{
	switch (target) {
	case ERHAI_SAVED_TARGET_ANDROID:
		return "android";
	case ERHAI_SAVED_TARGET_MACOS:
		return "macos";
	case ERHAI_SAVED_TARGET_LINUX:
		return "linux";
	default:
		return (const char *)0;
	}
}

static inline erhai_saved_u32 erhai_saved_crc32(const erhai_saved_u8 *data, unsigned length)
{
	erhai_saved_u32 crc = ~0u;
	unsigned i, bit;

	for (i = 0u; i < length; ++i) {
		crc ^= data[i];
		for (bit = 0u; bit < 8u; ++bit)
			crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
	}
	return ~crc;
}

static inline void erhai_saved_put32(erhai_saved_u8 *p, erhai_saved_u32 v)
{
	p[0] = (erhai_saved_u8)v;
	p[1] = (erhai_saved_u8)(v >> 8);
	p[2] = (erhai_saved_u8)(v >> 16);
	p[3] = (erhai_saved_u8)(v >> 24);
}

static inline erhai_saved_u32 erhai_saved_get32(const erhai_saved_u8 *p)
{
	return (erhai_saved_u32)p[0] | ((erhai_saved_u32)p[1] << 8) |
	       ((erhai_saved_u32)p[2] << 16) | ((erhai_saved_u32)p[3] << 24);
}

static inline void erhai_saved_encode(
	erhai_saved_u8 target,
	erhai_saved_u32 sequence,
	erhai_saved_u8 record[ERHAI_SAVED_RECORD_BYTES])
{
	unsigned i;

	for (i = 0u; i < ERHAI_SAVED_RECORD_BYTES; ++i)
		record[i] = 0u;
	erhai_saved_put32(record, ERHAI_SAVED_MAGIC);
	erhai_saved_put32(record + 4, ERHAI_SAVED_VERSION);
	erhai_saved_put32(record + 8, sequence);
	record[12] = target;
	erhai_saved_put32(record + ERHAI_SAVED_RECORD_BODY,
			  erhai_saved_crc32(record, ERHAI_SAVED_RECORD_BODY));
}

static inline int erhai_saved_decode(
	const erhai_saved_u8 record[ERHAI_SAVED_RECORD_BYTES],
	erhai_saved_u8 *target,
	erhai_saved_u32 *sequence)
{
	unsigned i;

	if (!record || !target || !sequence)
		return 0;
	if (erhai_saved_get32(record) != ERHAI_SAVED_MAGIC ||
	    erhai_saved_get32(record + 4) != ERHAI_SAVED_VERSION ||
	    !erhai_saved_target_valid(record[12]))
		return 0;
	for (i = 13u; i < ERHAI_SAVED_RECORD_BODY; ++i) {
		if (record[i] != 0u)
			return 0;
	}
	if (erhai_saved_get32(record + ERHAI_SAVED_RECORD_BODY) !=
	    erhai_saved_crc32(record, ERHAI_SAVED_RECORD_BODY))
		return 0;
	*sequence = erhai_saved_get32(record + 8);
	*target = record[12];
	return 1;
}

static inline void erhai_saved_load(const struct erhai_saved_io *io, struct erhai_saved_state *st)
{
	erhai_saved_u8 record[ERHAI_SAVED_RECORD_BYTES];
	erhai_saved_u8 target = ERHAI_SAVED_TARGET_NONE;
	erhai_saved_u32 sequence = 0u;
	unsigned slot;

	st->target = ERHAI_SAVED_TARGET_NONE;
	st->sequence = 0u;
	st->slot = -1;
	for (slot = 0u; io && io->read && slot < ERHAI_SAVED_SLOTS; ++slot) {
		if (io->read(io->ctx, slot, record) != 0 ||
		    !erhai_saved_decode(record, &target, &sequence))
			continue;
		if (st->slot < 0 || (erhai_saved_s32)(sequence - st->sequence) > 0) {
			st->target = target;
			st->sequence = sequence;
			st->slot = (int)slot;
		}
	}
}

static inline int erhai_saved_store(
	const struct erhai_saved_io *io,
	struct erhai_saved_state *st,
	erhai_saved_u8 target)
{
	erhai_saved_u8 record[ERHAI_SAVED_RECORD_BYTES];
	unsigned slot = st->slot == 0 ? 1u : 0u;

	if (!io || !io->write || !erhai_saved_target_valid(target))
		return -1;
	if (st->slot >= 0 && st->target == target)
		return 0;
	erhai_saved_encode(target, st->sequence + 1u, record);
	if (io->write(io->ctx, slot, record) != 0)
		return -1;
	st->target = target;
	st->sequence += 1u;
	st->slot = (int)slot;
	return 0;
}

static inline erhai_saved_u8 erhai_saved_read(const struct erhai_saved_io *io)
{
	struct erhai_saved_state st;

	erhai_saved_load(io, &st);
	return st.target;
}

static inline int erhai_saved_write(const struct erhai_saved_io *io, erhai_saved_u8 target)
{
	struct erhai_saved_state st;

	erhai_saved_load(io, &st);
	return erhai_saved_store(io, &st, target);
}

/*
 * Resolve `saved_target` against the filtered menu entry IDs. Falls back to
 * `current_default` when no valid OS is saved or the saved OS is not present.
 */
static inline unsigned erhai_saved_apply_default(
	const char *const *entry_ids,
	unsigned entry_count,
	unsigned current_default,
	erhai_saved_u8 saved_target)
{
	const char *wanted = erhai_saved_name_from_id(saved_target);
	unsigned i;

	if (!entry_ids || entry_count == 0u || !wanted)
		return current_default;
	for (i = 0u; i < entry_count; ++i) {
		if (erhai_saved_str_eq(entry_ids[i], wanted))
			return i;
	}
	return current_default;
}

/*
 * A one-shot Stage 0 request (`boot-switch next <os>`) that auto-boots without
 * showing the menu (countdown == 0) must not overwrite the saved default.
 */
static inline erhai_saved_u8 erhai_saved_should_skip_oneshot(
	erhai_saved_u32 handoff_target,
	int menu_countdown_sec)
{
	if (menu_countdown_sec == 0 && erhai_saved_target_valid(handoff_target))
		return (erhai_saved_u8)handoff_target;
	return ERHAI_SAVED_TARGET_NONE;
}

/*
 * Decide whether booting `entry_id` should persist a new saved default.
 * Consumes `*skip_target` once so a manual pick after a failed one-shot boot
 * still updates the saved default.
 */
static inline erhai_saved_u8 erhai_saved_decide_write(
	erhai_saved_u8 *skip_target,
	const char *entry_id)
{
	erhai_saved_u8 target = erhai_saved_id_from_name(entry_id);
	erhai_saved_u8 skip = skip_target ? *skip_target : ERHAI_SAVED_TARGET_NONE;

	if (skip_target)
		*skip_target = ERHAI_SAVED_TARGET_NONE;
	if (target == ERHAI_SAVED_TARGET_NONE || target == skip)
		return ERHAI_SAVED_TARGET_NONE;
	return target;
}

#ifdef __cplusplus
}
#endif

#endif /* ERHAI_SAVED_DEFAULT_H */
