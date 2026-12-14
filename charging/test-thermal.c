// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include "erhai_thermal.h"

int main(void)
{
	unsigned int state, cap;

	for (state = 1; state <= 6; state++) {
		cap = 4400000 - state * 500000;
		assert(erhai_thermal_fcc(state, cap, 4400000, 4400000, 0) == cap);
		assert(!erhai_thermal_fcc(state, cap + 1, 4400000, 4400000, 0));
	}
	assert(!erhai_thermal_fcc(0, 3900000, 4400000, 4400000, 0));
	assert(!erhai_thermal_fcc(7, 900000, 4400000, 4400000, 0));
	assert(!erhai_thermal_fcc(1, 0, 4400000, 4400000, 0));
	assert(!erhai_thermal_fcc(1, 3900000, 0, 4400000, 0));
	assert(!erhai_thermal_fcc(1, 3900000, 4400000, 4400001, 0));
	assert(erhai_thermal_fcc(1, 3900000, 2200000, 4400000, 0) == 2200000);
	assert(erhai_thermal_fcc(1, 3900000, 4400000, 2200000, 0) == 2200000);
	assert(erhai_thermal_fcc(1, 3900000, 4400000, 2200000, 800000) == 800000);
	assert(erhai_thermal_input(4500000, 0, 0, 0, 0));
	assert(erhai_thermal_input(5500000, 0, 0, 0, 0));
	assert(!erhai_thermal_input(4499999, 0, 0, 0, 0));
	assert(!erhai_thermal_input(5500001, 0, 0, 0, 0));
	assert(!erhai_thermal_input(5000000, 1, 0, 0, 0));
	assert(!erhai_thermal_input(5000000, 0, 1, 0, 0));
	assert(!erhai_thermal_input(5000000, 0, 0, 1, 0));
	assert(!erhai_thermal_input(5000000, 0, 0, 0, 1));
	assert(!erhai_thermal_confirm(1400000, 0, 0, 0));
	assert(!erhai_thermal_confirm(1400000, 1400001, 0, 0));
	assert(erhai_thermal_confirm(1400000, 1300000, -50, 1400000));
	assert(erhai_thermal_confirm(1400000, 1400000, 1400, 1400000));
	assert(!erhai_thermal_confirm(1400000, 1400000, 1401, 1400000));
	return 0;
}
