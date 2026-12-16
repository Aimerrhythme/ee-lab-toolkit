% Demo: run from the matlab/ folder.
here = fileparts(mfilename('fullpath'));
data = fullfile(here, '..', 'examples', 'data', 'scada_dataset_synth.csv');
evinfo = fullfile(here, '..', 'examples', 'data', 'event_info_synth.csv');
out = fullfile(here, '..', 'examples', 'output');
if ~exist(out, 'dir'), mkdir(out); end
res = scada_normal_behavior_residual(data, evinfo, [], [], [], [], [], [], [], [], [], ...
    fullfile(out, 'scada_normal_behavior_residual_demo_matlab.csv'), ...
    fullfile(out, 'scada_normal_behavior_residual_demo_matlab.png'));
disp(['saved: ' out]);
