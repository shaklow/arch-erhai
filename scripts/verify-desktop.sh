#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 || $EUID != 0 || ! -d $1 ]]; then
    echo "Usage as root: $0 DENIAL_ROOT_DIRECTORY" >&2
    exit 2
fi
root=$(realpath -e -- "$1")

[[ $(systemctl --root="$root" get-default) == graphical.target ]]
systemctl --root="$root" is-enabled sddm.service
grep -Fx 'DENIAL_SHELL_PROFILE=mobile' "$root/etc/denial/session.conf"
grep -Fx 'Exec=/usr/bin/denial-session' "$root/usr/share/wayland-sessions/denial.desktop"
grep -Fx 'DisplayServer=x11' "$root/usr/lib/sddm/sddm.conf.d/erhai.conf"
grep -Fx 'InputMethod=qtvirtualkeyboard' "$root/usr/lib/sddm/sddm.conf.d/erhai.conf"
for file in enable.sh denial.asc myarchrepo.asc; do
    test -s "$root/usr/share/erhai/repos/$file"
done
test -x "$root/usr/bin/Xwayland"
test -x "$root/usr/bin/Xorg"
test -f "$root/usr/lib/qt6/plugins/platforminputcontexts/libqtvirtualkeyboardplugin.so"
test -s "$root/usr/lib/denial/flutter/data/icudtl.dat"

for file in /usr/bin/deniald /usr/bin/denialctl /usr/bin/sddm /usr/bin/sddm-greeter-qt6 \
    /usr/lib/denial/flutter/lib/libapp.so /usr/lib/denial/flutter/lib/libflutter_engine.so; do
    dependencies=$(chroot "$root" /usr/bin/ldd "$file")
    if grep -F 'not found' <<< "$dependencies"; then
        echo "Unresolved desktop libraries in $file" >&2
        exit 1
    fi
done

if [[ -f $root/etc/erhai/steinerd-top ]]; then
    cmp "$root/etc/erhai/steinerd-top" "$root/usr/share/erhai/steinerd-top"
    test -x "$root/usr/bin/steinerd"
    test -x "$root/usr/bin/steinerctl"
    test -s "$root/usr/share/dbus-1/system-services/org.steinerd.service"
    test -s "$root/usr/lib/systemd/system/steinerd.service.d/50-erhai-sensors.conf"
    test ! -e "$root/etc/erhai/enable-sensors"
    test ! -e "$root/usr/share/erhai-sensors/hexagonrpcd/sensors/sns_reg.conf"
    test ! -e "$root/var/lib/erhai/sensors/persist/registry"
fi

# Resolve the default display settings with a fresh, unprivileged state
# directory. The print-only path never opens a DRM node.
work=$(mktemp -d "$root/tmp/erhai-desktop.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
inside=${work#"$root"}
chroot "$root" /usr/bin/chown nobody:nobody "$inside"
config=$(chroot "$root" /usr/bin/runuser -u nobody -- /usr/bin/env \
    XDG_CONFIG_HOME="$inside/config" XDG_STATE_HOME="$inside/state" \
    /usr/bin/denial-session --print-output-config)
[[ $config == "$inside/state/denial/outputs.conf" ]]
cmp "$root/etc/denial/outputs.conf" "$root$config"

# Exercise the greeter and the configured input-method plugin before shipping
# the image. Offscreen Qt still loads the QML and creates the login view.
status=0
arch-chroot "$root" /usr/bin/runuser -u nobody -- /usr/bin/env \
    HOME="$inside" XDG_RUNTIME_DIR="$inside" QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software \
    QT_FORCE_STDERR_LOGGING=1 QT_DEBUG_PLUGINS=1 /usr/bin/timeout --kill-after=2s 6s \
    /usr/bin/sddm-greeter-qt6 --test-mode --theme qrc:/theme > "$work/greeter.log" 2>&1 || status=$?
if [[ $status != 124 ]] || ! grep -Eq 'libqtvirtualkeyboardplugin\.so.*loaded library' "$work/greeter.log" ||
   ! grep -Fq 'Adding view for' "$work/greeter.log" || grep -Fq 'Fallback to embedded theme' "$work/greeter.log"; then
    tail -120 "$work/greeter.log" >&2
    printf 'SDDM offscreen greeter did not load its login view and Qt virtual keyboard (status %s).\n' "$status" >&2
    exit 1
fi
printf 'Verified Denial session discovery, default state, ARM64 linkage and the SDDM offscreen greeter.\n'
