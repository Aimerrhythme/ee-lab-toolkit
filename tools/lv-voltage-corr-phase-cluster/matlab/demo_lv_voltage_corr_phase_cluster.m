% Demo: voltage-correlation matrix and phase clustering on the shared synthetic LV meter data.
here = fileparts(mfilename('fullpath'));
csv = fullfile(here, '..', 'examples', 'data', 'synthetic_lv_voltage.csv');
labels = fullfile(here, '..', 'examples', 'data', 'synthetic_lv_phase_labels.csv');
out = fullfile(here, '..', 'examples', 'output', 'lv_voltage_corr_phase_cluster_matlab');
res = lv_voltage_corr_phase_cluster(csv, 'labels_csv', labels, 'n_clusters', 3, 'output_dir', out);
fprintf('saved: %s\n', out);
