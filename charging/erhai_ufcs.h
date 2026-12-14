/* SPDX-License-Identifier: GPL-2.0-only */
/* Single fixed contract. Match Denial's conservative SM8750 PD buck tier. */
#define ERHAI_UFCS_MV 9000
#define ERHAI_UFCS_MA 1500
#define ERHAI_PROBE_UA 500000

static inline bool erhai_ufcs_fit(int uv, int temp, int soc)
{
	return uv >= 3300000 && uv < 4350000 && temp >= 150 && temp < 400 &&
	       soc >= 0 && soc < 90;
}

static inline bool erhai_ufcs_source(int online, int uv, bool raised)
{
	return online == 1 && (raised ? uv >= 8500000 && uv <= 9500000 :
					uv >= 4500000 && uv <= 5500000);
}

static inline bool erhai_ufcs_release(int online, int uv)
{
	return online == 0 || erhai_ufcs_source(online, uv, false);
}

static inline bool erhai_ufcs_fallback(bool fast, bool silent, bool exhausted,
				       bool timeout, bool busy, bool tried)
{
	return fast && silent && exhausted && timeout && !busy && !tried;
}

#ifdef __KERNEL__
struct sc8547;
struct power_supply;
enum erhai_input { ERHAI_CLAIM, ERHAI_CHECK, ERHAI_LOAD, ERHAI_DRAIN, ERHAI_RELEASE };
int erhai_ufcs_input(struct power_supply *psy, enum erhai_input action);
int sc8547_ufcs_reset(struct sc8547 *cp);
#endif
