function result = pvlib_poa_baseline(csvPath, varargin)
%PVLIB_POA_BASELINE Clear-sky POA irradiance and a PVWatts-style DC baseline.
%   result = pvlib_poa_baseline(csvPath, 'lat', 30, 'lon', 120, ...
%       'tz_offset_hours', 8, 'altitude', 10, 'surface_tilt', 30, ...
%       'surface_azimuth', 180, 'linke_turbidity', 3, 'albedo', 0.2, ...
%       'pdc0', 5000, 'gamma_pdc', -0.004, 'transposition', 'haydavies')
%   CSV columns: date,hour,temp_air_c,wind_speed_mps.
%   hour is local standard time. This file is the builtin chain (NOAA solar
%   position, Ineichen clear sky, Hay-Davies or isotropic POA, SAPM cell
%   temperature, PVWatts v5 DC). It does not call pvlib or any toolbox.
    p = inputParser;
    addParameter(p, 'lat', 30);
    addParameter(p, 'lon', 120);
    addParameter(p, 'tz_offset_hours', 8);
    addParameter(p, 'altitude', 10);
    addParameter(p, 'surface_tilt', 30);
    addParameter(p, 'surface_azimuth', 180);
    addParameter(p, 'linke_turbidity', 3);
    addParameter(p, 'albedo', 0.2);
    addParameter(p, 'pdc0', 5000);
    addParameter(p, 'gamma_pdc', -0.004);
    addParameter(p, 'temp_ref', 25);
    addParameter(p, 'temp_a', -3.56);
    addParameter(p, 'temp_b', -0.075);
    addParameter(p, 'temp_delta', 3);
    addParameter(p, 'transposition', 'haydavies');
    addParameter(p, 'perez_enhancement', false);
    addParameter(p, 'solar_constant', 1366.1);
    addParameter(p, 'engine', 'builtin');
    addParameter(p, 'output_csv', '');
    addParameter(p, 'output_png', '');
    addParameter(p, 'show', false);
    parse(p, varargin{:});
    o = p.Results;
    o.transposition = lower(strtrim(char(o.transposition)));
    o.engine = lower(strtrim(char(o.engine)));
    local_check_site(o);
    [dates, hourLocal, tempAir, wind] = local_load_weather(csvPath);
    n = numel(hourLocal);
    doy = zeros(n, 1);
    for i = 1:n
        doy(i) = local_doy(dates{i});
    end
    sun = local_solar_position(doy, hourLocal, o.lat, o.lon, o.tz_offset_hours);
    dniExtra = local_dni_extra(doy, o.solar_constant);
    amRel = local_relative_airmass(sun.apparent_zenith_deg);
    amAbs = amRel * local_pressure(o.altitude) / 101325;
    [ghi, dni, dhi] = local_ineichen(sun.apparent_zenith_deg, amAbs, ...
        o.linke_turbidity, o.altitude, dniExtra, o.perez_enhancement);
    poa = local_poa(o.surface_tilt, o.surface_azimuth, sun.apparent_zenith_deg, ...
        sun.azimuth_deg, ghi, dni, dhi, dniExtra, o.albedo, o.transposition);
    cell = local_cell_temperature(poa.poa_global, tempAir, wind, o.temp_a, o.temp_b, o.temp_delta);
    pdc = local_pvwatts(poa.poa_global, cell, o.pdc0, o.gamma_pdc, o.temp_ref);
    [energyDates, energyWh] = local_energy(dates, hourLocal, pdc);
    result = sun;
    result.dates = dates;
    result.hour_local = hourLocal;
    result.temp_air_c = tempAir;
    result.wind_speed_mps = wind;
    result.doy = doy;
    result.dni_extra = dniExtra;
    result.airmass_relative = amRel;
    result.airmass_absolute = amAbs;
    result.ghi = ghi;
    result.dni = dni;
    result.dhi = dhi;
    result.aoi_deg = poa.aoi_deg;
    result.poa_direct = poa.poa_direct;
    result.poa_sky = poa.poa_sky;
    result.poa_ground = poa.poa_ground;
    result.poa_global = poa.poa_global;
    result.temp_cell_c = cell;
    result.p_dc_w = pdc;
    result.n = n;
    result.lat = o.lat;
    result.lon = o.lon;
    result.tz_offset_hours = o.tz_offset_hours;
    result.altitude = o.altitude;
    result.surface_tilt = o.surface_tilt;
    result.surface_azimuth = o.surface_azimuth;
    result.linke_turbidity = o.linke_turbidity;
    result.albedo = o.albedo;
    result.pdc0 = o.pdc0;
    result.gamma_pdc = o.gamma_pdc;
    result.transposition = o.transposition;
    result.engine = o.engine;
    result.energy_dates = energyDates;
    result.energy_wh = energyWh;
    result.summary = local_summary(result);
    if ~isempty(o.output_csv)
        local_write_csv(o.output_csv, result);
    end
    if ~isempty(o.output_png) || o.show
        local_plot(result, o.output_png, o.show);
    end
end

function local_check_site(o)
    if ~(o.lat >= -90 && o.lat <= 90)
        error('pvlib_poa_baseline:lat', 'lat must be in [-90, 90]');
    end
    if ~(o.lon >= -180 && o.lon <= 180)
        error('pvlib_poa_baseline:lon', 'lon must be in [-180, 180]');
    end
    if ~(o.tz_offset_hours >= -12 && o.tz_offset_hours <= 14)
        error('pvlib_poa_baseline:tz', 'tz_offset_hours must be in [-12, 14]');
    end
    if ~(o.altitude >= -500 && o.altitude < 8000)
        error('pvlib_poa_baseline:altitude', 'altitude must be in [-500, 8000)');
    end
    if ~(o.surface_tilt >= 0 && o.surface_tilt <= 180)
        error('pvlib_poa_baseline:tilt', 'surface_tilt must be in [0, 180]');
    end
    if ~(o.surface_azimuth >= 0 && o.surface_azimuth <= 360)
        error('pvlib_poa_baseline:azimuth', 'surface_azimuth must be in [0, 360]');
    end
    if ~(o.linke_turbidity > 0)
        error('pvlib_poa_baseline:linke', 'linke_turbidity must be positive');
    end
    if ~(o.albedo >= 0 && o.albedo <= 1)
        error('pvlib_poa_baseline:albedo', 'albedo must be in [0, 1]');
    end
    if ~(o.pdc0 >= 0 && o.solar_constant > 0)
        error('pvlib_poa_baseline:power', 'pdc0 must be >= 0 and solar_constant must be positive');
    end
    if ~any(strcmp(o.transposition, {'haydavies', 'isotropic'}))
        error('pvlib_poa_baseline:transposition', 'transposition must be haydavies or isotropic');
    end
    if ~strcmp(o.engine, 'builtin')
        error('pvlib_poa_baseline:engine', 'MATLAB implements the builtin engine only');
    end
end

function [dates, hourLocal, tempAir, wind] = local_load_weather(csvPath)
    fid = fopen(csvPath, 'r');
    if fid < 0
        error('pvlib_poa_baseline:io', 'cannot open %s', csvPath);
    end
    header = fgetl(fid);
    if ~ischar(header)
        fclose(fid);
        error('pvlib_poa_baseline:columns', 'expected columns date,hour,temp_air_c,wind_speed_mps');
    end
    hdr = strsplit(strtrim(header), ',');
    expect = {'date', 'hour', 'temp_air_c', 'wind_speed_mps'};
    if numel(hdr) < 4
        fclose(fid);
        error('pvlib_poa_baseline:columns', 'expected columns date,hour,temp_air_c,wind_speed_mps');
    end
    for k = 1:4
        if ~strcmp(strtrim(hdr{k}), expect{k})
            fclose(fid);
            error('pvlib_poa_baseline:columns', 'expected columns date,hour,temp_air_c,wind_speed_mps');
        end
    end
    dates = {};
    hourLocal = [];
    tempAir = [];
    wind = [];
    while true
        line = fgetl(fid);
        if ~ischar(line)
            break;
        end
        line = strtrim(line);
        if isempty(line)
            continue;
        end
        parts = strsplit(line, ',');
        if numel(parts) < 4
            fclose(fid);
            error('pvlib_poa_baseline:row', 'bad row %s', line);
        end
        hourVal = str2double(parts{2});
        tempVal = str2double(parts{3});
        windVal = str2double(parts{4});
        if isnan(hourVal) || isnan(tempVal) || isnan(windVal) || hourVal < 0 || hourVal > 24 || windVal < 0
            fclose(fid);
            error('pvlib_poa_baseline:row', 'invalid hour, temperature, or wind in row %s', line);
        end
        local_doy(strtrim(parts{1}));
        dates{end + 1, 1} = strtrim(parts{1}); %#ok<AGROW>
        hourLocal(end + 1, 1) = hourVal; %#ok<AGROW>
        tempAir(end + 1, 1) = tempVal; %#ok<AGROW>
        wind(end + 1, 1) = windVal; %#ok<AGROW>
    end
    fclose(fid);
    if isempty(dates)
        error('pvlib_poa_baseline:empty', 'empty CSV');
    end
end

function n = local_doy(dayStr)
    dn = datenum(dayStr, 'yyyy-mm-dd');
    dv = datevec(dn);
    n = dn - datenum(dv(1), 1, 1) + 1;
end

function r = local_refraction(elev)
    r = zeros(size(elev));
    mid = elev > -0.575 & elev <= 5;
    high = elev > 5 & elev <= 85;
    low = elev <= -0.575;
    e = elev(mid);
    r(mid) = (1735 + e .* (-518.2 + e .* (103.4 + e .* (-12.79 + e .* 0.711)))) / 3600;
    if any(high)
        te = tan(deg2rad(elev(high)));
        r(high) = (58.1 ./ te - 0.07 ./ te .^ 3 + 0.000086 ./ te .^ 5) / 3600;
    end
    if any(low)
        clipped = min(max(elev(low), -89), -0.575);
        te = tan(deg2rad(clipped));
        r(low) = (-20.774 ./ te) / 3600;
    end
end

function [zenith, azimuth, elevation] = local_sun_angles(lat, declDeg, hourAngle)
    latR = deg2rad(lat);
    declR = deg2rad(declDeg);
    haR = deg2rad(hourAngle);
    cosZen = sin(latR) .* sin(declR) + cos(latR) .* cos(declR) .* cos(haR);
    cosZen = min(max(cosZen, -1), 1);
    zenith = acos(cosZen) * (180 / pi);
    azimuth = atan2(sin(haR), cos(haR) .* sin(latR) - tan(declR) .* cos(latR)) * (180 / pi) + 180;
    azimuth = mod(azimuth, 360);
    elevation = 90 - zenith;
end

function sun = local_solar_position(doy, hourLocal, lat, lon, tz)
    gamma = 2 * pi / 365 * (doy - 1 + (hourLocal - 12) / 24);
    eqtime = 229.18 * (0.000075 + 0.001868 * cos(gamma) - 0.032077 * sin(gamma) ...
        - 0.014615 * cos(2 * gamma) - 0.040849 * sin(2 * gamma));
    decl = 0.006918 - 0.399912 * cos(gamma) + 0.070257 * sin(gamma) ...
        - 0.006758 * cos(2 * gamma) + 0.000907 * sin(2 * gamma) ...
        - 0.002697 * cos(3 * gamma) + 0.00148 * sin(3 * gamma);
    solarMin = hourLocal * 60 + eqtime + 4 * (lon - 15 * tz);
    hourAngle = solarMin / 4 - 180;
    declDeg = decl * (180 / pi);
    [zenith, azimuth, elevation] = local_sun_angles(lat, declDeg, hourAngle);
    apparentElev = elevation + local_refraction(elevation);
    sun = struct('zenith_deg', zenith, 'apparent_zenith_deg', 90 - apparentElev, ...
        'azimuth_deg', azimuth, 'elevation_deg', elevation, 'declination_deg', declDeg, ...
        'hour_angle_deg', hourAngle, 'equation_of_time_min', eqtime);
end

function extra = local_dni_extra(doy, solarConstant)
    angle = (2 * pi / 365) * (doy - 1);
    ratio = 1.00011 + 0.034221 * cos(angle) + 0.00128 * sin(angle) ...
        + 0.000719 * cos(2 * angle) + 7.7e-5 * sin(2 * angle);
    extra = solarConstant * ratio;
end

function press = local_pressure(altitude)
    press = 100 * ((44331.514 - altitude) / 11880.516) ^ (1 / 0.1902632);
end

function am = local_relative_airmass(zenith)
    am = nan(size(zenith));
    ok = isfinite(zenith) & zenith <= 90;
    z = zenith;
    z(~ok) = 0;
    amOk = 1 ./ (cos(deg2rad(z)) + 0.50572 * (6.07995 + (90 - z)) .^ (-1.6364));
    am(ok) = amOk(ok);
end

function [ghi, dni, dhi] = local_ineichen(zenith, airmass, turbidity, altitude, extra, perezEnhancement)
    if turbidity <= 0
        error('pvlib_poa_baseline:linke', 'linke_turbidity must be positive');
    end
    cosZ = max(cos(deg2rad(zenith)), 0);
    fh1 = exp(-altitude / 8000);
    fh2 = exp(-altitude / 1250);
    cg1 = 5.09e-5 * altitude + 0.868;
    cg2 = 3.92e-5 * altitude + 0.0387;
    trans = exp(-cg2 * airmass .* (fh1 + fh2 * (turbidity - 1)));
    if perezEnhancement
        trans = trans .* exp(0.01 * airmass .^ 1.8);
    end
    trans(~isfinite(trans)) = 0;
    trans = max(trans, 0);
    ghi = cg1 * extra .* cosZ .* trans;
    beamIndex = (0.664 + 0.163 / fh1) * exp(-0.09 * airmass .* (turbidity - 1));
    beamIndex(~isfinite(beamIndex)) = 0;
    beamIndex = max(beamIndex, 0);
    bnci = extra .* beamIndex;
    factor = 1 - (0.1 - 0.2 * exp(-turbidity)) / (0.1 + 0.882 / fh1);
    ratio = zeros(size(cosZ));
    pos = cosZ > 0;
    ratio(pos) = factor ./ cosZ(pos);
    ratio(~isfinite(ratio)) = 0;
    ratio = min(max(ratio, 0), 1e20);
    dni = min(bnci, ghi .* ratio);
    dhi = ghi - dni .* cosZ;
    night = ~isfinite(zenith) | zenith > 90 | ~isfinite(airmass);
    ghi(night) = 0;
    dni(night) = 0;
    dhi(night) = 0;
end

function poa = local_poa(tilt, surfaceAz, zenith, azimuth, ghi, dni, dhi, extra, albedo, model)
    if ~any(strcmp(model, {'haydavies', 'isotropic'}))
        error('pvlib_poa_baseline:transposition', 'transposition must be haydavies or isotropic');
    end
    cosAoi = cos(deg2rad(tilt)) .* cos(deg2rad(zenith)) ...
        + sin(deg2rad(tilt)) .* sin(deg2rad(zenith)) .* cos(deg2rad(azimuth - surfaceAz));
    cosAoi = min(max(cosAoi, -1), 1);
    skyView = 0.5 * (1 + cos(deg2rad(tilt)));
    groundView = 0.5 * (1 - cos(deg2rad(tilt)));
    poaDirect = dni .* max(cosAoi, 0);
    poaGround = ghi .* albedo .* groundView;
    if strcmp(model, 'isotropic')
        poaSky = dhi .* skyView;
    else
        rb = max(cosAoi, 0) ./ max(cos(deg2rad(zenith)), 0.01745);
        anisotropy = dni ./ extra;
        poaSky = max(dhi .* (1 - anisotropy) .* skyView, 0) + max(dhi .* anisotropy .* rb, 0);
    end
    up = isfinite(zenith) & zenith <= 90;
    poaDirect(~up) = 0;
    poaSky(~up) = 0;
    poaGround(~up) = 0;
    poa = struct('aoi_deg', acos(cosAoi) * (180 / pi), 'poa_direct', poaDirect, ...
        'poa_sky', poaSky, 'poa_ground', poaGround, ...
        'poa_global', poaDirect + poaSky + poaGround);
end

function cell = local_cell_temperature(poaGlobal, tempAir, wind, a, b, deltaT)
    back = poaGlobal .* exp(a + b * wind) + tempAir;
    cell = back + poaGlobal / 1000 * deltaT;
end

function power = local_pvwatts(poaEffective, tempCell, pdc0, gammaPdc, tempRef)
    power = poaEffective * 0.001 * pdc0 .* (1 + gammaPdc * (tempCell - tempRef));
    power(poaEffective <= 0) = 0;
    power = max(power, 0);
end

function [energyDates, energyWh] = local_energy(dates, hourLocal, power)
    energyDates = unique(dates, 'stable');
    energyWh = zeros(numel(energyDates), 1);
    for k = 1:numel(energyDates)
        mask = strcmp(dates, energyDates{k});
        energyWh(k) = sum(power(mask)) * local_interval(hourLocal(mask));
    end
end

function dt = local_interval(hourLocal)
    if numel(hourLocal) < 2
        dt = 1;
        return;
    end
    step = diff(sort(hourLocal));
    step = step(step > 0);
    if isempty(step)
        dt = 1;
    else
        dt = median(step);
    end
end

function text = local_summary(result)
    text = sprintf(['n=%d transposition=%s engine=%s\n', ...
        'site lat=%.2f lon=%.2f tilt=%.1f surface_azimuth=%.1f'], ...
        result.n, result.transposition, result.engine, result.lat, result.lon, ...
        result.surface_tilt, result.surface_azimuth);
    for k = 1:numel(result.energy_dates)
        day = result.energy_dates{k};
        idx = find(strcmp(result.dates, day));
        [~, pick] = min(abs(result.hour_local(idx) - 12));
        i = idx(pick);
        text = sprintf(['%s\nnoon %s zenith=%.2f azimuth=%.1f ghi=%.1f dni=%.1f dhi=%.1f ', ...
            'poa=%.1f direct=%.1f sky=%.1f ground=%.1f tcell=%.2f p_dc_w=%.1f\n', ...
            'day_energy_wh %s=%.1f'], text, day, result.zenith_deg(i), result.azimuth_deg(i), ...
            result.ghi(i), result.dni(i), result.dhi(i), result.poa_global(i), ...
            result.poa_direct(i), result.poa_sky(i), result.poa_ground(i), ...
            result.temp_cell_c(i), result.p_dc_w(i), day, result.energy_wh(k));
    end
end

function local_write_csv(path, result)
    folder = fileparts(path);
    if ~isempty(folder) && ~exist(folder, 'dir')
        mkdir(folder);
    end
    fid = fopen(path, 'w');
    fprintf(fid, ['date,hour,zenith_deg,apparent_zenith_deg,azimuth_deg,ghi,dni,dhi,', ...
        'aoi_deg,poa_direct,poa_sky,poa_ground,poa_global,temp_cell_c,p_dc_w\n']);
    for i = 1:result.n
        fprintf(fid, '%s,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f\n', ...
            result.dates{i}, result.hour_local(i), result.zenith_deg(i), ...
            result.apparent_zenith_deg(i), result.azimuth_deg(i), result.ghi(i), ...
            result.dni(i), result.dhi(i), result.aoi_deg(i), result.poa_direct(i), ...
            result.poa_sky(i), result.poa_ground(i), result.poa_global(i), ...
            result.temp_cell_c(i), result.p_dc_w(i));
    end
    fclose(fid);
end

function local_plot(result, outputPng, showFig)
    vis = 'off';
    if showFig
        vis = 'on';
    end
    fig = figure('Visible', vis, 'Position', [100 100 1100 420]);
    cols = [0.85 0.33 0.10; 0.12 0.47 0.71; 0.17 0.63 0.17; 0.49 0.18 0.56];
    subplot(1, 2, 1);
    hold on;
    for k = 1:numel(result.energy_dates)
        day = result.energy_dates{k};
        mask = strcmp(result.dates, day);
        [hour, order] = sort(result.hour_local(mask));
        ghi = result.ghi(mask);
        poa = result.poa_global(mask);
        color = cols(mod(k - 1, size(cols, 1)) + 1, :);
        plot(hour, ghi(order), '--', 'Color', color, 'LineWidth', 1.2, 'DisplayName', ['GHI ' day]);
        plot(hour, poa(order), '-', 'Color', color, 'LineWidth', 1.6, 'DisplayName', ['POA ' day]);
    end
    xlabel('local hour');
    ylabel('irradiance (W/m^2)');
    title('Clear-sky GHI and POA');
    legend('Location', 'northeast');
    subplot(1, 2, 2);
    hold on;
    for k = 1:numel(result.energy_dates)
        day = result.energy_dates{k};
        mask = strcmp(result.dates, day);
        [hour, order] = sort(result.hour_local(mask));
        pdc = result.p_dc_w(mask);
        color = cols(mod(k - 1, size(cols, 1)) + 1, :);
        plot(hour, pdc(order), '-', 'Color', color, 'LineWidth', 1.6, 'DisplayName', ['Pdc ' day]);
    end
    xlabel('local hour');
    ylabel('DC power (W)');
    title('PVWatts DC baseline');
    legend('Location', 'northeast');
    if ~isempty(outputPng)
        folder = fileparts(outputPng);
        if ~isempty(folder) && ~exist(folder, 'dir')
            mkdir(folder);
        end
        print(fig, outputPng, '-dpng', '-r120');
    end
    if ~showFig
        close(fig);
    end
end
