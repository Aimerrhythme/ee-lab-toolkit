% DEMO_PV_IR_METADATA_EXPLORER  Run from the matlab/ folder.
here = fileparts(mfilename('fullpath'));
data = fullfile(here, '..', 'examples', 'data', 'ir_synth');
out = fullfile(here, '..', 'examples', 'output', 'pv_ir_metadata_explorer_matlab');
if ~exist(out, 'dir'), mkdir(out); end
res = pv_ir_metadata_explorer(data, 'output_dir', out);
disp(['saved: ' out]);
