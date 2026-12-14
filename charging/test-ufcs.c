// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdbool.h>
#include "erhai_ufcs.h"

int main(void)
{
	for (int mask = 0; mask < 64; mask++)
		assert(erhai_ufcs_fallback(mask & 1, mask & 2, mask & 4, mask & 8,
					   mask & 16, mask & 32) == (mask == 15));

	assert(erhai_ufcs_fit(3300000, 150, 0));
	assert(erhai_ufcs_fit(4349999, 399, 89));
	assert(!erhai_ufcs_fit(3299999, 250, 50));
	assert(!erhai_ufcs_fit(4350000, 250, 50));
	assert(!erhai_ufcs_fit(4000000, 149, 50));
	assert(!erhai_ufcs_fit(4000000, 400, 50));
	assert(!erhai_ufcs_fit(4000000, 250, -1));
	assert(!erhai_ufcs_fit(4000000, 250, 90));
	for (int online = -1; online <= 2; online++)
		for (int mv = 0; mv <= 21000; mv++) {
			bool low = online == 1 && mv >= 4500 && mv <= 5500;
			bool high = online == 1 && mv >= 8500 && mv <= 9500;

			assert(erhai_ufcs_source(online, mv * 1000, false) == low);
			assert(erhai_ufcs_source(online, mv * 1000, true) == high);
			assert(erhai_ufcs_release(online, mv * 1000) == (!online || low));
		}
	return 0;
}
