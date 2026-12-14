/* SPDX-License-Identifier: GPL-2.0-only */
/* Battery-side FCC in microamps. Zero means no permission to charge. */
static inline unsigned int erhai_thermal_fcc(unsigned int state, unsigned int dt,
					  unsigned int saved, unsigned int maximum,
					  unsigned int cell)
{
	unsigned int cap;

	/* The last DT state remains a hard stop for this test kernel. */
	if (!state || state >= 7 || !dt || dt > 4400000 - state * 500000 ||
	    !saved || saved > 4400000 || !maximum || maximum > 4400000)
		return 0;
	cap = saved < maximum ? saved : maximum;
	if (cell && cell < cap)
		cap = cell;
	return dt < cap ? dt : cap;
}

static inline int erhai_thermal_input(unsigned int uv, int blocked, int otg,
				      int suspended, int detached)
{
	return uv >= 4500000 && uv <= 5500000 && !blocked && !otg &&
	       !suspended && !detached;
}

/* Firmware may echo a limit after losing enforcement on a source change. */
static inline int erhai_thermal_confirm(unsigned int target, unsigned int readback,
					int battery_ma, unsigned int previous)
{
	if (!target || !readback || readback > target)
		return 0;
	return !previous || battery_ma <= 0 || (unsigned int)battery_ma <= previous / 1000;
}
