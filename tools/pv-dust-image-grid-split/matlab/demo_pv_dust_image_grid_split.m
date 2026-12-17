% DEMO_PV_DUST_IMAGE_GRID_SPLIT  Run from the matlab/ folder.
here = fileparts(mfilename('fullpath'));
data = fullfile(here, '..', 'examples', 'data', 'pv_dust_synth');
out = fullfile(here, '..', 'examples', 'output');
if ~exist(out, 'dir'), mkdir(out); end
res = pv_dust_image_grid_split(data, ...
    'output_dir', fullfile(out, 'pv_dust_image_grid_split_matlab'), ...
    'output_png', fullfile(out, 'pv_dust_sample_grid_matlab.png'));
disp(['saved: ' out]);
