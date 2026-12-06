function demo_shap_plot_helper()
%DEMO_SHAP_PLOT_HELPER SHAP figures for the synthetic PV feature table.
%   From this folder, call demo_shap_plot_helper.  Prints the same summary
%   fields as examples/run_demo.py (numbers differ slightly: different tree
%   learner).  Figures go to examples/output/.
    here = fileparts(mfilename('fullpath'));
    addpath(here);
    toolDir = fileparts(here);
    dataDir = fullfile(toolDir, 'examples', 'data');
    outDir = fullfile(toolDir, 'examples', 'output');
    r = shap_plot_helper(fullfile(dataDir, 'synthetic_pv_features.csv'), ...
        'labels_csv', fullfile(dataDir, 'feature_labels_zh.csv'), ...
        'output_dir', outDir, 'n_background', 30, 'n_explain', 200, ...
        'sample_index', 1, 'show', false);
    fprintf('model=%s method=%s n_explained=%d n_features=%d\n', r.model_name, r.method, size(r.phi, 1), numel(r.names));
    fprintf('base_value=%.3f max_efficiency_err=%.2e\n', r.base, r.max_efficiency_err);
    fprintf('top_feature=%s\n', r.top_feature);
    parts = cellfun(@(n, v) sprintf('%s=%.3f', n, v), r.names, num2cell(r.importance), 'UniformOutput', false);
    fprintf('mean_abs_shap: %s\n', strjoin(parts, ','));
    fprintf('outputs in %s\n', outDir);
end
