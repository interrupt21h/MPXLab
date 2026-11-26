# Installation and first capture

> Publication staging: these instructions apply to the complete v11.0 source tree, which has not yet been imported into this repository.

On DragonOS or compatible Debian/Ubuntu:

```bash
sudo apt update
sudo apt install python3-venv python3-numpy python3-scipy python3-libiio libiio-utils git build-essential meson ninja-build libsndfile1-dev libliquid-dev nlohmann-json3-dev
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
make
```

Install a compatible [Redsea](https://github.com/windytan/redsea) release. Verify the hardware with `iio_info -u ip:192.168.50.10`; replace the example address with your device's URI. Close other applications using the Pluto receive buffer.

```bash
python receiver.py --uri ip:192.168.50.10 --center 95.7 --stations 95.7 --rate 1200000 --channelizer ddc --agc
```

Open http://127.0.0.1:8080. For a VM, use an SSH tunnel to render in the host browser. The web server is not an authentication boundary.

```bash
ssh -N -L 8080:127.0.0.1:8080 user@VM_ADDRESS
```

Run `make test` after source import. Hardware operation and browser performance require target-system verification.
