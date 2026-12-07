# Fahrraddiebstahl in Berlin – Historical Data

- The data at https://www.polizei-berlin.eu/Fahrraddiebstahl/Fahrraddiebstahl.csv only cover the current and previous year.
- The earliest capture on archive.org for this URL is from 2025. The data in this capture go back to January 2024.
- On https://github.com/janlemcke/Fahrraddiebstahl you can find the old location of the data: https://www.internetwache-polizei-berlin.de/vdb/Fahrraddiebstahl.csv
- For this URL there are the following captures on archive.org:
  - https://web.archive.org/web/20211017105456/https://www.internetwache-polizei-berlin.de/vdb/Fahrraddiebstahl.csv
  - https://web.archive.org/web/20230113/https://www.internetwache-polizei-berlin.de/vdb/Fahrraddiebstahl.csv
  - https://web.archive.org/web/20240219144856/https://www.internetwache-polizei-berlin.de/vdb/Fahrraddiebstahl.csv
  - https://web.archive.org/web/20240220/https://www.internetwache-polizei-berlin.de/vdb/Fahrraddiebstahl.csv
- I also found a version from 2022-02-22 on kaggle.com: https://www.kaggle.com/datasets/staefff/stolen-bike-report-berlin
- I also had a locally saved version from 2024-03-13.
- This covers everything from 2020-01-01 – 2024-12-31: 106937 entries.
- There is a make target in the [Makefile](../../Makefile) that combines all CSV files in `data/historical`, removes duplicates and outputs to `data/temp/historical.csv`.