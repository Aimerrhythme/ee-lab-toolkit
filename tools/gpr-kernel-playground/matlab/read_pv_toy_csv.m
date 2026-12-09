function data = read_pv_toy_csv(csvPath)
%READ_PV_TOY_CSV Read t_hour,power_kw,power_true_kw,split.
    fid = fopen(csvPath, 'r');
    if fid < 0
        error('read_pv_toy_csv:open', 'cannot open %s', csvPath);
    end
    header = fgetl(fid);
    if ~ischar(header)
        fclose(fid);
        error('read_pv_toy_csv:header', 'empty CSV');
    end
    if ~strcmp(strtrim(header), 't_hour,power_kw,power_true_kw,split')
        fclose(fid);
        error('read_pv_toy_csv:header', 'unexpected header');
    end
    raw = textscan(fid, '%f%f%f%s', 'Delimiter', ',');
    fclose(fid);
    t = raw{1};
    y = raw{2};
    truth = raw{3};
    split = strtrim(raw{4});
    if isempty(t) || any(~isfinite(t)) || any(~isfinite(y)) || any(~isfinite(truth))
        error('read_pv_toy_csv:values', 'CSV must contain finite numbers');
    end
    for i = 1:numel(split)
        if ~(strcmp(split{i}, 'train') || strcmp(split{i}, 'test'))
            error('read_pv_toy_csv:split', 'split must be train or test');
        end
    end
    data = struct('t_hour', t, 'power_kw', y, 'power_true_kw', truth, ...
        'split', {split}, 'n', numel(t), ...
        'n_train', sum(strcmp(split, 'train')), 'n_test', sum(strcmp(split, 'test')));
end
