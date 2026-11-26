# MPXLab

![MPXLab identity](assets/logo.svg)

**The Open FM Broadcast Protocol Laboratory**

*Observe · Decode · Dissect · Experiment.*

MPXLab is an experimental software-defined radio (SDR) platform for investigating the digital information carried within FM broadcast signals. It brings multichannel reception, accelerated RF visualization, interactive protocol dissection, historical captures and reproducible signal experiments together in one browser-based laboratory.

<p align="center">
  <a href="docs/screenshots.md"><img src="assets/screenshots/rf-spectrum.jpg" alt="Actual MPXLab spectrum and waterfall showing a 3 MHz reception window centered at 95.7 MHz" width="640"></a>
</p>

*Live RF reception: 95.7 MHz center, 8,192 displayed FFT bins, WebGL2 worker rendering. See the [complete screenshot gallery](docs/screenshots.md). Images are reduced-resolution previews of actual application captures.*

## Capabilities

| Observe | Decode | Dissect | Experiment |
| --- | --- | --- | --- |
| Spectrum and waterfall | RDS/RBDS via Redsea | Interactive corrected-word inspection | Filtered capture exports |
| Native C++ polyphase FFT channelizer | PS and RadioText assembly | ODA identification | Synthetic waveform generation |
| Full-band spectral surveys | ALERT-C traffic analysis | Bit-field diagrams and integrity checks | Offline reference decoding |
| Dual-RX comparisons | Catalog and location mapping | Historical packet inspection | Controlled laboratory replay |

## Live reception

![Protocol laboratory](assets/screenshots/protocol-overview.jpg) ![Packet workbench](assets/screenshots/packet-workbench.jpg)

Actual North American FM reception on 26 November 2026 demonstrated RDS/ALERT-C service discovery and decoded traffic-event descriptions with encrypted location words. The RF workspace reported 23.5 FPS on an Intel UHD Graphics 630 renderer at the instant captured. Geographic location resolution is not established.

## Architecture

Initially developed for ADALM-Pluto, MPXLab separates acquisition, channelization, protocol interpretation, persistence and visualization.

```mermaid
flowchart LR
    SDR[SDR or IQ capture] --> DSP[Channelization and FM demodulation]
    SDR --> FFT[RF FFT]
    DSP --> DEC[Redsea and independent dissectors]
    DEC --> DB[(SQLite archive)]
    FFT --> UI[Browser workspaces]
    DB --> UI
    DB --> LAB[Offline experiments]
```

See [architecture and evidence model](docs/architecture.md).

## Quickstart

The v11.0 development release has been prepared separately; the source tree has not yet been imported into this repository. The following commands apply after source import.

Requires Linux, Python, NumPy, SciPy, PyADI-IIO, Redsea and optionally a C++17 compiler.

```bash
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
make
python receiver.py --uri ip:192.168.50.10 --center 95.7 --stations 95.7 --rate 1200000 --channelizer ddc --agc
```

Open http://127.0.0.1:8080. See the [installation guide](docs/quickstart.md) and [command-line reference](docs/cli.md) for prerequisites, tuning options and constraints.

## Documentation

- [Installation and quickstart](docs/quickstart.md)
- [Command-line reference](docs/cli.md)
- [Architecture and evidence model](docs/architecture.md)
- [Live reception gallery](docs/screenshots.md)
- [Development roadmap](docs/roadmap.md)
- [Contributing](CONTRIBUTING.md) and [security](SECURITY.md)

## Engineering principles and limitations

Original observations remain distinct from derived interpretations. Corrected data words are not original transmitted checkwords. Unverified traffic locations are not verified mappings. Visualization should not block decoding.

MPXLab is experimental, not a certified broadcast instrument or navigation service. Simultaneous full-band acquisition depends on hardware transport throughput. Dual RX on compatible Pluto hardware shares tuning. The offline reference decoder is not a live tracking demodulator. Physical transmission is intended for authorized isolated laboratory operation. The HTTP interface is not an authentication boundary.

## References

[PyADI-IIO](https://analogdevicesinc.github.io/pyadi-iio/) · [Redsea](https://github.com/windytan/redsea) · [NRSC](https://www.nrscstandards.org/) · [SigMF](https://sigmf.org/)

## Author and license

Scott Muller — [interrupt21h](https://github.com/interrupt21h). A distribution license has not yet been selected.
