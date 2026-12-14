// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include "erhai_plc.h"
int main(void)
{
	assert(erhai_plc_step(1500, 300, 1500, 35) == 1500);
	assert(erhai_plc_step(1500, -100, 1500, 35) == 1500);
	assert(erhai_plc_step(1500, -900, 1500, 35) == 1800);
	assert(erhai_plc_step(1500, 1100, 1500, 35) == 1200);
	assert(erhai_plc_step(3500, -7000, 1000, 35) == 1500);
	assert(erhai_plc_step(3500, 100, 3500, 17) == 1700);
	for (int cap = 10; cap <= 80; cap++)
		for (int bat = -10000; bat <= 12000; bat += 50)
			for (int prev = 1000; prev <= 3500; prev += 100) {
				int ma = erhai_plc_step(prev, bat, prev, cap);

				assert(ma >= 1000 && ma <= cap * 100 && ma <= 3500);
				assert(ma % 100 == 0);
			}
}
