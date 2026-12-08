function demo_ashrae_meter_weather_loader()
%DEMO_ASHRAE_METER_WEATHER_LOADER Merge the synthetic ASHRAE-format tables; write CSV and figure.
%   Outputs go to examples/output/ (gitignored).

    here = fileparts(mfilename('fullpath'));
    addpath(here);
    toolDir = fileparts(here);
    dataDir = fullfile(toolDir, 'examples', 'data');
    outDir = fullfile(toolDir, 'examples', 'output');
    if exist(outDir, 'dir') ~= 7
        mkdir(outDir);
    end
    csvOut = fullfile(outDir, 'ashrae_modeling_table_matlab.csv');
    pngOut = fullfile(outDir, 'ashrae_meter_weather_demo_matlab.png');
    res = ashrae_meter_weather_loader(fullfile(dataDir, 'train.csv'), ...
        fullfile(dataDir, 'building_metadata.csv'), fullfile(dataDir, 'weather_train.csv'), ...
        'max_gap_hours', 3, 'output_csv', csvOut, 'output_png', pngOut);
    fprintf('%s\n', res.summary);
    fprintf('compression estimate (bytes):\n');
    for k = 1:numel(res.compression)
        e = res.compression(k);
        fprintf('  %-34s %8s -> %-16s %7d -> %7d\n', e.column, e.before_dtype, e.after_dtype, ...
            e.before_bytes, e.after_bytes);
    end
    fprintf('csv saved: %s\n', csvOut);
    fprintf('figure saved: %s\n', pngOut);
end
