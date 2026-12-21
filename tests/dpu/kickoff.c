// SPDX-License-Identifier: GPL-2.0-only
/* Run the driver's actual kickoff loop against instrumented CTL callbacks. */
#include <assert.h>
#include <stdint.h>
#include <stddef.h>

enum { DPU_ENC_DISABLED, ENABLED, ENC_ROLE_MASTER, ENC_ROLE_SLAVE,
       INTF_DSI, INTF_MODE_VIDEO, OTHER };
struct dpu_hw_ctl {
	struct {
		void (*trigger_flush)(void);
		unsigned (*get_pending_flush)(struct dpu_hw_ctl *);
	} ops;
};
struct dpu_encoder_phys {
	int enable_state, split_role, intf_mode, hw_pp;
	struct dpu_hw_ctl *hw_ctl;
	struct { int (*needs_single_flush)(struct dpu_encoder_phys *); } ops;
};
struct dpu_encoder_virt {
	unsigned num_phys_encs;
	struct dpu_encoder_phys *phys_encs[2], *cur_master;
	struct { int intf_type; } disp_info;
	unsigned frame_busy_mask, base;
};
#define spin_lock_irqsave(lock, flags) ((flags) = 0)
#define spin_unlock_irqrestore(lock, flags) ((void)(flags))
#define set_bit(i, mask) ((mask) |= 1u << (i))
static unsigned master, slave, starts, extra;
static void trigger(void) {}
static unsigned pending(struct dpu_hw_ctl *ctl) { return ctl ? 1 : 0; }
static int combine(struct dpu_encoder_phys *p) { return p != NULL; }
static void _dpu_encoder_trigger_flush(unsigned *base, struct dpu_encoder_phys *p, unsigned bits)
{
	(void)base;
	if (!p->hw_pp || !p->hw_ctl->ops.trigger_flush)
		return;
	if (p->split_role == ENC_ROLE_MASTER)
		master++;
	else
		slave++;
	extra |= bits;
}
static void _dpu_encoder_trigger_start(struct dpu_encoder_phys *p)
{
	assert(p);
	starts++;
}
#include "kickoff.inc"

static void check(struct dpu_encoder_virt *e, unsigned m, unsigned s, unsigned mask)
{
	master = slave = starts = extra = e->frame_busy_mask = 0;
	_dpu_encoder_kickoff_phys(e);
	assert(master == m && slave == s && starts == 1 && extra == mask);
	assert(e->frame_busy_mask == (unsigned)(e->cur_master->enable_state == ENABLED));
}

int main(void)
{
	struct dpu_hw_ctl a = {{trigger, pending}}, b = a;
	struct dpu_encoder_phys left = {ENABLED, ENC_ROLE_MASTER, INTF_MODE_VIDEO, 1, &a, {0}};
	struct dpu_encoder_phys right = left;
	struct dpu_encoder_virt e = {2, {&left, &right}, &left, {INTF_DSI}, 0, 0};
	right.split_role = ENC_ROLE_SLAVE;
	for (int i = 0; i < 200000; i++)
		check(&e, 1, 0, 0);
	right.hw_ctl = &b;
	check(&e, 1, 1, 0);
	right.hw_ctl = &a;
	left.enable_state = DPU_ENC_DISABLED;
	check(&e, 0, 1, 0);
	left.enable_state = ENABLED;
	left.hw_pp = 0;
	check(&e, 0, 1, 0);
	left.hw_pp = 1;
	e.disp_info.intf_type = OTHER;
	check(&e, 1, 1, 0);
	e.disp_info.intf_type = INTF_DSI;
	left.intf_mode = right.intf_mode = OTHER;
	check(&e, 1, 1, 0);
	left.intf_mode = right.intf_mode = INTF_MODE_VIDEO;
	left.ops.needs_single_flush = right.ops.needs_single_flush = combine;
	check(&e, 1, 0, 1);
	return 0;
}
