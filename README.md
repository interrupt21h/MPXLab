# MPXLab

![MPXLab identity](assets/logo.svg)

**The Open FM Broadcast Protocol Laboratory**

*Observe · Decode · Dissect · Experiment.*

MPXLab is an experimental software-defined radio (SDR) platform for investigating the structured information carried by FM broadcasts. It combines multichannel reception, digital signal processing, accelerated RF visualization, graphical protocol dissection, historical analysis and reproducible laboratory experiments.

Initially developed for ADALM-Pluto, the architecture separates RF acquisition, channelization, protocol decoding, persistence and browser visualization.

## Project status

The existing development release is v11.0. The initial GitHub publication is being staged; this repository is not yet a complete installable distribution. The project identity and architecture documentation are published. The complete software tree and generated artwork are prepared separately and have not yet been pushed.

## Capabilities of the development release

| Observe | Decode | Dissect | Experiment |
| --- | --- | --- | --- |
| Wideband spectrum and waterfall | RDS/RBDS via Redsea | Interactive corrected-word inspection | Filtered capture exports |
| Native C++ polyphase FFT channelization | PS and RadioText assembly | ODA identification | Synthetic waveform generation |
| Full-band spectral surveys | ALERT-C traffic analysis | Bit-field diagrams and integrity checks | Offline reference decoding |
| Dual-RX comparative measurements | Catalog and location mapping | Historical packet inspection | Controlled laboratory replay |

## Live reception

[Real-world screenshot gallery and reception observations](docs/screenshots.md) documents the v11 interface, decoded US ALERT-C traffic and accelerated RF display.

## Engineering principles

- Preserve original observations independently of derived interpretations.
- Distinguish corrected data words from original transmitted checkwords.
- Keep unverified traffic locations separate from verified mappings.
- Prioritize uninterrupted reception over visualization frame rate.
- Test software with reproducible synthetic signals; report hardware verification separately.

## Requirements

Linux (including DragonOS), Python, NumPy, SciPy, PyADI-IIO, a compatible Redsea installation, and optionally a C++17 compiler for native channelization. The browser interface can run on a separate workstation.

## Limitations

This is experimental software, not a certified broadcast measurement instrument or navigation service. Full-band simultaneous capture depends on hardware transport throughput. Dual RX on compatible Pluto hardware shares the receive local oscillator. The offline reference decoder is not a replacement for a continuously tracking live demodulator. Physical SDR transmission is intended for authorized, isolated laboratory operation.

## Documentation

- [Installation and quickstart](docs/quickstart.md)
- [Command-line reference](docs/cli.md)
- [Architecture and evidence model](docs/architecture.md)
- [Development roadmap](docs/roadmap.md)

## License

The repository is publicly visible; a distribution license has not yet been selected.

## References

- [Analog Devices PyADI-IIO](https://analogdevicesinc.github.io/pyadi-iio/)
- [Redsea](https://github.com/windytan/redsea)
- [National Radio Systems Committee](https://www.nrscstandards.org/)
- [SigMF](https://sigmf.org/)

## Author

Scott Muller — [interrupt21h](https://github.com/interrupt21h)
