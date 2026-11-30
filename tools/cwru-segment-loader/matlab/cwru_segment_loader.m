function res = cwru_segment_loader(dataDir, manifestCsv, segLen, varargin)
%CWRU_SEGMENT_LOADER Read CWRU-style .mat files, segment, label and split (same semantics as the Python tool).
%   res = cwru_segment_loader(dataDir, manifestCsv, segLen, 'overlap',0.5, 'split',[0.5 0.25 0.25], ...
%                             'channel','DE', 'normalize','segment', 'splitBy','file', 'fs',12000)
%   manifest CSV columns: file_id,fault,diameter_mil,load_hp  (file <file_id>.mat in dataDir)
%   res.train/val/test: X (n x segLen), y (1-based class index), fileId (cellstr), start (1-based), loadHp
%   res.classes: sorted class names; res.table: struct array, one element per segment.
    p = inputParser;
    addParameter(p, 'overlap', 0.5);
    addParameter(p, 'split', [0.5 0.25 0.25]);
    addParameter(p, 'channel', 'DE');
    addParameter(p, 'normalize', 'segment');
    addParameter(p, 'splitBy', 'file');
    addParameter(p, 'fs', 12000);
    parse(p, varargin{:});
    o = p.Results;
    if ~any(strcmp(o.normalize, {'segment', 'none'})), error('normalize must be ''segment'' or ''none'''); end
    if ~any(strcmp(o.splitBy, {'file', 'segment'})), error('splitBy must be ''file'' or ''segment'''); end

    man = read_manifest(manifestCsv);
    classes = unique({man.class});            % sorted (ASCII), same as Python sorted()
    if strcmp(o.splitBy, 'file'), fileSplit = assign_splits(man, o.split); end
    [~, ord] = sort({man.file_id});
    man = man(ord);

    names = {'train', 'val', 'test'};
    for i = 1:3
        res.(names{i}) = struct('X', zeros(0, segLen), 'y', zeros(0, 1), 'fileId', {{}}, ...
                                'start', zeros(0, 1), 'loadHp', zeros(0, 1));
    end
    tab = struct('file_id', {}, 'start', {}, 'split', {}, 'fault', {}, 'diameter_mil', {}, ...
                 'load_hp', {}, 'class', {}, 'label', {});
    for r = 1:numel(man)
        x = load_cwru_mat(fullfile(dataDir, [man(r).file_id '.mat']), o.channel);
        [segs, starts] = segment_signal(x, segLen, o.overlap);
        n = numel(starts);
        if strcmp(o.normalize, 'segment')
            sd = std(segs, 1, 2);
            sd(sd == 0) = 1;
            segs = (segs - mean(segs, 2)) ./ sd;
        end
        lab = find(strcmp(classes, man(r).class));
        for k = 1:n
            if strcmp(o.splitBy, 'file')
                sp = fileSplit(man(r).file_id) + 1;
            else
                a = count_n(n, o.split(1)); b = a + count_n(n, o.split(2));
                sp = 1 + (k > a) + (k > b);
            end
            s = res.(names{sp});
            s.X(end+1, :) = segs(k, :);
            s.y(end+1, 1) = lab;
            s.fileId{end+1} = man(r).file_id;
            s.start(end+1, 1) = starts(k);
            s.loadHp(end+1, 1) = man(r).load_hp;
            res.(names{sp}) = s;
            tab(end+1) = struct('file_id', man(r).file_id, 'start', starts(k), 'split', names{sp}, ...
                'fault', man(r).fault, 'diameter_mil', man(r).diameter_mil, 'load_hp', man(r).load_hp, ...
                'class', man(r).class, 'label', lab); %#ok<AGROW>
        end
    end
    res.classes = classes;
    res.fs = o.fs;
    res.segLen = segLen;
    res.table = tab;
    res.summary = sprintf('cwru-segment-loader: classes=%d seg_len=%d split_by=%s train=%d val=%d test=%d segments', ...
        numel(classes), segLen, o.splitBy, numel(res.train.y), numel(res.val.y), numel(res.test.y));
end

function n = count_n(n, p)
    n = floor(n * p + 0.5);
end

function man = read_manifest(path)
    fid = fopen(path, 'r');
    if fid < 0, error('cannot open manifest %s', path); end
    fgetl(fid);
    C = textscan(fid, '%s %s %f %f', 'Delimiter', ',');
    fclose(fid);
    if isempty(C{1}), error('manifest is empty'); end
    man = struct('file_id', {}, 'fault', {}, 'diameter_mil', {}, 'load_hp', {}, 'class', {});
    for i = 1:numel(C{1})
        fault = strtrim(C{2}{i});
        dia = C{3}(i);
        if strcmp(fault, 'Normal'), cls = 'Normal'; else, cls = sprintf('%s%03d', fault, dia); end
        man(i) = struct('file_id', strtrim(C{1}{i}), 'fault', fault, 'diameter_mil', dia, ...
                        'load_hp', C{4}(i), 'class', cls);
    end
end

function fs = assign_splits(man, split)
    if numel(split) ~= 3 || min(split) <= 0 || abs(sum(split) - 1) > 1e-9
        error('split must be three positive numbers summing to 1');
    end
    fs = containers.Map('KeyType', 'char', 'ValueType', 'double');
    cls = unique({man.class});
    for c = 1:numel(cls)
        idx = find(strcmp({man.class}, cls{c}));
        key = [[man(idx).load_hp]' str2double({man(idx).file_id})'];
        [~, o] = sortrows(key);
        idx = idx(o);
        n = numel(idx);
        nTr = count_n(n, split(1)); nVa = count_n(n, split(2));
        if nTr < 1 || nVa < 1 || n - nTr - nVa < 1
            error('class %s has %d files: too few for a 3-way file-level split', cls{c}, n);
        end
        for i = 1:n
            fs(man(idx(i)).file_id) = (i > nTr) + (i > nTr + nVa);   % 0/1/2
        end
    end
end

function x = load_cwru_mat(path, channel)
    S = load(path);
    f = fieldnames(S);
    suffix = ['_' channel '_time'];
    hit = f(cellfun(@(k) numel(k) >= numel(suffix) && strcmp(k(end-numel(suffix)+1:end), suffix), f));
    if numel(hit) ~= 1
        error('%s: expected exactly one *%s variable', path, suffix);
    end
    x = double(S.(hit{1})(:));
end

function [segs, starts] = segment_signal(x, segLen, overlap)
    if segLen < 2, error('segLen must be >= 2'); end
    if overlap < 0 || overlap >= 1, error('overlap must be in [0, 1)'); end
    step = max(1, floor(segLen * (1 - overlap) + 0.5));
    starts = (1:step:(numel(x) - segLen + 1))';
    segs = zeros(numel(starts), segLen);
    for k = 1:numel(starts)
        segs(k, :) = x(starts(k):starts(k) + segLen - 1)';
    end
end
