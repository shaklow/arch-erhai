"""Extend the pinned Ubuntu audio sources before stage_audio runs."""
import json
import tarfile
from pathlib import Path

root = Path("upstream/packaging")
audio = root / "audio"
share = root / "erhai-audio/tree/usr/share"
ucm = share / "alsa/ucm2/Qualcomm/sm8750/OnePlus-Pad-2-Pro"
manifest = audio / "source.json"
source = json.loads(manifest.read_text())
source["kernel_dai_widgets"].append("RX_CODEC_DMA_RX_0 Playback")
manifest.write_text(json.dumps(source, indent=2) + "\n")


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Expected one occurrence of {old!r}")
    return text.replace(old, new)


# Limit only the headphone stream to unity. Leave the other PCMs untouched.
with tarfile.open(audio / source["archive"]) as archive:
    for name, old, new in [
        ("subgraph-stream-vol-playback", "module_vol_ctrl.m4", "module_vol_ctrl-capped.m4"),
        ("module_vol_ctrl", 'max "65535"', 'max "8192"'),
    ]:
        path = f"{source['directory']}/audioreach/{name}.m4"
        text = archive.extractfile(path).read().decode()
        (audio / f"audioreach/{name}-capped.m4").write_text(replace(text, old, new))

with (audio / "OnePlus-Pad-2-Pro.m4").open("a") as recipe:
    recipe.write("\n" + Path("headphones.m4").read_text())

# Keep the stock verb usable on a fallback kernel or before a reboot.
base = (ucm / "HiFi.conf").read_text()
route = "RX_CODEC_DMA_RX_0 Audio Mixer MultiMedia4"
profile = base
for action, value in [("Enable", 1), ("Disable", 0)]:
    marker = f"\t{action}Sequence [\n"
    profile = profile.replace(marker, marker + f"""\t\tcset "name='{route}' {value},{value}"\n""", 1)
profile = replace(profile, 'SectionDevice."Mic" {', 'SectionDevice."Mic" {\n\tConflictingDevice [ "Headset" ]')
(ucm / "HeadsetHiFi.conf").write_text(profile + "\n" + Path("Headset.conf").read_text())

master = share / "alsa/ucm2/conf.d/sm8750/OnePlus-Pad-2-Pro.conf"
selector = """Define.Profile "HiFi"
If.headset {
    Condition {
        Type Path
        Path "/sys/firmware/devicetree/base/audio-codec/mode-switch"
        Mode exist
    }
    True {
        If.route {
            Condition {
                Type ControlExists
                Control "name='RX_CODEC_DMA_RX_0 Audio Mixer MultiMedia4'"
            }
            True { Define.Profile "HeadsetHiFi" }
        }
    }
}
"""
text = replace(master.read_text(), "SectionUseCase.", selector + "\nSectionUseCase.")
master.write_text(replace(text, "/HiFi.conf", "/${var:Profile}.conf"))

rules = share / "wireplumber/wireplumber.conf.d/51-erhai-speaker.conf"
text = rules.read_text()
speaker = next(line for line in text.splitlines() if "HiFi__Speaker__sink" in line)
rules.write_text(replace(text, speaker, speaker + "\n" + speaker.replace("Speaker", "Headphones")))
