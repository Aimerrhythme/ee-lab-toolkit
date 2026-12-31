# Sample provenance

These CSVs are synthetic and contain no student or facility records. Each is an unmodified copy of `datasets/<name>/data.csv` at [ee-open-data-samples, revision ce400b4](https://github.com/Aimerrhythme/ee-open-data-samples/tree/ce400b495a60fda67847d1b708b675661884a137/datasets). See [the original license and teaching notice](LICENSE).

| File | What it contains | Source and generation notes |
|---|---|---|
| [harmonic-waveform.csv](harmonic-waveform.csv) | 1,280 current samples at 6.4 kHz | [Harmonic current](https://github.com/Aimerrhythme/ee-open-data-samples/tree/ce400b495a60fda67847d1b708b675661884a137/datasets/harmonic-waveform) |
| [pv-daily.csv](pv-daily.csv) | 96 intervals for each of three weather scenarios | [PV array](https://github.com/Aimerrhythme/ee-open-data-samples/tree/ce400b495a60fda67847d1b708b675661884a137/datasets/pv-daily) |
| [load-daily.csv](load-daily.csv) | 96 intervals for each of three consumer types | [Load profiles](https://github.com/Aimerrhythme/ee-open-data-samples/tree/ce400b495a60fda67847d1b708b675661884a137/datasets/load-daily) |

The snapshots let the examples run offline. From the toolkit root, use `python labs/run_labs.py --data ../ee-open-data-samples/datasets` or `addpath('labs'); run_labs('../ee-open-data-samples/datasets')` with a separate checkout of the source. Both commands read the original column names and units. MATLAB checks the reference numbers for the version linked above.
