# ETF local demo

**Double-click `index.html` in this folder.** Open it in your web browser. The browser only needs that one file. It works offline and includes all sample prices, calendars and model values.

The ETF names are real. The prices and trading volumes are simulated. The last day in the sample is 23 Dec 2026. You can try the demo at any time.

> **Who built this demo?** I asked ChatGPT to create an offline demo of my ETF pipeline. ChatGPT (OpenAI) designed the interface, wrote all the demo code and tests, generated the sample data and trained the demo model.

## Try it in your browser

1. On **Forecasts**, select a row under **All forecasts**. The green line shows closing prices. The orange dot shows the estimated next opening price.
2. Choose **10D**, **20D** or **50D** to change the number of trading days. Move the pointer over the chart or focus it and use the arrow keys to see prices.
3. Choose **See model inputs** to inspect the 27 values calculated from the last 21 trading days.
4. Open **Backtest** and select an ETF. Compare 30 earlier forecasts for that ETF with the sample openings. **All ETFs** shows 150 comparisons. The baseline assumes the next opening price will equal the last closing price.
5. Open **Pipeline**. Select **Bronze** and then **Excluded 7**. Five rows are older copies, one has a negative trading volume and one has an invalid high price. Select **Silver** to see the 255 clean rows. Select **Gold** for the five forecasts.
6. Click **Export CSV** to download the current table. If you have applied a filter, the CSV contains just those rows. The file goes to your browser's download folder unless you choose another location.

## Check your results

| ETF | Next trading day | Estimated open |
| --- | --- | ---: |
| CNDX.AS | 24 Dec 2026 | 1,109.01 EUR |
| EMIM.AS | 24 Dec 2026 | 56.10 EUR |
| ETFBM40TR.WAR | 28 Dec 2026 | 150.62 PLN |
| ETFBW20TR.WAR | 28 Dec 2026 | 92.67 PLN |
| SXR8.XETRA | 28 Dec 2026 | 677.45 EUR |

The dates come from the sample exchange calendars. Two funds trade in Amsterdam. The other three trade in Warsaw or on Xetra. Each market can have different days off.

## Optional Python version

If you want to work with CSV files, use Python 3.10 or later. No extra packages are needed. Keep `index.html` next to `run_demo.py`. Open a terminal in the **parent folder of `demo`**.

| System | Run the demo | Run the six tests |
| --- | --- | --- |
| Windows | `py -3 demo/run_demo.py` | `py -3 demo/test_demo.py` |
| macOS, Linux or WSL | `python3 demo/run_demo.py` | `python3 demo/test_demo.py` |

The first command prints five forecasts and saves four files in `demo/output/`. The second command should finish with **OK**.

| File | Rows | Contents |
| --- | ---: | --- |
| `bronze.csv` | 262 | All sample rows and the quality check for each row |
| `silver.csv` | 255 | The latest valid row for each ETF and trading day |
| `forecasts.csv` | 5 | Next trading day, previous close, estimated opening price and percentage change |
| `backtest.csv` | 150 | Earlier estimates, known sample openings and percentage errors |

Running the demo again replaces those four files. To use a different folder, add `--out my-results` to the run command.

## Troubleshooting

- **I see code.** Extract the ZIP first. Right-click the local `index.html` file, choose **Open with** and pick a browser. Enable JavaScript.
- **I cannot find the demo folder.** Open the extracted project folder that contains the main README. You should see the `demo` folder next to it.
- **Python is missing.** Use the browser version. It calculates the same forecasts.
- **A spreadsheet shows one column.** Import the file as CSV and choose a comma as the separator and a period as the decimal mark.

## How it works

The browser and Python read the same sample from `index.html`. The file includes the trained model’s decision trees. JavaScript uses those trees to calculate prices in the browser without running Python.

Each version checks the prices, selects the latest valid records, calculates the 27 inputs used in notebook 14 and runs an example HistGradientBoosting model. The model estimates the overnight change in basis points. The demo calculates the opening price as `last close × (1 + change / 10,000)`.

The price generator uses fixed random seeds so the example can be repeated. It makes part of the change between one day’s close and the next day’s open depend on the previous day’s price movement. It also adds random variation. This pattern is part of the simulation. The results cannot tell you how well the model predicts real market prices.

The model learned from 956 synthetic examples with target dates through 30 Oct 2026. Each backtest forecast uses the 21 sessions ending before the opening it predicts. The backtest reports the mean absolute percentage error.

The demo illustrates the ETF pipeline locally. It uses no private model archive, market data feed, cloud service, Airflow scheduler or live trading account.

### Optional sample rebuild for maintainers

Skip this step to view the demo or run the tests. The sample is already included.

To change the sample, work in a separate copy and use an isolated Python 3.12 environment. The builder was tested with scikit-learn 1.8.0, NumPy 2.3.5, SciPy 1.17.0 and threadpoolctl 3.6.0. It uses scikit-learn's internal tree format and checks the version. Run the following commands from the parent folder of `demo` with that environment active. Installing packages requires internet access.

~~~bash
python -m pip install scikit-learn==1.8.0 numpy==2.3.5 scipy==1.17.0 threadpoolctl==3.6.0
python demo/build_sample.py
python demo/test_demo.py
~~~

The builder generates synthetic data with fixed seeds, fits the example model and checks all 155 predictions against scikit-learn. It replaces the embedded sample in `index.html`. If you change the data or model, review the expected results, preview image and tests before sharing.
