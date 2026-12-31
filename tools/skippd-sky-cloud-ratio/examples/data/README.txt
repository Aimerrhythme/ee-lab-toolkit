manifest.csv, pv_power.csv and images/*.png are SYNTHETIC (examples/make_data.py, seed 20261231).
They imitate a SKIPP'D-style pairing of upward sky images and PV power, but they are not downloaded from the Stanford SKIPP'D dataset and contain no real camera or plant records.

manifest.csv: timestamp, image. 97 frames, every 5 min from 2026-06-15 08:00 to 16:00.
pv_power.csv: timestamp, pv_power_kw. Power follows a clear-sky bell multiplied by (1 - 0.78 * cloud cover), with the cloud cover lagged by one 5 min step, plus small noise.
images/: 64x64 RGB PNG sky frames. Blue sky, a saturated sun disk, and white-gray cloud blobs whose number and size grow with the synthetic cloud cover.
