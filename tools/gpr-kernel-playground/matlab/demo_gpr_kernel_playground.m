function demo_gpr_kernel_playground()
%DEMO_GPR_KERNEL_PLAYGROUND Six kernels on the synthetic two-day PV CSV.
%   From this folder, call demo_gpr_kernel_playground. The figure is written
%   to examples/output/gpr_kernel_playground_demo_matlab.png (gitignored).
%   Header constants describe the Python generator that wrote the CSV.
    here = fileparts(mfilename('fullpath'));
    addpath(here);
    toolDir = fileparts(here);
    csvPath = fullfile(toolDir, 'examples', 'data', 'pv_power_toy.csv');
    outDir = fullfile(toolDir, 'examples', 'output');
    if ~exist(outDir, 'dir')
        mkdir(outDir);
    end
    data = read_pv_toy_csv(csvPath);
    rows = run_kernel_comparison(data.t_hour, data.power_kw, data.split);
    text = format_summary(data.t_hour, data.power_true_kw, rows, ...
        'n_train', data.n_train, 'n_test', data.n_test, ...
        'dt_hours', 0.25, 'peak_kw', 5, 'noise_kw', 0.12, 'seed', 7, ...
        'gap_start', 10, 'gap_end', 14, 'cloud_center', 37);
    disp(text);
    outPng = fullfile(outDir, 'gpr_kernel_playground_demo_matlab.png');
    outCsv = fullfile(outDir, 'gpr_kernel_metrics_matlab.csv');
    render_kernel_figure(data.t_hour, data.power_kw, data.power_true_kw, data.split, rows, ...
        'output_png', outPng, 'gap', [10 14], 'show', false);
    write_metrics_csv(outCsv, rows);
    fprintf('figure: %s\n', outPng);
    fprintf('metrics: %s\n', outCsv);
end
