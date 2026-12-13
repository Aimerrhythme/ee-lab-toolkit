function demo_tsa_feature_table_baseline()
%DEMO_TSA_FEATURE_TABLE_BASELINE Class balance, split, logistic/tree baselines and misses.
%   From this folder, call demo_tsa_feature_table_baseline. The summary matches
%   examples/run_demo.py. Outputs go to examples/output/ (gitignored).
    here = fileparts(mfilename('fullpath'));
    addpath(here);
    toolDir = fileparts(here);
    outDir = fullfile(toolDir, 'examples', 'output');
    if ~exist(outDir, 'dir')
        mkdir(outDir);
    end
    result = tsa_feature_table_baseline(fullfile(toolDir, 'examples', 'data', 'tsa_feature_table.csv'), ...
        'label_col', 'unstable', 'test_frac', 0.3, 'class_weight', 'balanced', 'l2', 1, ...
        'max_depth', 3, 'min_leaf', 5, 'threshold', 0.5, ...
        'output_csv', fullfile(outDir, 'tsa_feature_table_baseline_demo_matlab.csv'), ...
        'output_png', fullfile(outDir, 'tsa_feature_table_baseline_demo_matlab.png'), ...
        'show', false);
    disp(result.summary);
    disp('tree rules:');
    fprintf('%s\n', result.tree_rules{:});
    fprintf('outputs in %s\n', outDir);
end
