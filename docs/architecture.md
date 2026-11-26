# Architecture

MPXLab separates acquisition, channelization, decoder workers, analysis and presentation.

```mermaid
flowchart LR
    SDR[PlutoSDR or IQ recording] --> ACQ[Acquisition]
    ACQ --> PFB[Native or NumPy polyphase channelizer]
    ACQ --> FFT[Asynchronous RF FFT]
    PFB --> FM[FM discriminator]
    FM --> RED[Redsea workers]
    RED --> DB[(SQLite capture archive)]
    DB --> ANALYSIS[Protocol and application analysis]
    DB --> EXPORT[Filtered capture exports]
    FFT --> WS[Binary WebSocket]
    WS --> UI[Browser RF renderer]
    ANALYSIS --> UI
    EXPORT --> LAB[Offline experiment and replay lab]
```

## Signal path

Each selected FM carrier is translated and filtered to an independent complex baseband stream. A phase discriminator recovers the multiplex, including the 57 kHz Radio Data System (RDS) subcarrier. Redsea performs live physical-layer decoding. Independent application dissectors analyze recovered data words and maintain station-specific assembly state.

RF visualization is separate from group decoding. The asynchronous FFT worker keeps recent observations, and the WebSocket renderer uses acknowledgement-based backpressure. Visualization may drop frames rather than accumulate stale data.

## Evidence model

Original groups remain immutable. Derived traffic candidates, catalog enrichment and verified location mappings are distinguishable from raw decoder output. The live decoder does not expose original transmitted checkwords; regenerated checkwords belong to the experiment dataset.

## Hardware constraints

Two receive chains on compatible Pluto hardware share one tuning oscillator and sample rate. A swept band mosaic is not a simultaneous 20 MHz capture. Transport throughput can be considerably lower than nominal ADC capability. Relative signal measurements are not calibrated RF power.

## Verification boundaries

Synthetic regression tests and an offline reference demodulator cover portions of the processing chain. Live Redsea compatibility, browser performance and physical hardware behavior must be tested on the target system.
