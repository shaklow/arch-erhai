"""Exercise the compiled topology and ALSA's UCM parser without an audio card."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

payload = Path("payload/usr")
board = "OnePlus-Pad-2-Pro"
route = "RX_CODEC_DMA_RX_0 Audio Mixer"
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    decoded = root / "decoded.conf"
    binary = payload / f"lib/firmware/qcom/sm8750/{board}-tplg.bin"
    subprocess.run(["alsatplg", "-d", binary, "-o", decoded], check=True)
    conf = decoded.read_text()
    for tail in [
        f"{route}, MultiMedia4, stream3.logger1",
        "RX_CODEC_DMA_RX_0 Playback, , device113.codec_dma_rx1",
        "Secondary TDM0 Playback, , device40.tdm_rx1",
        "DISPLAY_PORT_RX_0 Playback",
        "TX_CODEC_DMA_TX_3 Capture",
    ]:
        assert tail in conf, tail
    volume = conf.split("MultiMedia4 Playback Volume", 1)[1].split("ops.", 1)[0]
    assert "max 8192" in volume

    # Substitute the DT present bit, mixer lookup and card identity only.
    ucm = payload / "share/alsa/ucm2"
    shutil.copytree(ucm / "Qualcomm", root / "Qualcomm")
    (root / "ucm.conf").write_text(
        'Syntax 4\nUseCasePath.test { Directory "Erhai" File "Erhai.conf" }\n'
    )
    (root / "Erhai").mkdir()
    disabled = root / "disabled"
    for file in (root / "Qualcomm").rglob("*.conf"):
        text = file.read_text().replace("${CardId}", "Test")
        file.write_text(text.replace("/var/lib/erhai/audio/speaker-disabled", str(disabled)))
    master = (ucm / f"conf.d/sm8750/{board}.conf").read_text()
    master = master.replace("/sys/firmware/devicetree/base/audio-codec/mode-switch", str(root / "dt"))
    master = master.replace("Type ControlExists", "Type Path").replace(
        f"""Control "name='{route} MultiMedia4'" """.strip(), f'Path "{root / "route"}" Mode exist'
    )
    (root / "Erhai/Erhai.conf").write_text(master)
    for dt in (False, True):
        for mixer in (False, True):
            for mute in (False, True):
                for flag, path in [(dt, root / "dt"), (mixer, root / "route"), (mute, disabled)]:
                    if flag:
                        path.touch()
                    else:
                        path.unlink(missing_ok=True)
                dump = subprocess.check_output(
                    ["alsaucm", "-c", "Erhai", "dump", "text"],
                    env=dict(os.environ, ALSA_CONFIG_UCM2=tmp), text=True,
                )
                assert "Device.Mic" in dump and "CapturePCM hw:Test,2" in dump, dump
                assert ("Device.Speaker" in dump) == (not mute), dump
                assert ("JackHWMute Speaker" in dump) == (dt and mixer and not mute), dump
                for item in ("Device.Headphones", "Device.Headset", "PlaybackPCM hw:Test,3",
                             "Headphone Jack", "Mic Jack", "JackHWMute Mic"):
                    assert (item in dump) == (dt and mixer), dump
