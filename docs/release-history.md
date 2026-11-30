# Release history

Historical notes from the original Pluto RDS Observatory releases (now MPXLab).

Receive-only simultaneous FM/RDS monitoring with one PlutoSDR. Uses PyADI-IIO, NumPy/SciPy and the external Redsea RDS decoder. Default US FM channel grid, all candidate frequencies in the usable capture window (not automatic RF station detection). Select active stations explicitly to reduce CPU load.

## Install on DragonOS / Ubuntu

```sh
sudo apt update
sudo apt install python3-venv python3-numpy python3-scipy python3-libiio libiio-utils git build-essential meson ninja-build libsndfile1-dev libliquid-dev nlohmann-json3-dev
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
python -m pip install pyadi-iio
```

Package names can differ by distribution. If Redsea is not installed, build a supported release following https://github.com/windytan/redsea. For example:

```sh
git clone https://github.com/windytan/redsea.git
cd redsea
meson setup build
meson compile -C build
sudo meson install -C build
cd ..
redsea --help
```

Close GNU Radio and other programs using Pluto's RX buffer before running.

```sh
iio_info -u ip:192.168.50.10
python receiver.py --uri ip:192.168.50.10 --center 95.7 --rate 3000000 --gain 64
```

Open http://127.0.0.1:8080. To select channels use `--stations 95.3 95.7 96.1` (example frequencies, not verified local stations). Try `--agc` instead of manual gain if strong stations cause overload. Tune center away from a desired station if the DC artifact is problematic. Use `--help` for all options. Default bind is loopback; `--bind 0.0.0.0` exposes an unauthenticated interface to the network, so use only on a trusted isolated network or behind authentication. The dashboard is read-only. The database grows indefinitely; stop the program before archiving it.

## Data

Every decoded Redsea group is stored in `rds.sqlite`, with timestamp, integer RF frequency in Hz and JSON payload. `GET /api/state` returns latest station metadata, RF spectrum and up to 150 recent groups. TMC filter selects decoded TMC objects. TMC locations require external regional location tables; this program does not resolve every location, decrypt commercial services or bundle an event catalog. Redsea's version determines protocol coverage. Relative power assumes Pluto ADC full scale of 2048, not calibrated dBm.

```sh
sqlite3 rds.sqlite 'select frequency, count(*) from groups group by frequency;'
python -m unittest -v
```

Replay little-endian complex64 IQ at the original rate and center: `python receiver.py --iq-file capture.cf32 --center 95.7 --rate 3000000`. Samples should be normalized to nominal full scale 1. Replay runs as fast as processing allows and exits at EOF.

## Validation

Synthetic tests verify chunk-boundary continuity, frequency translation, FM discriminator response and rejection at 400 kHz offset. No hardware or Redsea binary is available in the development sandbox; live RDS sensitivity, decoder compatibility and throughput require hardware validation. Independent DDCs scale linearly with channel count; full-band monitoring is not implemented, and high rates may exceed USB/network/CPU limits. The dashboard's spectrum is a snapshot rather than a calibrated measurement. No audio de-emphasis is applied to the MPX stream because it would attenuate RDS.

References: https://developer.analog.com/docs/system-level/solutions/platforms/pluto/software/python_install/ ; https://github.com/windytan/redsea ; https://pysdr.org/content/rds

## Version 2.0 additions

The default decoder mode is now North American RBDS (`-u`); use `--rds` elsewhere. The decoder receives partial metadata and metrics. Existing SQLite databases remain compatible; the receiver adds an RF history table and enables WAL. Historical writes are batched and committed on clean shutdown. Archive growth is unlimited; keep an eye on disk usage.

### Discovery and scanning

```sh
python receiver.py --uri ip:192.168.50.10 --center 95.7 --rate 3000000 --agc --discover
python receiver.py --uri ip:192.168.50.10 --rate 3000000 --agc --scan --dwell 45 --threshold 10
```

Discovery compares channel-band mean FFT power against the median FFT-bin power. It is a heuristic, not proof of an FM station; adjacent strong stations and interference can cause false positives. Discovery runs once per tuning window. Scanning repeatedly covers the US 87.9–107.9 MHz grid in overlapping capture windows, avoiding placing the middle of even-sized windows directly on a channel. Stations are decoded simultaneously only within the current window. A 45-second dwell may miss infrequent TMC or ODA messages. Lower `--threshold` for weak signals; omit `--discover` for fixed-window monitoring of all candidate channels. Explicit `--stations` selects a subset.

### TMC and ODA

Redsea supplies event descriptions, numeric event codes, traffic service announcements, urgency, and coordinates if the location table is available. Provide legitimate regional TMC Exchange directories (multiple allowed):

```sh
python receiver.py --discover --agc --loctable /path/to/regional-table
```

No location table is bundled. Commercial encrypted locations are not decrypted or guessed. A coordinate-only plot and GeoJSON endpoint use only coordinates actually returned by Redsea. This software is experimental and must not be relied upon for navigation or emergency information. Unknown ODA data remains in the archived raw JSON. See https://github.com/windytan/redsea/wiki/Supported-RDS-features and https://wiki.openstreetmap.org/wiki/TMC/Event_Code_List. Redsea provides its own event descriptions; a separate complete ISO catalog is not bundled.

### RF diagnostics and archive

The dashboard displays relative pilot and RDS band energy, estimated FM mean offset, MPX FFT, group-type counts, current-window activity, approximate throughput and ADC clipping fraction. These are uncalibrated estimates; adjacent RF signals, modulation and short FFT windows can affect them. Historical timestamps are local reception/processing times, not transmission time or replay file offsets.

```sh
curl 'http://127.0.0.1:8080/api/history?frequency=95700000&kind=text&limit=100'
curl 'http://127.0.0.1:8080/api/history?kind=tmc&limit=500'
curl 'http://127.0.0.1:8080/api/rf?frequency=95700000&limit=100'
curl 'http://127.0.0.1:8080/api/export?limit=5000' > groups.ndjson
curl 'http://127.0.0.1:8080/api/geojson?kind=tmc&limit=5000' > traffic.geojson
```

Optional filters: `frequency` in Hz, `since` as Unix seconds, `limit` (1–5000), and `kind=text|tmc` for group endpoints. Results are newest first. Endpoints are read-only and unauthenticated; keep the default loopback bind unless using an authenticated reverse proxy.

Record fixed-window normalized IQ with `--record capture.cf32` (approximately 24 MB/s at 3 MSPS, plus JSON metadata). Replay with `--iq-file capture.cf32 --center 95.7 --rate 3000000`. Recording and scan mode are mutually exclusive. Replay is unpaced and exits at EOF.

## Version 3.0 (supersedes historical version-specific notes above)

The default `--channelizer auto` uses an oversampled uniform DFT analysis bank for rates and frequency offsets on a 100 kHz grid, with independent FIR downconverters as fallback. `--channelizer pfb` requires the grid. `--channelizer ddc` explicitly selects the original implementation. Optional native C++ accumulation:

```sh
make
python receiver.py --uri ip:192.168.50.10 --center 95.7 --rate 3000000 --discover --agc --channelizer native
python benchmark.py --rate 3000000
```

The native library is built locally, not distributed as a platform-specific binary. The FFT and discriminator still use SciPy/NumPy. Benchmarks isolate channelization and FM discrimination; they do not establish sustainable radio or decoder throughput. At higher rates start with fewer stations and check observed throughput and queue drops. Each decoder has a bounded queue, reports pipe failures, and restarts after errors or overload. Dropped buffers and queued data discarded during reset imply gaps in reception. Hardware/driver overruns are not directly exposed by this application; observed throughput and clipping are proxies, not hardware overrun counters. Redsea's BLER is separate from dropped buffers. For replay the producer waits briefly for queue space. All RF values remain uncalibrated.

### Decoder version and RDS2

Recommended upstream decoder is Redsea v1.3.1 (2026-07-06):

```sh
git clone --depth 1 --branch v1.3.1 https://github.com/windytan/redsea.git
meson setup redsea/build redsea
meson compile -C redsea/build
sudo meson install -C redsea/build
```

`--rds2` enables Redsea's experimental additional-stream decoding (`--streams`, available since v1.2). Stream IDs are archived and additional streams are counted separately. Actual RDS2 reception is unverified; no real RDS2 recordings were available. The RF filter is unchanged and may limit reception of additional subcarriers in weak or highly modulated broadcasts. `--rds` switches PTY interpretation to European RDS. The group inspector presents corrected 16-bit data words from Redsea, missing-word indicators, decoded PI/group/TP/PTY; it does not claim to expose on-air CRC bits or raw error syndromes, which Redsea does not include in its JSON.

### TMC catalog and geographic display

Optional catalog importer reads an event-list HTML file (OSM Wiki) or CSV with `code,description` headers. Download the list yourself, preserving upstream licensing/attribution, or provide your own authorized catalog. Import fails if fewer than 1000 unique codes are found by default; this is a sanity check, not proof of ISO completeness. No ISO catalog is redistributed.

```sh
curl -fL 'https://wiki.openstreetmap.org/wiki/TMC/Event_Code_List' -o tmc-events.html
python catalog.py tmc-events.html tmc-events.json
python receiver.py --discover --agc --catalog tmc-events.json --loctable /path/to/authorized/location-table
```

The source list's descriptions are supplementary; Redsea's original message is preserved. The catalog is served from `/api/catalog`. Geographic locations still require a legitimate compatible location table and unencrypted/resolved coordinates. The default coordinate plot works offline. To add an opt-in OpenStreetMap basemap, install Leaflet locally:

```sh
./scripts/install-leaflet.sh
```

Click **Enable OpenStreetMap basemap** in the dashboard. The browser then requests map tiles from OpenStreetMap. Respect https://operations.osmfoundation.org/policies/tiles/; for sustained deployment use your own tile provider. No third-party requests are made by the default coordinate-only plot.

### Prometheus / Grafana

`GET /metrics` emits Prometheus text exposition. Example scrape job:

```yaml
scrape_configs:
  - job_name: pluto_rds
    scrape_interval: 5s
    static_configs:
      - targets: ['127.0.0.1:8080']
```

For remote scraping configure a trusted bind address or authenticated proxy. Metrics are gauges because station counters and worker counters can reset during scanning, restart, or PI change. Do not treat them as monotonic lifetime counters. Frequency labels are in Hz. The dashboard and metrics are unauthenticated by default; keep them private.

### GNU Radio integration

Connect the **unfiltered complex IQ output** of the Pluto source to a GNU Radio File Sink (complex float32, little-endian, unbuffered if desired). A named FIFO permits sharing the wideband source with other branches of the flowgraph:

```sh
mkfifo /tmp/pluto-iq.fifo
python receiver.py --iq-file /tmp/pluto-iq.fifo --center 95.7 --rate 3000000 --discover
```

Configure the File Sink filename `/tmp/pluto-iq.fifo`, then start the flowgraph. The source center and sample rate must match the arguments. IQ must be normalized near nominal full scale 1; if the source gives ADC counts, scale it first. Alternatively import `RDSObservatorySink` from `gnuradio_sink.py` in a Python flowgraph and connect it to your source. The adapter launches the receiver and forwards complex samples via stdin. Set `scale=1/2048` only if ADC counts are unnormalized. Both FIFO and adapter apply backpressure; GNU Radio hardware can overrun if processing cannot keep up. These GNU Radio paths are supplied but not runtime tested in the development environment.

### Reproducible testing

```sh
make
python -m unittest -v
python fixture.py test.bits --format bits
redsea --input bits -R < test.bits
python fixture.py test.cf32 --rate 1200000 --seconds 5
python receiver.py --iq-file test.cf32 --center 95.7 --rate 1200000 --stations 95.3 96.1 --db fixture.sqlite
sqlite3 fixture.sqlite 'select frequency,count(*) from groups group by frequency;'
```

The fixture produces two classic-RDS test stations (PI A123 and B456, PS TEST ONE and TEST TWO) with differential biphase modulation, 57 kHz subcarrier and FM modulation. It is a synthetic approximation rather than a certified broadcast encoder. Fixture generation uses memory proportional to duration; keep recordings short. CI builds pinned Redsea and runs bitstream and RF integration tests; this workflow has not been run in GitHub. Local checks: 15 tests passed, two Redsea-dependent tests skipped because the executable was unavailable. Native C++ compiled and its output matched the NumPy path. JavaScript parsed successfully with Node; live browser, map, actual hardware and RF decoder validation remain pending. The application does not provide a certified implementation of every RDS/TMC standard, geographic database, commercial decryption, or verified whole-band real-time throughput.

## Version 4: protocol laboratory and persistent location resolver

Open `/protocol` from the main dashboard. The laboratory contains a 32-slot group allocation matrix, host-arrival timeline, block availability chart, selectable frame anatomy, decoded bit fields for common groups, application/service announcements, and a persistent encrypted-location work queue. The chart window contains the most recent 1,000 groups; the resolver table contains the latest 250 encrypted observations, with global status totals. Raw corrected words are not original on-air CRC or correction masks.

Run the normal receiver with `--resolution-dir resolution-mappings` (default). A background thread polls the database and reloads JSON mapping files every three seconds. It archives encrypted location observations even if no mapping exists, and revisits all previously processed observations when the mapping file contents change. Copy mapping files into the directory using an atomic rename. Each mapping must be from an independently verified or authorized source, with the exact frequency (Hz), PI (Redsea format), service ID, encryption ID, encrypted location, decoded location code, and Unix epoch validity interval. Optional `table_id`, `road`, and `coordinates` are preserved as provenance-bearing data. Example (synthetic only):

```json
{"mappings":[{"frequency":95700000,"pi":"0xA123","service_id":7,"encryption_id":3,"encrypted_location":42,"location_code":99,"valid_from":1795651200,"valid_until":1795737600,"source":"synthetic example only","table_id":"demo"}]}
```

Use `/api/resolution` for machine-readable status. Results live in the SQLite `resolution` table; originals are never overwritten. Exact identity/time matching is required; conflicting maps are marked `conflict`. Missing service context stays unresolved. Context is carried forward for a maximum of 120 seconds; later announcements are not used to infer prior context. This implementation does not recover cryptographic service keys, derive a location table from ciphertext alone, or correlate encrypted traffic with external traffic feeds. It does not integrate supplemental mapping coordinates into the original GeoJSON endpoint. The mapping format is an application-specific adapter, not ISO TMC Exchange format. Redsea `--loctable` remains separate. No mapping data is bundled. Do not use for navigation or emergency information. Existing database files are supported; backfill proceeds in batches. Keep original group row IDs stable; do not delete/reuse rows while the resolver is active.

Tests: `make && python -m unittest -v`.

## Version 5 — Traffic service discovery

Open `/traffic` from the RF dashboard or protocol laboratory. The report independently parses raw 3A announcements (including AID CD46), tracks assigned transport groups per frequency and PI for five minutes, detects reassignment, and counts unclassified 8A, service signaling, completed messages, encrypted locations and coordinates. Missing words, group mismatch, filtered PI differences, version B repeated PI mismatch and malformed TMC event codes are reported separately. These are semantic checks, not on-air CRC verification. Counts include repeats. The last 20,000 captured groups are examined by default; select up to 100,000 or filter by frequency in Hz. Context outside the selected window is not inferred. CSV and JSONL downloads preserve raw data and decoder payloads; JSONL is preferred for exact machine-readable data. No raw message is promoted to a decoded event merely because its group is 8A.

```bash
curl -o traffic.jsonl 'http://localhost:8080/download/traffic.jsonl?limit=100000'
curl -o traffic.csv 'http://localhost:8080/download/traffic.csv?limit=100000'
curl 'http://localhost:8080/api/traffic-report?frequency=95700000'
```

### External public traffic feeds

Michigan MDOT RIDE offers traffic events and work-zone datasets after MiLogin for Business registration: https://www.michigan.gov/mdot/travel/safety/efforts/its/its-data . The public USDOT WZDx registry https://data.transportation.gov/Roadways-and-Bridges/Work-Zone-Data-Feed-Registry/69qe-yiui lists work-zone feed URLs; verify coverage, freshness and access terms before use. Mi Drive https://mdotjboss.state.mi.us/MiDrive/incident is a public human-facing incident page, not an API contract. No credentials or guessed feed endpoints are bundled.

Import a GeoJSON FeatureCollection snapshot or continuously poll an authorized HTTPS GeoJSON endpoint in a separate process:

```bash
python public_feed.py --db michigan-rds.sqlite --source MDOT --file incidents.geojson
python public_feed.py --db michigan-rds.sqlite --source WZDx --url "$WZDX_FEED_URL" --interval 300
```

The receiver and importer share the same SQLite file. The traffic page displays 15-minute activity buckets from `/api/public-activity`; public feature counts reflect the latest snapshot within each bucket, while RF counts reflect received message repetitions. Missing snapshots are not zero. This is aggregate comparison, not automatic encrypted location recovery. The external data remains separate from the v4 verified mapping resolver. Actual feed schema, API registration, geographic coverage and current availability must be verified by the operator. Archive growth is unbounded; manage retention externally. Do not use for navigation or emergency decisions.

## v6: Web-managed protocol catalogs

Open `/catalog` from the dashboard. Click **Download / update TMC events** to retrieve the OpenStreetMap Wiki event list. The receiver validates at least 1,000 unique entries before replacing the catalog. Failed refreshes preserve the previous revision. The catalog is persisted beside the database as `<db>.catalog.json`. The AID registry initially contains two entries (ALERT-C and RadioText+); import additional verified entries as JSON. The NRSC registry link is a reference, not an automatic PDF importer.

Import schema: `{"events":{"1":{"description":"Example"}},"applications":{"0xCD46":{"name":"ALERT-C"}},"source":"local source"}`. Event keys are decimal 1–2047; AIDs use `0x` plus four uppercase hexadecimal digits. Import replaces the active event list and custom AID list; download a backup first. Catalog descriptions supplement decoder output rather than changing the recorded payload. Historical traffic reports are enriched on request. JSON and CSV downloads are available at `/download/catalog.json` and `/download/catalog.csv`. `/api/catalog` retains its event-only schema; `/api/catalog/status` gives revision and update state. POST `/api/catalog/update` and `/api/catalog/import` require the `X-Catalog-Token` obtained from the status endpoint. This token is CSRF protection, not authentication. Keep the default loopback bind or use an authenticated reverse proxy; do not expose directly to an untrusted network.

Traffic reports now include complete raw-word counts, mean decoder-reported BLER, per-group arrival cadence, catalog application names, and current event descriptions. Cadence includes scan gaps and is not an on-air scheduling measurement. No new cryptographic or HD Radio decoder is included. Live upstream retrieval and physical RF reception require validation on the target system.

## Version 7.0.0 — RF visualization

`python receiver.py --version` and `/api/version` return the same release identifier as the dashboard. The earlier hard-coded 3.0 dashboard label has been removed. Use `--rf-fps 15` (default, range 1–30) to control the FFT producer independently of the one-second metadata refresh. The RF endpoint `/api/spectrum` returns a little-endian binary frame: `RFV1`, uint32 sequence, float64 Unix timestamp, float64 center Hz, uint32 sample rate, uint32 bin count, followed by float32 relative FFT-bin amplitudes in dBFS. It returns 204 before acquisition. Up to 8192 bins; Hann coherent-gain normalization. This is not calibrated RF power or PSD. The browser skips duplicate frames, pauses polling when hidden or frozen, and uses WebGL line rendering when available with Canvas 2D fallback. The waterfall uses Canvas 2D, one row per fresh frame; history and peak hold reset on tuning-window changes. Refresh controls cap browser request frequency; actual rates depend on acquisition, CPU and network. Browser GPU execution and physical SDR throughput have not been measured.

## Version 8.0.0 — remote GPU workspace, full-band monitoring and dual RX

Install `python -m pip install -r requirements.txt` and `make`. The Windows host browser can render the dedicated `/spectrum` workspace while DragonOS is headless. Binary WebSocket `/api/rf-stream?fps=30&bins=8192&format=i16&rx=1` uses one outstanding frame per client (send text `ack` after consuming it); clients falling behind skip frames rather than blocking acquisition. HTTP binary fallback remains available. WebGL2 circular float texture waterfall, worker/OffscreenCanvas when supported, main-thread WebGL2 or Canvas fallback, zoom/pan, cursor frequency, peak decay, averaging, fullscreen, adaptive profile and quantized formats. Server `--rf-adaptive` reduces FFT cadence if observed throughput falls behind. This does not guarantee zero SDR overruns. `deploy/pluto-rds.service` is a sample headless systemd unit; create the `plutords` system account and install the application and venv at `/opt/pluto-rds` before enabling it. Use SSH forwarding to access the default loopback binding.

### Full FM band

`python receiver.py --scan --rate 3000000 --channelizer native --dwell 30 --agc --rf-adaptive`

Open `/band` for a 10 kHz-bin latest-observation mosaic from 88–108 MHz, timestamps and coverage. Swept views are not simultaneous; dim bins are older than 60 seconds. The scan grid now overlaps adjacent usable windows to prevent spectral gaps. `/api/band` exports coverage and timestamps. The mosaic is in memory, not persisted. The live `/spectrum` view remains the currently tuned window.

`python receiver.py --full-band --channelizer native --discover --agc --buffer 262144 --rf-adaptive`

This requests 24 MSPS centered at 98 MHz and analog RF bandwidth 20 MHz. All 101 US channel centers (including 87.9) are within the digital channelizer window; edge sensitivity depends on analog filters. The sample rate is chosen to yield exactly 300 kSPS per demodulator. Full-band acquisition is experimental: raw transport alone is 96 MB/s for one channel, 192 MB/s for two, exceeding USB 2.0 practical throughput (and dual RX exceeds gigabit Ethernet). The native DSP may also fall behind. Use swept mode on stock Pluto unless you have verified transport capacity. No hardware overrun counter is available; monitor observed throughput and dropped decoder buffers.

### Two antennas

On hardware with a routed and already enabled second RX channel (e.g. suitable Rev C/D configurations), `--dual-rx` uses `adi.ad9361`, enables `[0,1]`, and checks the returned data shape. Standard single-channel Pluto works unchanged. No firmware modification is performed. Both channels share one RX LO and sample rate; they cannot tune independent halves of the band. `--antenna-mode split` alternates sorted stations between antennas, `best` selects the higher relative spectral energy above the discovery threshold at the start of each tuning window, and `rx1`/`rx2` pins all decoding to a channel. Best is not BLER-based or coherent combining; fixed-window assignments do not change until restart. Both RF spectra remain accessible via antenna selector and `/band`; the assignment is exposed in `/api/band`. `--gain2` overrides manual gain on RX2. Dual recording/replay is not supported.

`python receiver.py --dual-rx --antenna-mode best --scan --rate 3000000 --channelizer native --agc --rf-adaptive`

For independently tuned sub-bands, use two physical receivers with distinct URIs, ports and SQLite databases; this release does not aggregate two devices into one process. Browser GPU runtime, physical dual RX and sustained full-band transport remain unverified. Synthetic tests cover sweep coverage, full-band digital grid, antenna assignment, normalized dual samples and WebSocket framing/ACK.

## Version 8.0.1 — HTTP disconnect handling

The threaded HTTP server treats broken pipes, connection resets and aborted connections as normal client disconnects. Other unexpected exceptions still produce tracebacks. No RF or protocol behavior is changed. The dashboard already serializes its main refresh loop; no polling changes were necessary for this targeted fix.

## Version 9.0.0 — Packet workbench

Open `/inspector` from the navigation. The new view offers linked bit/field selection,
raw and interpreted JSON, a clickable 32-group matrix, frequency and issue filters,
freeze/resume, pinned packets, and per-station PS/RT segment coverage. The newest
250 groups are shown by default; request up to 2,000. The packet list displays up
to 400 matching rows, while the download includes the whole selected window.

`GET /api/inspect?frequency=95700000&limit=1000` returns the independent analysis;
`GET /download/inspect.json` downloads the same result. Existing databases work
without migration. Analysis is performed on a bounded snapshot outside the acquisition
lock, without mutating historical records. The browser uses sequential refreshes and
suspends automatic updates when hidden or frozen.

Independent interpretations cover 0A/0B, 1A/1B, 2A/2B, 3A, and 4A. After a recent
explicit CD46 announcement, 8A payloads are classified as tuning/service, single-group
candidates or multi-group fragments. Candidate location words are not decrypted or
geographically resolved. Candidate events are not validated incidents; special/control
messages and multi-group reconstruction require additional protocol implementation.
AF bytes are frequency candidates, not a reconstructed AF list. PS/RT assembly is
window-scoped and conservative; contradictory segments and RT A/B changes reset
assembly. ASCII preview does not implement the full RDS character set. Redsea remains
the RF decoder; original CRC bits are not available. RDS2 streams are not independently
dissected. Clock time is shown as transmitted, not used to set the host clock.

References: NRSC-4-2004 (https://www.nrscstandards.org/standards-and-guidelines/documents/archive/nrsc-4-2004.pdf),
Redsea supported features (https://github.com/windytan/redsea/wiki/Supported-RDS-features),
ISO 14819-1 ALERT-C coding and RDS Forum RDS ebook (https://www.rdsforum.org/2010/pdf/RDS_ebook_9782940536207.pdf).

Validation: 45 tests run, 43 passed and 2 skipped (Redsea integration). Native library
compiled and HTML inline JavaScript syntax checked. Physical SDR and browser rendering
were not tested.

## Version 10.0.0 — Appearance and receiver control

Open `/settings` from the shared navigation bar. All eight workspaces share nine interface themes, compact/normal density, font size and browser-local preferences. The RF pages offer fourteen independent waterfall palettes, custom spectrum and peak traces, and RF background colors. Palette changes recolor existing waterfall history without resetting acquisition; the WebGL renderer uses a 256-entry texture lookup table and the Canvas fallback uses the same RGB table. The named scientific palettes are interpolated approximations, not exact reference colormaps. Categorical bit-field colors remain distinct. Some legacy chart drawing colors remain fixed.

The settings page exposes 20 receiver options, including center, station list, sample rate, IQ buffer, gain and AGC, antenna selection, sweep/full-band modes, discovery threshold, dwell, channelizer, RBDS/RDS mode, RDS2, FEC and display generation rate/adaptation. Presets stage a 95.7 MHz focus, swept full band or experimental wideband configuration. Review and apply explicitly. Browser display settings are separate from shared receiver settings.

`rf_fps` and `rf_adaptive` apply live. Other edits request a controlled shutdown of acquisition, decoder workers and database, then re-execute the receiver with validated arguments. Hardware changes are disabled during recording/replay. The page attempts to reconnect for 30 seconds; a rejected hardware configuration may require launching the receiver again with known-good CLI arguments. UI-applied receiver settings survive this re-execution, but not a subsequent independent launch or systemd restart; export/import JSON from the settings page to save configurations. The original command-line paths, device URI, port and bind address remain CLI-only. No shell command is constructed from input.

The API is `GET /api/settings` and `POST /api/settings` (JSON object containing changed fields, `X-Settings-Token` obtained from GET). Same-origin and token checks protect against cross-site requests, not unauthorized LAN access. Keep the server loopback-bound or behind an authenticated reverse proxy. The UI can control hardware, so do not expose it to untrusted clients.

Tests: `make && python -m unittest -v`; JavaScript syntax: `for f in *.js; do node --check "$f"; done`. Physical hardware reconfiguration and actual browser WebGL rendering require local verification.

## Version 11 — Capture and replay laboratory

The new `/replay` workspace supports filtered capture downloads (JSON, JSONL, CSV), editable experiment JSON, individual hexadecimal word editing with changed-bit highlighting, packet reorder/removal, undo, bulk event swaps, PI/PS/RadioText substitutions, repetition and group removal. Original database rows are never modified. AID associations are inferred from valid 3A announcements within the bounded query window (300-second expiry); export diagnostics report scan truncation. Antenna filtering only works where the capture includes a recorded `rx` or `antenna` field. Coordinate filtering checks decoder coordinates, not the separate resolution archive. Event filtering considers decoder event lists and contextual 8A single-group candidates. Reconstructed checkwords are newly generated, not recovered on-air CRC bits. Text modifications use ASCII and only replace segments already present in an experiment; use synthetic generation for a complete PS/RT cycle.

### Start and export

Start the receiver as previously, then visit `http://localhost:8080/replay`. Choose filters, load capture, create editable experiment, edit and download `experiment.json`. Export endpoints accept `frequency` in Hz, `since`/`until` Unix seconds, comma-separated `groups`, hex `pi`/`aid`, integer `event`, `max_bler`, `text`, `encrypted=yes|no`, `resolved=yes|no`, `antenna`, `complete=1`, `dedup=1`, `issues=1`, `limit` (maximum 20000), and `scan_limit` (maximum 200000). File-backed queries use a separate read-only SQLite connection. Example:

```bash
curl -fsS 'http://localhost:8080/download/experiment.json?frequency=95700000&groups=0A,2A,3A,8A&complete=1&limit=1000' -o experiment.json
```

### Offline laboratory workflow

```bash
python replay.py synthetic synthetic.json --ps 'LAB TEST' --rt 'Synthetic laboratory test'
python replay.py edit experiment.json modified.json --event-from 101 --event-to 500 --repeat 2
python replay.py render modified.json test.bits --format bits
python replay.py crc test.bits
python replay.py render modified.json test.wav --format wav --rate 228000 --seconds 5
python replay.py render modified.json test.cf32 --rate 1200000 --seconds 5
python replay.py render modified.json test.sigmf-data --rate 1200000 --seconds 5
python physical.py test.cf32 --rate 1200000 --output physical-report.json
```

Import `physical-report.json` in the Replay Lab for constellation, eye and CRC displays. This is an offline matched-filter reference decoder with a fixed carrier and timing search, not a live tracking PLL or soft-decision error correction. It assumes centered FM IQ, clean/moderately noisy samples and approximately constant timing and carrier. No standards-conformance claim is made for the simplified synthetic biphase pulse shaping. Waveforms have a 15-million-sample cap; captured arrival intervals are not reproduced (groups are serialized at the standard fixed bit rate). Cyclic playback may introduce a phase discontinuity at the buffer boundary. Bitstream CRC checks accept aligned frames; the physical reference decoder searches for frame synchronization independently. WAV is signed 16-bit mono multiplex, IQ is little-endian complex float32. `.sigmf-data` output also writes `.sigmf-meta`. For Redsea compare `redsea --input bits -R < test.bits` or use the receiver's `--iq-file` option. Redsea runtime is not verified in this build environment.

### Physical Pluto TX (local, isolated laboratory)

The TX tool is deliberately separate from the web server, which has no full user authentication. It can play arbitrary normalized CF32 recordings as well as generated waveforms. Use a conducted path with suitable attenuation and termination, or a verified shielded enclosure; do not connect TX directly to RX without adequate attenuation. Stop other clients controlling the same Pluto first: RX and TX share the sample-rate setting. Use a separate receiver for simultaneous observation.

```bash
python lab_tx.py test.cf32 --uri ip:192.168.50.10 --shielded-lab --seconds 5 --gain -60
```

Specify `--rate 1200000 --center 95700000` for a file without a sidecar. `--channel 1` selects TX2 if exposed by the hardware/firmware. TX uses a cyclic DMA buffer for up to 300 seconds, with default -60 dB hardware gain. On normal exit, exceptions, Ctrl-C or SIGTERM it attempts maximum attenuation and buffer destruction. Abrupt process termination, power loss or transport failure can defeat software cleanup; use physical RF isolation and a hardware interlock where required. Transmit power is not calibrated. Hardware TX, browser execution and Redsea integration have not been validated in the development environment. The mocked TX tests verify API sequencing and cleanup only.

### Validation and remaining work

`make && python -m unittest -v` executes 57 tests (55 passed, 2 skipped in this environment). New tests cover capture filtering, deduplication, event and PI changes, C-prime checkwords, independent CRC corruption checks, FM IQ roundtrip, HTTP exports and mocked TX cleanup. The existing receiver, protocol workbench and RF visualizer are retained. Remaining roadmap: live physical-layer tracking and independent soft decisions, full multi-group ALERT-C and RT+ assembly, continuous antenna diversity, authenticated remote management, persistent configuration across service restarts, retention/session management, and actual hardware performance and browser tests.
