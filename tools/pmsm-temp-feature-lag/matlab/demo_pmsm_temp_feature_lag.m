% DEMO_PMSM_TEMP_FEATURE_LAG  Run from the matlab/ folder.
here = fileparts(mfilename('fullpath'));
data = fullfile(here, '..', 'examples', 'data', 'pmsm_bench_synth.csv');
out = fullfile(here, '..', 'examples', 'output', 'pmsm_temp_feature_lag_matlab');
if ~exist(out, 'dir'), mkdir(out); end
res = pmsm_temp_feature_lag(data, 'output_dir', out);
disp(['saved: ' out]);
