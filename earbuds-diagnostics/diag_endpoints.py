"""List audio endpoints, state, and default-device roles via MMDevice API."""
import comtypes
from pycaw.pycaw import AudioUtilities, AudioDeviceState

ROLE_NAMES = {0: "Console", 1: "Multimedia", 2: "Communications"}

print("=== Render endpoints ===")
for ep in AudioUtilities.GetAllDevices():
    if not ep.FriendlyName:
        continue
    try:
        state = AudioDeviceState(ep.state)
    except Exception:
        state = ep.state
    print(f"[{state}] {ep.FriendlyName}  |  {ep.id}")

from pycaw.pycaw import AudioDevice
mgr = AudioUtilities.GetDeviceEnumerator()
defaults = {}
for role_idx, role in enumerate([0, 1, 2]):  # eConsole, eMultimedia, eCommunications
    try:
        d = AudioDevice(mgr.GetDefaultAudioEndpoint(0, role))
        defaults[ROLE_NAMES[role_idx]] = f"{d.FriendlyName} | {d.id}"
    except Exception as e:
        defaults[ROLE_NAMES[role_idx]] = f"<none: {e}>"

print("\n=== Default render device per role ===")
for k, v in defaults.items():
    print(f"{k}: {v}")
