<p align="center"><img src="assets/hero.svg" alt="MPXLab — Observe, Decode, Dissect, Experiment" width="100%"></p>

# MPXLab

**The open FM broadcast protocol laboratory.**

MPXLab is an experimental software-defined radio instrument for observing FM broadcasts, interpreting their digital subcarriers, and investigating the relationship between RF signals and structured application data. It combines multichannel reception, accelerated visualization, protocol dissection and reproducible offline experiments in one browser-based workspace.

Originally developed as Pluto RDS Observatory, the platform targets ADALM-Pluto and supports recorded complex IQ input.

## See it in operation

![Live spectrum and waterfall](assets/screenshots/rf-spectrum.jpg)

*Actual 95.7 MHz reception, November 29, 2026: Graphite theme, Thermal waterfall, WebGL2 worker rendering at 13.7 FPS, 2.96 observed MSPS, 4,191 groups and zero dropped decoder buffers at capture time. These are snapshot measurements, not sustained benchmarks.*

| Packet analysis | Traffic analysis |
| --- | --- |
| ![Packet workbench](assets/screenshots/packet-workbench.jpg) | ![Traffic events](assets/screenshots/traffic-events.jpg) |

[Full reception gallery and evidence notes](docs/screenshots.md).

## Capabilities

| Layer | Features |
| --- | --- |
| Observe | Multichannel FM acquisition, dual RX on compatible hardware, swept band survey, WebGL2 spectrum and waterfall |
| Decode | Redsea RDS/RBDS backend, native C++ polyphase channelizer, ODA discovery, ALERT-C analysis |
| Dissect | Corrected-word inspection, linked bit fields, independent PS/RadioText reconstruction, service signaling |
| Experiment | Filtered capture exports, offline experiment projects, synthetic IQ, independent offline CRC and symbol analysis |
| Operate | Browser configuration, appearance themes, SQLite archive, catalog management, REST and Prometheus endpoints |

## Quick start

On DragonOS or a compatible Debian/Ubuntu system, install the system dependencies and Redsea as described in the [installation guide](docs/quickstart.md).

```sh
git clone https://github.com/interrupt21h/MPXLab.git
cd MPXLab
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
make
python receiver.py --uri ip:192.168.50.10 --center 95.7 --stations 95.7 --rate 1200000 --channelizer ddc --agc
```

Open http://127.0.0.1:8080. Replace the example URI with your radio's address. Close other SDR clients first. For remote browser rendering use SSH forwarding rather than exposing the unauthenticated service.

## Documentation

- [Installation and first capture](docs/quickstart.md)
- [Architecture and evidence model](docs/architecture.md)
- [Command-line reference](docs/cli.md)
- [Live reception gallery](docs/screenshots.md)
- [Release history and detailed API notes](docs/release-history.md)
- [Roadmap](docs/roadmap.md)
- [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## Validation and limitations

Run `make && python -m unittest -v`. The historical v11 build reported 55 passing tests and two skipped Redsea integration tests. Current CI status should be checked separately in [Actions](https://github.com/interrupt21h/MPXLab/actions).

Actual screenshots demonstrate live reception and US ALERT-C discovery, not geographic location accuracy or physical TX validation. Full-band simultaneous acquisition is transport-limited; the swept survey is recommended for stock Pluto. Dual RX shares one LO. RF levels are relative, not calibrated. Original on-air checkwords are not available from Redsea's corrected-word output. Location mapping requires verified compatible data; the project does not recover commercial service keys. Laboratory transmission requires an isolated authorized setup; see the security guidance.

## Upstream projects and references

[PyADI-IIO](https://github.com/analogdevicesinc/pyadi-iio) · [Redsea](https://github.com/windytan/redsea) · [NumPy](https://numpy.org/) · [SciPy](https://scipy.org/) · [SigMF](https://sigmf.org/)

MPXLab is an experimental research instrument, not a certified broadcast or navigation system.
