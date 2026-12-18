# Earbuds Diagnostics

Programmatic diagnostics for Bluetooth earbuds (Noise Aura Buds) covering BLE/Classic
discovery, GATT enumeration, codec analysis, signal monitoring, and acoustic testing.

## Setup

```
pip install -r requirements.txt
```

## Usage

```
python main.py discover   # BLE scan + paired classic devices
python main.py info       # GATT services, battery, firmware info
python main.py codec      # A2DP codec best-effort analysis
python main.py signal     # BLE RSSI monitor (30 s default; --duration N)
python main.py acoustic   # interactive tone/sweep test + mic recording
python main.py devices    # list audio input/output devices
python main.py report     # regenerate root-cause report from stored evidence
python main.py all        # run all phases
```

Reports land in `reports/` (JSON/CSV/PNG/HTML/MD).

## Honest limitations

- Negotiated A2DP codec (SBC bitpool etc.) is NOT exposed by Windows for MT7921;
  requires an HCI sniffer.
- Classic A2DP link RSSI / packet loss are not exposed via public Windows APIs.
- Acoustic measurements via laptop mic are relative/uncalibrated unless a
  reference mic or coupler is used.
