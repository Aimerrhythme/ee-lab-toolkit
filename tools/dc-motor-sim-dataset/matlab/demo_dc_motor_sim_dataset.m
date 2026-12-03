function demo_dc_motor_sim_dataset()
%DEMO_DC_MOTOR_SIM_DATASET Noisy DC motor step test with a load-torque step.
%   From this folder, call demo_dc_motor_sim_dataset. Outputs go to
%   examples/output/ (gitignored). Same summary lines as examples/run_demo.py.
    here = fileparts(mfilename('fullpath'));
    addpath(here);
    toolDir = fileparts(here);
    outDir = fullfile(toolDir, 'examples', 'output');
    r = dc_motor_sim_dataset('load_torque', 0.05, 'noise_i', 0.05, 'noise_w', 0.5, ...
        'seed', 7, ...
        'output_csv', fullfile(outDir, 'dc_motor_sim_demo_matlab.csv'), ...
        'output_png', fullfile(outDir, 'dc_motor_sim_demo_matlab.png'));
    fprintf('n_samples=%d\n', r.n_samples);
    fprintf('i_peak_clean=%.4f\n', r.i_peak_clean);
    fprintf('w_final_clean=%.4f\n', r.w_final_clean);
    fprintf('w_ss_noload_theory=%.4f\n', r.w_ss_noload_theory);
    fprintf('outputs in %s\n', outDir);
end
