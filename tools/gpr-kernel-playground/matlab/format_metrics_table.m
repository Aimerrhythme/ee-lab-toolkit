function text = format_metrics_table(rows)
%FORMAT_METRICS_TABLE Plain-text table matching the Python demo.
    text = sprintf('%-16s %6s %10s %10s %8s %8s %10s', ...
        'label', 'ls', 'lml', 'test_rmse', 'cover95', 'width', 'train_rmse');
    for i = 1:numel(rows)
        text = sprintf('%s\n%-16s %6s %10.3f %10.4f %8.3f %8.3f %10.4f', ...
            text, rows(i).label, format_length_scale(rows(i).length_scale), ...
            rows(i).lml, rows(i).test_rmse, rows(i).coverage_95, ...
            rows(i).mean_width, rows(i).train_rmse);
    end
end

function text = format_length_scale(value)
    if ~isfinite(value)
        text = sprintf('%6s', '--');
    else
        text = sprintf('%6.2f', value);
    end
end
