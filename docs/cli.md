# Command-line reference

Reference for the v11.0 source distribution, checked against its argument parsers. All executable Python entry points accept `-h` / `--help`; replay subcommands have their own help. Frequencies are MHz for receiver.py and Hz for waveform metadata. Sample rates are samples per second.

## receiver.py — live acquisition and offline IQ ingestion

`python receiver.py [options]`

| Option | Default | Purpose |
|---|---|---|
| `--version` | — | Print version and exit |
| `--uri URI` | ip:192.168.50.10 | IIO device URI |
| `--center MHz` | 95.7 | RX tuning center |
| `--rate SAMPLES` | 3000000 | Sample rate, at least 600000 |
| `--buffer SAMPLES` | 65536 | Acquisition buffer, at least 4096 |
| `--gain DB` | 64 | Manual RX1 gain |
| `--agc` | off | Slow-attack automatic gain control |
| `--stations MHz [MHz ...]` | automatic channel grid | Explicit station centers |
| `--discover` | off | Select occupied channels from initial spectral probe |
| `--threshold DB` | 10 | Discovery threshold relative to estimated spectral floor |
| `--scan` | off | Repeat overlapping full-band tuning windows |
| `--dwell SECONDS` | 30 | Positive scan-window dwell |
| `--full-band` | off | Experimental fixed 98 MHz / 24 MSPS capture; overrides center and rate |
| `--dual-rx` | off | Enable both compatible RX channels |
| `--gain2 DB` | RX1 gain | Manual RX2 gain |
| `--antenna-mode {rx1,rx2,split,best}` | best | Select RX1, RX2, alternate stations, or initial strongest spectral measurement |
| `--channelizer {auto,pfb,native,ddc}` | auto | Automatic selection, Python filter bank, native filter bank, or independent downconversion |
| `--redsea PATH` | redsea | Decoder executable |
| `--rds` | off | European RDS instead of default North American RBDS |
| `--no-fec` | off | Disable decoder forward error correction |
| `--rds2` | off | Experimental additional Redsea streams |
| `--loctable DIR` | none | Regional location table directory; repeatable |
| `--catalog PATH` | none | Imported event catalog JSON |
| `--resolution-dir DIR` | resolution-mappings | Verified mapping input directory |
| `--db PATH` | rds.sqlite | SQLite archive; :memory: disables persistent resolver |
| `--iq-file PATH` | none | Raw little-endian complex64 input; '-' reads stdin |
| `--record PATH` | none | Create normalized CF32 recording plus JSON sidecar; exclusive creation |
| `--port PORT` | 8080 | HTTP listener port |
| `--bind ADDRESS` | 127.0.0.1 | HTTP listener address |
| `--rf-fps N` | 15 | FFT production cadence, 1–30 Hz |
| `--rf-adaptive` | off | Reduce visualization cadence when acquisition falls behind |

Constraints: scanning cannot be combined with explicit stations, replay or recording. Full-band mode cannot be combined with scanning or IQ replay. Dual-RX recording and replay are unsupported. Fixed-window station centers must be within half the sample rate minus 150 kHz of center. Redsea is required even for IQ replay. Both RX chains share tuning and sample rate. The full-band mode is transport-limited. Do not expose the unauthenticated HTTP listener to untrusted networks.

### Examples

```bash
python receiver.py --center 95.7 --stations 95.7 --rate 1200000 --channelizer ddc --agc
python receiver.py --scan --dwell 90 --discover --agc --channelizer auto
python receiver.py --iq-file capture.cf32 --center 95.7 --rate 1200000 --stations 95.7
```

## benchmark.py — channelizer throughput

| Argument | Default | Meaning |
|---|---|---|
| --rate | 3000000 | Input sample rate |
| --blocks | 20 | Number of benchmark buffers |
| --buffer | 65536 | Samples per buffer |

`python benchmark.py --rate 3000000` measures DSP throughput, not radio or browser performance.

## catalog.py — import an event catalog

`python catalog.py SOURCE OUTPUT [--minimum N]`

SOURCE is a local HTML event table or CSV with code and description columns. OUTPUT is JSON. The minimum unique entry count defaults to 1000. A small curated test catalog requires an explicitly lower minimum. The script does not retrieve the source itself.

## fixture.py — deterministic synthetic fixtures

`python fixture.py OUTPUT [--rate N] [--seconds N] [--format bits|iq]`

Defaults: 3000000 samples/s, 5 seconds, iq. Generates fixed synthetic station fixtures for regression testing; bits is textual binary data. Does not activate a radio.

## physical.py — offline reference demodulation

`python physical.py IQ --rate N [--output PATH]`

IQ is normalized little-endian complex64 data; rate is required. Output defaults to physical-report.json. The reference decoder reports recovered symbols, timing/phase estimates, CRC-validated groups, constellation and eye data. Import the report into Replay Lab. This is not a live tracking decoder.

## public_feed.py — archive external traffic snapshots

`python public_feed.py --source NAME (--url HTTPS_URL | --file PATH) [--db PATH] [--interval SECONDS]`

Source label and exactly one input are required. Input must be a GeoJSON FeatureCollection. Database defaults to rds.sqlite. Interval defaults to zero (one import); continuous polling requires HTTPS and at least 60 seconds. Input is limited to 20 MB. Public observations are independent aggregate evidence, not verified encrypted-location mappings.

## replay.py — offline experiment management

Subcommands: edit, render, crc, synthetic. Use `python replay.py SUBCOMMAND --help` for parser help.

### edit INPUT OUTPUT

INPUT and OUTPUT are experiment JSON files. Operations apply to a separate project, preserving original captured words.

| Option | Default | Purpose |
|---|---|---|
| --event-from | unset | Original event field selector |
| --event-to | unset | Replacement test event field |
| --pi | unset | Hexadecimal programme identifier |
| --repeat | 1 | Sequence repetition |
| --drop | unset | One group type, 0A through 15B |
| --ps | unset | Programme Service text replacement |
| --rt | unset | RadioText replacement |

Event transformations are limited to recognized application context. Use synthetic laboratory datasets for validation.

### render INPUT OUTPUT

| Option | Default | Purpose |
|---|---|---|
| --format | iq | bits, wav or iq |
| --rate | 1200000 | Sample rate |
| --seconds | unset | Optional waveform duration |
| --center | 95700000 | Center frequency metadata, Hz |
| --noise | 0 | Synthetic multiplex noise amplitude |
| --offset | 0 | Synthetic FM frequency offset, Hz |
| --audio | 0 | Synthetic audio amplitude |

IQ output uses CF32 little-endian and a JSON sidecar. A .sigmf-data suffix additionally generates SigMF metadata. WAV is mono signed 16-bit multiplex. Bits output is textual encoded groups. Original RF arrival timing is not reproduced.

### crc INPUT

Validate a textual bitstream and print JSON analysis to stdout.

### synthetic OUTPUT

Optional --pi (hex, default A123), --ps (default LAB TEST), --rt (default Synthetic laboratory test). Produces a synthetic experiment JSON with PS and RadioText groups.

## lab_tx.py — local isolated laboratory playback utility

Accepts positional IQ recording and options --uri, --rate, --center, --seconds, --gain, --channel, --shielded-lab, plus --help. The rate and center can come from a matching sidecar; duration and explicit laboratory acknowledgement are required. This hardware utility is deliberately not exposed through the unauthenticated HTTP interface. Consult its local help and the laboratory's RF authorization and isolation procedures before operation. Hardware behavior and cleanup are not independently validated on a physical device.

## Other entry points

- `make`: build libpfb.so with CXX (default c++) and CXXFLAGS (default -O3 -std=c++17 -Wall -Wextra).
- `make test`: run Python unittest discovery.
- `make clean`: remove native library.
- `scripts/install-leaflet.sh`: no arguments; downloads pinned Leaflet 1.9.4 JavaScript, CSS and license into vendor/.
- `python -m unittest -v`: run regression tests; optional module names select subsets.
- `deploy/pluto-rds.service`: example systemd service; review paths, account, hardware URI and arguments before installation.
- `gnuradio_sink.py`: importable GNU Radio sync block, not a standalone CLI. RDSObservatorySink(center=95.7, rate=3000000, port=8080, db='rds.sqlite', scale=1.0, extra_args=()) forwards complex samples to receiver.py via stdin; extra_args are receiver options.

See the [source map](source-map.md) for internal modules and browser scripts.
