// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdbool.h>
#include "erhai_floor.h"

int main(void)
{
	struct erhai_floor f = {};

	for (unsigned int soc = 0; soc <= 10001; soc++) {
		for (int prior = 0; prior <= 1; prior++) {
			f.low = prior;
			f.ready = true;
			erhai_floor_sample(&f, true, true, soc);
			assert(!f.ready);
			assert(f.valid == (soc <= 10000));
			assert(f.low == (soc < 1500 || (prior && (soc < 2000 || soc > 10000))));
			for (int mask = 0; mask < 8; mask++)
				assert(erhai_floor_allowed(&f, mask & 1, mask & 2, mask & 4) ==
				       (f.valid && f.low && mask == 3));
		}
	}
	erhai_floor_sample(&f, true, true, 0);
	assert(f.valid && f.low);
	erhai_floor_sample(&f, true, false, 0);
	assert(f.low && !f.valid);
	erhai_floor_sample(&f, true, true, ~0U);
	assert(f.low && !f.valid);
	erhai_floor_sample(&f, true, true, 1999);
	assert(f.valid && f.low);
	erhai_floor_sample(&f, false, true, 1200);
	assert(!f.valid && !f.low);
	return 0;
}
