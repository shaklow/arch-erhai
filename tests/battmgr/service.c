// SPDX-License-Identifier: GPL-2.0-only
/* Model completion and jiffies for the staged charger's coldplug gate. */
#include <assert.h>
#include <stdbool.h>
#include <limits.h>

#define HZ 1000UL
#define READ_ONCE(v) (v)
#define smp_load_acquire(p) (*(p))
#define time_before(a, b) ((long)((a) - (b)) < 0)

struct qcom_battmgr {
	bool service_up, service_waitable, service_ready;
	unsigned long service_deadline;
};
static struct qcom_battmgr b;
static unsigned long jiffies, waited, announce_after;
static bool interrupted;
static int wait_for_completion_killable_timeout(bool *ready, unsigned long timeout)
{
	assert(timeout && timeout <= 15 * HZ);
	if (*ready || interrupted)
		return *ready ? 1 : -1;
	if (announce_after <= timeout) {
		waited += announce_after;
		jiffies += announce_after;
		b.service_up = *ready = true;
		return 1;
	}
	waited += timeout;
	jiffies += timeout;
	return 0;
}
#include "service.inc"

static void coldplug(unsigned long start, unsigned long delay)
{
	b = (struct qcom_battmgr){ .service_deadline = start + QCOM_BATTMGR_SERVICE_WAIT };
	jiffies = start;
	waited = 0;
	announce_after = delay;
	assert(!qcom_battmgr_service_wait(&b) && !waited); /* probe */
	b.service_waitable = true;
	assert(qcom_battmgr_service_wait(&b) && waited == delay);
	assert(qcom_battmgr_service_wait(&b) && waited == delay);
	b.service_up = false;
	assert(!qcom_battmgr_service_wait(&b) && waited == delay); /* restart */
}

int main(void)
{
	coldplug(4644, 383);
	coldplug(5527, 549);
	coldplug(ULONG_MAX - 100, 549);
	b = (struct qcom_battmgr){ .service_waitable = true,
		.service_deadline = QCOM_BATTMGR_SERVICE_WAIT };
	jiffies = 5000;
	waited = 0;
	announce_after = ULONG_MAX;
	interrupted = true;
	assert(!qcom_battmgr_service_wait(&b) && !waited);
	interrupted = false;
	assert(!qcom_battmgr_service_wait(&b) && waited == 10000);
	assert(!qcom_battmgr_service_wait(&b) && waited == 10000);
	b.service_up = true;
	assert(qcom_battmgr_service_wait(&b) && waited == 10000);
	return 0;
}
