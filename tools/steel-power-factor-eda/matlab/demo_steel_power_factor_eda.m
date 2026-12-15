% Demo: run from the matlab/ folder.
here = fileparts(mfilename('fullpath'));
data = fullfile(here, '..', 'examples', 'data', 'steel_sample.csv');
out = fullfile(here, '..', 'examples', 'output');
if ~exist(out, 'dir'), mkdir(out); end
res = steel_power_factor_eda(data, 0.90, fullfile(out, 'steel_power_factor_eda_demo_matlab.csv'), ...
    fullfile(out, 'steel_power_factor_eda_demo_matlab.png'));
disp(['saved: ' out]);
