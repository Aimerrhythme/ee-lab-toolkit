synthetic_lv_voltage.csv and synthetic_lv_phase_labels.csv are SYNTHETIC (examples/make_data.py, seed 20261224).
They are not real smart-meter readings and contain no customer information.
synthetic_lv_voltage.csv: timestamp + 30 user voltage columns U01..U30 (V), 288 rows, 15-min steps over 3 days from 2026-12-01 00:00.
synthetic_lv_phase_labels.csv: user_id, archive_phase (A x12, B x10, C x8). U06 (archive A) and U21 (archive B) carry an extra neighbouring-phase fluctuation.
