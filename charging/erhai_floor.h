// SPDX-License-Identifier: GPL-2.0-only
/* Denial's 15% floor with a five-point hysteresis. Raw GLINK units are
 * hundredths of a percent. Never infer a discharged pack from an error.
 */
struct erhai_floor {
	bool low;
	bool valid;
	bool active;
	bool ready;
};

static inline void erhai_floor_sample(struct erhai_floor *f, bool hold,
				      bool ok, unsigned int soc)
{
	f->ready = false;
	f->valid = hold && ok && soc <= 10000;
	if (!hold)
		f->low = false;
	else if (f->valid && soc < 1500)
		f->low = true;
	else if (f->valid && soc >= 2000)
		f->low = false;
}

/* Only the supervised buck may lift a user hold. Never initiate a pump
 * session or override a thermal limit while recovering.
 */
static inline bool erhai_floor_allowed(const struct erhai_floor *f, bool stopped,
					bool safe_input, bool blocked)
{
	return f->valid && f->low && stopped && safe_input && !blocked;
}
