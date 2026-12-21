% DEMO_MAGNET_STEINMETZ_BASELINE  Run from the matlab/ folder.
here = fileparts(mfilename('fullpath'));
data = fullfile(here, '..', 'examples', 'data', 'core_loss_synth.csv');
out = fullfile(here, '..', 'examples', 'output', 'magnet_steinmetz_baseline_matlab');
if ~exist(out, 'dir'), mkdir(out); end
res = magnet_steinmetz_baseline(data, 'output_dir', out); %#ok<NASGU>
disp(['saved: ' out]);
