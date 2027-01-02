Synthetic classroom sample. NOT real Open Power System Data (OPSD) and not
copied or downloaded from OPSD. Only the column names mimic the OPSD hourly
singleindex file so the same code can read a real file later.

opsd_like_hourly.csv  (1344 rows = 56 days x 24 h)
  utc_timestamp                        UTC time, e.g. 2019-07-01T22:00:00Z
  cet_cest_timestamp                   local clock, e.g. 2019-07-02T00:00:00+02:00
  XX_load_actual_entsoe_transparency   load (MW), imaginary region "XX"
  XX_solar_generation_actual           solar generation (MW)
  XX_wind_generation_actual            wind generation (MW)

  Four 14-day blocks: 2019-01-01..14, 04-01..14, 07-01..14, 10-01..14.
  No DST change inside a block. Integer MW values.
  Regenerate with: python examples/make_data.py  (fixed seed 20270102)
