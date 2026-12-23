% Demo: early-cycle dQ(V) features on the shared synthetic multi-cell CSV.
here = fileparts(mfilename('fullpath'));
csv = fullfile(here, '..', 'examples', 'data', 'synthetic_dqv_cells.csv');
out = fullfile(here, '..', 'examples', 'output', 'battery_dqv_feature_extract_matlab');
res = battery_dqv_feature_extract(csv, 'output_dir', out);
fprintf('saved: %s\n', out);
