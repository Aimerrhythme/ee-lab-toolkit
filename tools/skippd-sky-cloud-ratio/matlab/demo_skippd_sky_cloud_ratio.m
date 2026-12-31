% Demo: sky-image red-blue ratio cloud fraction and PV ramp features.
here = fileparts(mfilename('fullpath'));
manifest = fullfile(here, '..', 'examples', 'data', 'manifest.csv');
power = fullfile(here, '..', 'examples', 'data', 'pv_power.csv');
out = fullfile(here, '..', 'examples', 'output', 'skippd_sky_cloud_ratio_matlab');
res = skippd_sky_cloud_ratio(manifest, power, 'rbr_threshold', 0.6, 'output_dir', out);
fprintf('saved: %s\n', out);
