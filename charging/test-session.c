// SPDX-License-Identifier: GPL-2.0-only
/* Exercise the actual native worker with fake PHY, GLINK and adapter replies. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include "erhai_ufcs.h"
typedef uint64_t u64;
typedef uint32_t u32;
enum { ERHAI_CLAIM, ERHAI_CHECK, ERHAI_LOAD, ERHAI_DRAIN, ERHAI_RELEASE };
enum { POWER_SUPPLY_PROP_ONLINE, POWER_SUPPLY_PROP_VOLTAGE_NOW,
       POWER_SUPPLY_CHARGE_TYPE_FAST, POWER_SUPPLY_HEALTH_GOOD,
       SVOOC_DONE, SVOOC_FFC_OFF, SVOOC_THERMS = 2, SVOOC_SILENT_RETRIES = 2 };
struct svooc_battery { int health, uv, temp, capacity; };
static const struct { int soft; } svooc_therm_limits[] = {{45000}, {45000}};
struct ufcs_dev;
struct ops { int (*watchdog_config)(struct ufcs_dev *, int); };
struct ufcs_dev { struct ops *ops; };
struct sc8547_svooc {
	struct ufcs_dev *ufcs;
	struct { void *map, *ctx; int (*prepare)(void *); } ufcs_phy;
	void *dev, *regmap, *main, *second, *usb, *dpdm;
	bool ufcs_tried, ufcs_owned, ufcs_exited, ufcs_live, ufcs_abort;
	bool stopping, phy_on, plc, held, reset, route, buck_off;
	int mode, state, frames, retries, error, ffc;
};
static int mock_uv, mock_online, grant, cap, fault, exits, releases, delay, requests;
static int watchdog(struct ufcs_dev *u, int ms)
{
	assert(ms == 5000 && u);
	return fault == 1;
}
static struct ops ops = { watchdog };
static struct ufcs_dev device = { &ops };
static int erhai_ufcs_input(void *usb, int action)
{
	switch (action) {
	case ERHAI_CLAIM: assert(!cap); cap = 500; break;
	case ERHAI_CHECK: return fault == 2;
	case ERHAI_LOAD:
		assert(mock_uv == 9000000 && grant == 1500 && cap == 500);
		if (fault == 3) return -EIO;
		cap = 1500;
		break;
	case ERHAI_DRAIN: cap = 500; break;
	case ERHAI_RELEASE: assert(mock_online == 0 || mock_uv == 5000000); cap = 0; releases++; break;
	}
	return 0;
}
static int request(int *ma)
{
	assert(cap == 500);
	requests++;
	mock_uv = 9000000;
	*ma = grant;
	return fault == 4;
}
#define READ_ONCE(v) (v)
#define WRITE_ONCE(v,x) ((v) = (x))
#define module_param(...)
#define MODULE_PARM_DESC(...)
#define EXPORT_SYMBOL_GPL(...)
#define IS_ERR(v) false
#define PTR_ERR(v) -1
#define BIT(n) (1U << (n))
#define UFCS_OUTPUT_MODE_MAX 7
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define UFCS_CABLE_INFO_VOL_MAX(c) ((int)(c))
#define UFCS_CABLE_INFO_CURR_MAX(c) (fault == 5 ? 1000 : 2000)
#define UFCS_SOURCE_INFO_VOL(x) ((int)(x))
#define UFCS_SOURCE_INFO_CURR(x) (fault == 6 ? 1600 : 1400)
#define UFCS_SOURCE_INFO_USB_TEMP(x) (fault == 7 ? 65 : 35)
#define UFCS_SOURCE_INFO_DEV_TEMP(x) 40
#define UFCS_POWER_CHANGE_CURR_MAX(x) (x)
#define sc8547_ufcs_reset(cp) (fault == 8)
#define ufcs_device_unregister(data) ((void)0)
#define sc8547a_ufcs_register(...) (&device)
#define devm_add_action_or_reset(dev,fn,data) ((void)(fn), 0)
#define sc8547a_ufcs_irq(u) -EIO
#define svooc_charger(sv,out) (*(out) = mock_uv, mock_online)
#define svooc_read_battery(sv,out) (*(out) = (struct svooc_battery){POWER_SUPPLY_HEALTH_GOOD,3800000,280,50},0)
#define svooc_read_therms(sv,t) ((t)[0]=(t)[1]=fault == 9 ? 50000 : 25000,0)
#define ufcs_handshake(u) (fault == 10)
#define ufcs_intf_config_watchdog(u,t) (fault == 11)
#define ufcs_intf_get_pdo_info(u,m,n) ((void)(m), fault == 12 ? 0 : 1)
#define ufcs_intf_get_cable_info(u,c) (*(c) = 10000, fault == 13 ? -EIO : 0)
#define ufcs_handshake_success(u) (fault != 14)
#define ufcs_request_limited(u,m,c,p,e,out) request(out)
#define regmap_read(m,r,out) (*(out) = fault == 15 ? 128 : 0,0)
#define ufcs_intf_get_source_info(u,out) (*(out) = mock_uv/1000, fault == 16)
#define ufcs_intf_get_power_change_info(u,out,n) ((out)[0] = 1000, fault == 17)
#define ufcs_force_exit(u) ((void)exits++)
#define sc8547_set_phy_handler(...) ((void)0)
#define svooc_get(usb,prop,out) (*(out) = (prop) == POWER_SUPPLY_PROP_ONLINE ? mock_online : mock_uv, fault == 18)
#define mux_state_deselect(dpdm) ((void)0)
#define mux_state_try_select(dpdm) (fault == 19)
#define sc8547_disable(cp) (fault == 20)
#define pm_relax(dev) ((void)0)
#define pm_stay_awake(dev) ((void)0)
#define dev_info(...) ((void)0)
#define msecs_to_jiffies(ms) (ms)
#define mod_delayed_work(q,w,t) ((void)(delay=(t)))
#include "erhai_ufcs.inc"

int main(void)
{
	for (int i = 0; i <= 21; i++) {
		struct sc8547_svooc sv = { .mode = POWER_SUPPLY_CHARGE_TYPE_FAST,
			.state = SVOOC_DONE, .retries = 2, .error = -ETIMEDOUT, .ffc = SVOOC_FFC_OFF };
		mock_uv = 5000000;
		mock_online = 1;
		grant = i == 21 ? 1000 : 1500;
		fault = i;
		releases = requests = exits = cap = delay = 0;
		ufcs_buck = false;
		assert(!erhai_register(&sv) && !erhai_try(&sv));
		ufcs_buck = true;
		assert(!erhai_register(&sv));
		sv.frames = 1;
		assert(!erhai_try(&sv));
		sv.frames = 0;
		erhai_try(&sv);
		if (i == 0 || i == 8 || i == 18) {
			assert(sv.ufcs_live && cap == 1500 && delay == 750);
			assert(erhai_try(&sv) && requests == 1);
			erhai_irq(&sv);
			assert(erhai_try(&sv));
		}
		assert(!sv.ufcs_live && cap <= 500);
		if (sv.ufcs_owned) {
			assert(cap == 500 && exits == 1 && !releases && delay == 250);
			assert(erhai_try(&sv) && exits == 1 && !releases);
			mock_uv = 5000000;
			if (i == 8 || i == 18)
				assert(erhai_try(&sv) && !releases);
			fault = 0;
			assert(erhai_try(&sv) && releases == 1 && !sv.ufcs_owned);
		}
		assert(!cap && requests <= 1);
		if (sv.ufcs_tried)
			assert(!erhai_try(&sv));
	}
}
