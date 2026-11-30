# Live reception gallery

Actual MPXLab v11.0 application captures from November 29, 2026, monitoring 95.7 MHz. Images retain their native pixel dimensions; they are not simulated dashboards. Measurements below describe the individual screenshots, not a controlled benchmark.

## RF spectrum and waterfall

![Graphite theme and thermal waterfall](../assets/screenshots/rf-spectrum.jpg)

The primary capture shows the Graphite interface, Thermal waterfall palette, 4,096 displayed FFT bins and WebGL2 worker rendering via Intel UHD Graphics 630 (ANGLE/D3D11). The display reports 13.7 FPS, 2.96 observed MSPS, 4,191 decoded groups, 0.00% clipping and zero dropped decoder buffers at capture time. Skipped visualization source frames are distinct from decoder buffer drops.

![Midnight theme and Inferno waterfall](../assets/screenshots/rf-spectrum-inferno.jpg)

An alternate appearance captured during startup, before station metadata had been decoded.

## Station diagnostics

![Station inventory and diagnostic plots](../assets/screenshots/station-diagnostics.jpg)

WLHT / MIX 95.7, PI 0x727D, RadioText and group distribution, with 3,101 groups and decoder-reported BLER of zero at this snapshot. Relative RF levels are not calibrated measurements.

## Protocol laboratory

![Branded protocol overview](../assets/screenshots/protocol-overview.jpg)

A live window of 782 groups, six group types and 89 TMC messages. Counts include repeats. Timeline position is host arrival time rather than on-air symbol time.

![Expanded protocol dissection](../assets/screenshots/protocol-detail.jpg)

A subsequent 1,000-group window containing 134 TMC messages, showing group allocation, timing and selected-frame bit fields.

## Packet workbench

![Interactive corrected-word inspection](../assets/screenshots/packet-workbench.jpg)

Linked bit and field highlighting on a 0A group, including programme type. The selected 250-group window reports no structural issues; this is not independent CRC verification.

## Traffic intelligence

![ALERT-C traffic evidence](../assets/screenshots/traffic-events.jpg)

The report shows AID 0xCD46 assigned to group 8A, 384 associated payloads, 72 system records, 220 event records and 220 encrypted location observations, with no coordinates. Counts are observations and may include repeats, not unique incidents. Roadworks and lane-closure descriptions are visible.

## Service signaling and mapping queue

![Service context and unresolved locations](../assets/screenshots/service-signaling.jpg)

US ALERT-C signaling includes service ID 7, encryption ID 23 and location table 8. The mapping queue shows 118 observations awaiting a verified mapping. No geographic resolution is demonstrated.

## Capture and replay laboratory

![Branded capture selection and experiment controls](../assets/screenshots/replay-lab.jpg)

Capture selection, filtering, export and experiment controls. The screenshot does not demonstrate physical transmission.

## Evidence boundaries

These images establish live reception, US ALERT-C discovery and functioning branded browser visualization. They do not establish sustained throughput, independent on-air CRC verification, geographic accuracy or physical TX validation.
