# EE Lab Toolkit

**Explore power engineering with the same synthetic measurements in Python and MATLAB.** Read a current waveform, estimate energy from solar power, or compare two ways to fit a daily demand curve.

[中文与完整工具列表](README.md) · [Source data and license](labs/data/README.md) · [Suggestions and bug reports](https://github.com/Aimerrhythme/ee-lab-toolkit/issues)

## Start in your browser

**Try now** opens an interactive experiment without an account. Adjust the settings and download a notebook with your choices. To run the original Python code online, select **Colab** and choose **Runtime → Run all**. Google Colab may ask you to sign in. Each notebook includes the samples and Python code. It works without Git or a separate data download. See the [reference implementations and CSVs](https://github.com/Aimerrhythme/ee-lab-toolkit/tree/467e163b30ca32f9babcaaa27d6f5ebbc90865d3). You can also open the saved output on GitHub without executing code.

| Lab | Experiment | Run | Preview |
| --- | --- | --- | --- |
| 01 | Measure current distortion, then remove one harmonic mathematically | [Try now](https://aimerrhythme.github.io/Yiding.github.io/labs/#harmonics) · [Colab](https://colab.research.google.com/github/Aimerrhythme/ee-lab-toolkit/blob/main/notebooks/01-harmonics.ipynb) | [Notebook](notebooks/01-harmonics.ipynb) |
| 02 | Estimate the energy lost to clouds over a day | [Try now](https://aimerrhythme.github.io/Yiding.github.io/labs/#solar) · [Colab](https://colab.research.google.com/github/Aimerrhythme/ee-lab-toolkit/blob/main/notebooks/02-solar.ipynb) | [Notebook](notebooks/02-solar.ipynb) |
| 03 | Compare a polynomial and a small neural network at the evening peak | [Try now](https://aimerrhythme.github.io/Yiding.github.io/labs/#load) · [Colab](https://colab.research.google.com/github/Aimerrhythme/ee-lab-toolkit/blob/main/notebooks/03-load-fit.ipynb) | [Notebook](notebooks/03-load-fit.ipynb) |

## Run locally

### Python 3.10 or later

```bash
git clone https://github.com/Aimerrhythme/ee-lab-toolkit.git
cd ee-lab-toolkit
python -m venv .venv
```

Activate the environment with `source .venv/bin/activate` on macOS or Linux, or `.\.venv\Scripts\Activate.ps1` in Windows PowerShell. Then run

```bash
python -m pip install "numpy>=1.24" "matplotlib>=3.7"
python labs/run_labs.py
```

The [runner](labs/run_labs.py) writes three figures to `labs/output/`. It reads bundled CSVs, so no account, network connection or additional data download is needed after setup. With Jupyter installed, open the notebooks from this checkout for the same offline path.

### MATLAB R2021b or later

From the toolkit root, run the following in MATLAB. No additional toolbox is needed for these three labs.

```matlab
addpath('labs')
run_labs
[wave, pv, fit] = run_labs();
disp(wave.thd_percent)
disp(pv.cloudy.energy_kwh)
disp(fit.dnn_rmse)
```

The first call opens the figures. The second returns the results as structures. [Inspect the MATLAB runner](labs/run_labs.m).

## Lab 01 · Find the dominant harmonic

The 50 Hz record has 1,280 samples. The data logger rounds timestamps to microseconds, so adjacent intervals alternate between 156 and 157 μs. The parser checks the entire grid before reconstructing a 6,400 Hz sampling rate. With orders 2–7, the current THD is **24.72%**. The fifth harmonic alone is about 20% of the fundamental.

![Two cycles of current next to harmonic amplitudes with a dominant fifth harmonic](docs/results/harmonics.png)

[Tool](tools/fft-thd/) · [Data card](https://github.com/Aimerrhythme/ee-open-data-samples/tree/main/datasets/harmonic-waveform) · [THD equations](https://github.com/Aimerrhythme/ee-cheatsheets/blob/main/sheets/thd.md) · [LC filter simulation](https://github.com/Aimerrhythme/ee-sim-case-cards/tree/main/cases/lc-harmonic-filter)

**Try it.** Change the harmonic removed in the notebook. Compare the ideal subtraction with the response of a tuned branch in the separate circuit example. The circuit uses a different spectrum.

## Lab 02 · Compare three solar days

The same 500 kW array gives **3,794.52 kWh** in the sunny scenario, **2,155.85 kWh** in the cloudy one and **872.89 kWh** under overcast skies. The series are alternative scenarios and should be evaluated separately.

![Three PV output curves and their daily energy totals](docs/results/solar.png)

[Tool](tools/pv-daily-features/) · [Data card](https://github.com/Aimerrhythme/ee-open-data-samples/tree/main/datasets/pv-daily) · [MPPT simulation](https://github.com/Aimerrhythme/ee-sim-case-cards/tree/main/cases/pv-mppt-po) · [PV forecasting brief](https://github.com/Aimerrhythme/ee-ai-teaching-briefs/tree/main/works/2026-12-16-pvlib-hybrid-pv-ml)

**Try it.** Compare 15-minute and 60-minute ramps. How does a longer window change the steepest visible rise?

## Lab 03 · Fit one day of demand

On the 96 residential samples, the polynomial gave **45.10 kW** root mean square error. The eight-unit network gave **25.31 kW** in a Windows Python run and **25.17 kW** in MATLAB R2025a. Numerical libraries can diverge slightly over 2,000 training steps. Both scores describe the data used to fit the models. Testing a forecast requires later, unseen observations.

![Residential load samples, fitted polynomial and neural network, and their residuals](docs/results/load-fit.png)

[Tool](tools/load-curve-dnn-fit/) · [Data card](https://github.com/Aimerrhythme/ee-open-data-samples/tree/main/datasets/load-daily) · [Longer series](https://github.com/Aimerrhythme/ee-open-data-samples/tree/main/datasets/temperature-load) · [Load forecasting notes](https://github.com/Aimerrhythme/ee-ai-reading-notes/blob/main/notes/2026/2026-W44-load-forecast-llm.md)

**Try it.** Switch to commercial demand and check the error at the measured peak. Does a lower error across all samples also improve the estimate at the peak?

## Explore the rest of the toolkit

The [tool index](README.md#tool-index) links to each lab's Python and MATLAB implementations, input conventions, reproducible example and tests. The detailed lessons are written primarily in Chinese. To work with the wider collection, install the dependencies and run the tests from the root.

```bash
python -m pip install -r requirements.txt
python -m pytest -q
```

Some extra integrations use `pvlib`, `pandapower` or `shap`. Their checks are skipped when those packages are absent. See [contribution guidelines](CONTRIBUTING.md) and the [MIT license](LICENSE). These synthetic exercises are for learning and classroom discussion.
