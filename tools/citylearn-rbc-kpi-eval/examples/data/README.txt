SYNTHETIC CityLearn-style multi-building hourly data for teaching.
Long format, one row per (hour, building): hour, building_id, non_shiftable_load (kWh), solar_generation (kWh), electricity_pricing (currency/kWh), carbon_intensity (kgCO2/kWh).
14 days x 24 h x 4 buildings (Building_1..Building_4; Building_4 has no PV) = 1344 rows.
Time-of-use tariff: valley 0.30 (23:00-07:00), flat 0.70 (07:00-17:00), peak 1.10 (17:00-23:00).
Not CityLearn data and not downloaded from the CityLearn project. Seed 20261222.
