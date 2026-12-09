function write_metrics_csv(csvPath, rows)
%WRITE_METRICS_CSV One row per kernel. Non-finite hyperparameters are blank.
    folder = fileparts(csvPath);
    if ~isempty(folder) && ~exist(folder, 'dir')
        mkdir(folder);
    end
    fid = fopen(csvPath, 'w');
    if fid < 0
        error('write_metrics_csv:open', 'cannot open %s', csvPath);
    end
    fprintf(fid, ['label,kind,length_scale,periodic_length_scale,period,variance,' ...
        'noise_variance,lml,lml_normalized,train_rmse,test_rmse,test_mae,' ...
        'coverage_95,mean_width,mean_width_latent,y_mean,y_std\n']);
    for i = 1:numel(rows)
        r = rows(i);
        fprintf(fid, '%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n', ...
            r.label, r.kind, csv_num(r.length_scale), csv_num(r.periodic_length_scale), ...
            csv_num(r.period), csv_num(r.variance), csv_num(r.noise_variance), ...
            csv_num(r.lml), csv_num(r.lml_normalized), csv_num(r.train_rmse), ...
            csv_num(r.test_rmse), csv_num(r.test_mae), csv_num(r.coverage_95), ...
            csv_num(r.mean_width), csv_num(r.mean_width_latent), ...
            csv_num(r.y_mean), csv_num(r.y_std));
    end
    fclose(fid);
end

function text = csv_num(value)
    if isempty(value) || ~isfinite(value)
        text = '';
    else
        text = sprintf('%.8g', value);
    end
end
