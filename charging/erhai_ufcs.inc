// SPDX-License-Identifier: GPL-2.0-only
/* Included by sc8547_svooc.c. Only the native delayed worker may negotiate.
 * Never hold sv->lock across a protocol wait. The threaded IRQ completes it.
 */
static bool ufcs_buck;
module_param(ufcs_buck, bool, 0444);
MODULE_PARM_DESC(ufcs_buck, "Allow one UFCS buck attempt after silent SuperVOOC retries");

static int erhai_prepare(void *data)
{
	struct sc8547_svooc *sv = data;

	if (!READ_ONCE(sv->ufcs_owned) || READ_ONCE(sv->phy_on))
		return -EBUSY;
	return sc8547_ufcs_reset(sv->main);
}

static void erhai_unregister(void *data)
{
	ufcs_device_unregister(data);
}

static int erhai_register(struct sc8547_svooc *sv)
{
	if (!ufcs_buck)
		return 0;
	sv->ufcs_phy.map = sv->regmap;
	sv->ufcs_phy.prepare = erhai_prepare;
	sv->ufcs_phy.ctx = sv;
	sv->ufcs = sc8547a_ufcs_register(sv->dev, &sv->ufcs_phy);
	if (IS_ERR(sv->ufcs))
		return PTR_ERR(sv->ufcs);
	return devm_add_action_or_reset(sv->dev, erhai_unregister, sv->ufcs);
}

static void erhai_irq(void *data)
{
	struct sc8547_svooc *sv = data;

	if (sc8547a_ufcs_irq(sv->ufcs) < 0)
		WRITE_ONCE(sv->ufcs_abort, true);
}

static bool erhai_safe(struct sc8547_svooc *sv, bool raised)
{
	struct svooc_battery bat;
	int therm[SVOOC_THERMS], vbus, i;

	if (READ_ONCE(sv->stopping) || READ_ONCE(sv->ufcs_abort) ||
	    READ_ONCE(sv->mode) != POWER_SUPPLY_CHARGE_TYPE_FAST ||
	    !svooc_charger(sv, &vbus) || !erhai_ufcs_source(1, vbus, raised) ||
	    svooc_read_battery(sv, &bat) || bat.health != POWER_SUPPLY_HEALTH_GOOD ||
	    !erhai_ufcs_fit(bat.uv, bat.temp, bat.capacity) ||
	    svooc_read_therms(sv, therm))
		return false;
	for (i = 0; i < SVOOC_THERMS; i++)
		if (therm[i] < 0 || therm[i] >= svooc_therm_limits[i].soft)
			return false;
	return true;
}

static int erhai_negotiate(struct sc8547_svooc *sv)
{
	struct ufcs_dev *u = sv->ufcs;
	u64 modes[UFCS_OUTPUT_MODE_MAX], cable = 0;
	int ret, ma;

	ret = ufcs_handshake(u);
	if (ret)
		return ret;
	ret = u->ops->watchdog_config(u, 5000);
	if (!ret)
		ret = ufcs_intf_config_watchdog(u, 3000);
	if (ret)
		return ret;
	ret = ufcs_intf_get_pdo_info(u, modes, ARRAY_SIZE(modes));
	if (ret <= 0)
		return ret ?: -ENODATA;
	/* Require explicit cable capability in the first hardware candidate. */
	ret = ufcs_intf_get_cable_info(u, &cable);
	if (ret < 0 || UFCS_CABLE_INFO_VOL_MAX(cable) < ERHAI_UFCS_MV ||
	    UFCS_CABLE_INFO_CURR_MAX(cable) < ERHAI_UFCS_MA)
		return ret < 0 ? ret : -ERANGE;
	if (!ufcs_handshake_success(u) || !erhai_safe(sv, false) ||
	    erhai_ufcs_input(sv->usb, ERHAI_CHECK))
		return -EAGAIN;
	/* The class intersects PDO ranges, voltage/current steps and derating. */
	ret = ufcs_request_limited(u, ERHAI_UFCS_MV, UFCS_CABLE_INFO_CURR_MAX(cable),
				   ERHAI_UFCS_MA, ERHAI_UFCS_MA, &ma);
	if (ret || ma != ERHAI_UFCS_MA)
		return ret ?: -ERANGE;
	return 0;
}

static int erhai_service(struct sc8547_svooc *sv)
{
	u32 changes[UFCS_OUTPUT_MODE_MAX];
	unsigned int control;
	u64 info;
	int n, i;

	if (!ufcs_handshake_success(sv->ufcs) ||
	    regmap_read(sv->regmap, 0x07, &control) || (control & BIT(7)) ||
	    ufcs_intf_get_source_info(sv->ufcs, &info) ||
	    UFCS_SOURCE_INFO_VOL(info) < 8500 || UFCS_SOURCE_INFO_VOL(info) > 9500 ||
	    UFCS_SOURCE_INFO_CURR(info) > ERHAI_UFCS_MA ||
	    UFCS_SOURCE_INFO_USB_TEMP(info) >= 60 || UFCS_SOURCE_INFO_DEV_TEMP(info) >= 70)
		return -EIO;
	n = ufcs_intf_get_power_change_info(sv->ufcs, changes, ARRAY_SIZE(changes));
	if (n < 0)
		return n;
	for (i = 0; i < n; i++)
		if (changes[i] && UFCS_POWER_CHANGE_CURR_MAX(changes[i]) < ERHAI_UFCS_MA)
			return -ERANGE;
	if (!erhai_safe(sv, true))
		return -EAGAIN;
	return erhai_ufcs_input(sv->usb, sv->ufcs_live ? ERHAI_CHECK : ERHAI_LOAD);
}

/* Never give a live high-voltage route back to unrestricted input ramping.
 * Retry a failed release even when the adapter has stopped answering.
 */
static bool erhai_release(struct sc8547_svooc *sv)
{
	int online, uv = 0;

	WRITE_ONCE(sv->ufcs_live, false);
	erhai_ufcs_input(sv->usb, ERHAI_DRAIN);
	if (!sv->ufcs_exited) {
		ufcs_force_exit(sv->ufcs);
		sc8547_set_phy_handler(sv->main, NULL, NULL);
		sv->ufcs_exited = true;
	}
	if (svooc_get(sv->usb, POWER_SUPPLY_PROP_ONLINE, &online) ||
	    (online && svooc_get(sv->usb, POWER_SUPPLY_PROP_VOLTAGE_NOW, &uv)) ||
	    !erhai_ufcs_release(online, uv) || sc8547_ufcs_reset(sv->main))
		return false;
	mux_state_deselect(sv->dpdm);
	sc8547_set_phy_handler(sv->main, svooc_phy_irq, sv);
	erhai_ufcs_input(sv->usb, ERHAI_RELEASE);
	WRITE_ONCE(sv->ufcs_owned, false);
	pm_relax(sv->dev);
	return true;
}

static bool erhai_try(struct sc8547_svooc *sv)
{
	int ret;

	if (!sv->ufcs)
		return false;
	if (!sv->ufcs_owned) {
		if (sv->state != SVOOC_DONE ||
		    !erhai_ufcs_fallback(READ_ONCE(sv->mode) == POWER_SUPPLY_CHARGE_TYPE_FAST,
			!sv->frames, sv->retries >= SVOOC_SILENT_RETRIES,
			sv->error == -ETIMEDOUT, sv->phy_on || sv->plc || sv->held ||
			sv->reset || sv->route || sv->buck_off || sv->ffc != SVOOC_FFC_OFF,
			sv->ufcs_tried))
			return false;
		WRITE_ONCE(sv->ufcs_abort, false);
		if (!erhai_safe(sv, false) || erhai_ufcs_input(sv->usb, ERHAI_CLAIM))
			return false;
		sv->ufcs_tried = true;
		if (sc8547_disable(sv->main) || (sv->second && sc8547_disable(sv->second)) ||
		    mux_state_try_select(sv->dpdm)) {
			erhai_ufcs_input(sv->usb, ERHAI_RELEASE);
			return false;
		}
		pm_stay_awake(sv->dev);
		sv->ufcs_exited = false;
		WRITE_ONCE(sv->ufcs_owned, true);
		sc8547_set_phy_handler(sv->main, erhai_irq, sv);
		ret = erhai_negotiate(sv);
	} else if (sv->ufcs_exited) {
		goto stop;
	} else {
		ret = erhai_safe(sv, true) ? erhai_ufcs_input(sv->usb, ERHAI_CHECK) : -EAGAIN;
	}
	if (!ret)
		ret = erhai_service(sv);
	if (!ret) {
		WRITE_ONCE(sv->ufcs_live, true);
		mod_delayed_work(system_highpri_wq, &sv->work, msecs_to_jiffies(750));
		return true;
	}
	dev_info(sv->dev, "UFCS buck exit %d\n", ret);
stop:
	if (!erhai_release(sv))
		mod_delayed_work(system_highpri_wq, &sv->work, msecs_to_jiffies(250));
	else
		mod_delayed_work(system_highpri_wq, &sv->work, 0);
	return true;
}
