/* SPDX-License-Identifier: GPL-2.0-only */
/* Denial sc8547_svooc PLC feedback in mA. The stock ceiling is in 100 mA. */
static inline int erhai_plc_step(int previous, int battery, int bus, int ceiling)
{
	int error = battery - 100;
	int request = previous;
	int cap = ceiling < 35 ? ceiling * 100 : 3500;

	if (error < -200 || error > 200) {
		request -= error / 4;
		if (request > bus + 500)
			request = bus + 500;
		if (error < 0)
			request += 99;
		request = request / 100 * 100;
	}
	if (request < 1000)
		request = 1000;
	return request < cap ? request : cap;
}
