function demo_cwru_segment_loader()
%DEMO_CWRU_SEGMENT_LOADER Segment the synthetic CWRU-style files, split by file, export labels, plot.
%   Outputs go to examples/output/ (gitignored).

    here = fileparts(mfilename('fullpath'));
    addpath(here);
    toolDir = fileparts(here);
    dataDir = fullfile(toolDir, 'examples', 'data');
    outDir = fullfile(toolDir, 'examples', 'output');
    if exist(outDir, 'dir') ~= 7
        mkdir(outDir);
    end
    res = cwru_segment_loader(dataDir, fullfile(dataDir, 'manifest.csv'), 1024, ...
                              'overlap', 0.5, 'split', [0.5 0.25 0.25]);
    fprintf('%s\n', res.summary);
    fprintf('classes: %s\n', strjoin(res.classes, ', '));
    names = {'train', 'val', 'test'};
    for i = 1:3
        s = res.(names{i});
        fprintf('%s: X[%s] per-class=[%s] loads=[%s] files=%d\n', names{i}, num2str(size(s.X)), ...
            num2str(accumarray(s.y, 1, [numel(res.classes) 1])'), num2str(unique(s.loadHp)'), ...
            numel(unique(s.fileId)));
    end

    csvPath = fullfile(outDir, 'label_table_matlab.csv');
    fid = fopen(csvPath, 'w');
    fprintf(fid, 'file_id,start,split,fault,diameter_mil,load_hp,class,label\n');
    for k = 1:numel(res.table)
        t = res.table(k);
        fprintf(fid, '%s,%d,%s,%s,%d,%d,%s,%d\n', t.file_id, t.start - 1, t.split, t.fault, ...
            t.diameter_mil, t.load_hp, t.class, t.label - 1);   % 0-based start/label like Python
    end
    fclose(fid);
    fprintf('label table saved: %s (%d rows)\n', csvPath, numel(res.table));

    fig = figure('Visible', 'off');
    for c = 1:numel(res.classes)
        i = find(res.train.y == c, 1);
        subplot(numel(res.classes), 1, c);
        plot((0:res.segLen-1) / res.fs * 1000, res.train.X(i, :));
        ylabel(res.classes{c});
    end
    xlabel('time (ms), first training segment of each class (per-segment z-score)');
    png = fullfile(outDir, 'cwru_segment_loader_demo_matlab.png');
    saveas(fig, png);
    close(fig);
    fprintf('figure saved: %s\n', png);
end
