function demo_mcsa_sideband_spectrum()
%DEMO_MCSA_SIDEBAND_SPECTRUM Healthy vs broken-bar stator-current spectrum demo.
%   From this folder, call demo_mcsa_sideband_spectrum. The summary matches
%   examples/run_demo.py. Outputs go to examples/output/ (gitignored).
    here = fileparts(mfilename('fullpath'));
    addpath(here);
    toolDir = fileparts(here);
    outDir = fullfile(toolDir, 'examples', 'output');
    if ~exist(outDir, 'dir')
        mkdir(outDir);
    end
    result = mcsa_sideband_spectrum(fullfile(toolDir, 'examples', 'data', 'mcsa_stator_current.csv'), ...
        'f_supply', 50, 'poles', 4, 'window', 'hann', 'k_max', 2, ...
        'search_tol_hz', 0.6, 'threshold_db', -50, ...
        'output_csv', fullfile(outDir, 'mcsa_sideband_spectrum_demo_matlab.csv'), ...
        'output_png', fullfile(outDir, 'mcsa_sideband_spectrum_demo_matlab.png'), ...
        'show', false);
    disp(result.summary);
    fprintf('outputs in %s\n', outDir);
end
