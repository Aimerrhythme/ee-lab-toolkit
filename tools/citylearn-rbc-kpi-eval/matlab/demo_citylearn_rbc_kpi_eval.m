% DEMO_CITYLEARN_RBC_KPI_EVAL  Run from the matlab/ folder.
here = fileparts(mfilename('fullpath'));
data = fullfile(here, '..', 'examples', 'data', 'citylearn_style_synth.csv');
out = fullfile(here, '..', 'examples', 'output', 'citylearn_rbc_kpi_eval_matlab');
if ~exist(out, 'dir'), mkdir(out); end
res = citylearn_rbc_kpi_eval(data, 'output_dir', out); %#ok<NASGU>
disp(['saved: ' out]);
