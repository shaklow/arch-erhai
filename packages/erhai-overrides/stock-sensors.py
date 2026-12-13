"""Use Phonewave's read-only sensor staging when EFI supplies no Android slot."""
from pathlib import Path
import runpy
import sys

helper = "/usr/lib/hexagonrpcd/stock-sensors"
sys.argv[0] = helper
main = runpy.run_path(helper)["main"]
detect = main.__globals__["booted_slot"]


def slot():
    explicit = Path("/etc/erhai/android-slot")
    value = explicit.read_text().strip() if explicit.exists() else detect() or "_a"
    if value not in ("_a", "_b"):
        sys.exit("Expected _a or _b in /etc/erhai/android-slot")
    return value


# The upstream helper also tries the other slot if the first has no vendor data.
main.__globals__["booted_slot"] = slot
main()
