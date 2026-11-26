# Live reception gallery

User-supplied screenshots from 26 November 2026, showing the v11.0 development interface during reception at 95.7 MHz. These are real application captures, not rendered mockups. PNG assets accompany the source import; until that import is pushed, the descriptions below document the observations.

| Screenshot asset | Observation |
| --- | --- |
| `assets/screenshots/rf-spectrum.png` | WebGL2 worker, 8192 displayed bins, Intel UHD Graphics 630 via ANGLE/D3D11, approximately 23.5 FPS at the instant shown. |
| `assets/screenshots/protocol-overview.png` | Group allocation matrix, arrival timeline and frame inspection; 1000 captured groups, 10 group types and 134 TMC messages in the displayed window. Counts include repeated messages. |
| `assets/screenshots/service-signaling.png` | ALERT-C signaling, country US, service ID 7, encryption ID 10, location table 8, and corrected-word availability. |
| `assets/screenshots/traffic-events.png` | Decoded congestion speed descriptions and cancellation messages with encrypted location words, alongside unclassified and incomplete groups. No geographic resolution is demonstrated. |
| `assets/screenshots/replay-lab.png` | Capture selection, group filters, export formats and experiment editor controls; no physical transmission is demonstrated. |
| `assets/screenshots/packet-workbench.png` | Selected 1A group, corrected 16-bit words, field highlighting and structural-check results. |

## What this establishes

The screenshots document actual receiver output, US ALERT-C service detection and a functioning browser graphics path on the user's system. They do not establish sustained performance, independent CRC verification of received checkwords, geographic location accuracy or physical transmitter validation.
