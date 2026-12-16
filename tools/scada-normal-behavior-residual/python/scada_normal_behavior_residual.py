"""SCADA normal-behavior model: residual and anomaly scoring on a CARE-style sub-dataset (numpy only)."""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

DEFAULT_TARGET = "sensor_12_avg"
DEFAULT_FEATURES = ("wind_speed_3_avg", "power_30_avg", "sensor_5_avg", "sensor_0_avg", "sensor_11_avg")


def _read_table(path):
    """Read a ;- or ,-separated CSV, skipping blank lines and # comments. Returns (header, rows)."""
    with open(path, newline="", encoding="utf-8") as fh:
        lines = [ln.rstrip("\r\n") for ln in fh if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        raise ValueError("empty file: %s" % path)
    sep = ";" if lines[0].count(";") >= lines[0].count(",") else ","
    rd = list(csv.reader(lines, delimiter=sep))
    return [h.strip() for h in rd[0]], rd[1:]


def load_scada_csv(path):
    """Return dict with id, time_stamp, train_test, status_type_id and a dict of numeric sensor columns."""
    head, body = _read_table(path)
    for c in ("id", "train_test", "status_type_id"):
        if c not in head:
            raise ValueError("missing column %s" % c)
    col = {h: i for i, h in enumerate(head)}
    out = {
        "id": np.array([int(float(r[col["id"]])) for r in body]),
        "time_stamp": [r[col["time_stamp"]] if "time_stamp" in col else "" for r in body],
        "train_test": np.array([r[col["train_test"]].strip().lower() for r in body]),
        "status_type_id": np.array([int(float(r[col["status_type_id"]])) for r in body]),
        "sensors": {},
    }
    skip = {"time_stamp", "asset_id", "id", "train_test", "status_type_id"}
    for h in head:
        if h in skip:
            continue
        try:
            out["sensors"][h] = np.array([float(r[col[h]]) if r[col[h]].strip() != "" else np.nan for r in body])
        except ValueError:
            pass
    return out


def load_event_info(path, event_id=None):
    """Return dict(event_id, event_label, event_start_id, event_end_id) for one event (first row by default)."""
    head, body = _read_table(path)
    col = {h: i for i, h in enumerate(head)}
    for c in ("event_label", "event_start_id", "event_end_id"):
        if c not in col:
            raise ValueError("missing column %s in event info" % c)
    for r in body:
        eid = r[col["event_id"]].strip() if "event_id" in col else ""
        if event_id is None or eid == str(event_id):
            return dict(event_id=eid, event_label=r[col["event_label"]].strip().lower(),
                        event_start_id=int(float(r[col["event_start_id"]])),
                        event_end_id=int(float(r[col["event_end_id"]])))
    raise ValueError("event_id %s not found" % event_id)


def trailing_mean(x, w):
    """Trailing rolling mean over the last w samples (partial windows at the start)."""
    x = np.asarray(x, float)
    if w <= 1:
        return x.copy()
    c = np.concatenate([[0.0], np.cumsum(x)])
    out = np.empty_like(x)
    for i in range(len(x)):
        lo = max(0, i - w + 1)
        out[i] = (c[i + 1] - c[lo]) / (i + 1 - lo)
    return out


def _consecutive_alarm(flag, m):
    """True where `flag` has been True for at least m consecutive samples (current sample included)."""
    out = np.zeros(len(flag), bool)
    run = 0
    for i, f in enumerate(flag):
        run = run + 1 if f else 0
        out[i] = run >= m
    return out


def scada_normal_behavior_residual(csv_path, event_csv=None, target=DEFAULT_TARGET, features=DEFAULT_FEATURES,
                                   ridge=1e-6, smooth_window=6, k_sigma=4.0, min_consecutive=6,
                                   normal_status=(0, 2), event_id=None, minutes_per_step=10.0,
                                   output_csv=None, output_png=None, show=False):
    """Fit a ridge normal-behavior model on normal training rows, score residuals and raise alarms.

    Model: target ~ 1 + features, features standardised with training mean/std, ridge penalty on slopes only,
    solved by the normal equations. Fit rows: train_test == 'train', status_type_id in normal_status, finite values.
    Residual = measured - predicted target. Score = trailing mean of the residual over smooth_window samples.
    Threshold = mean + k_sigma * std of the score on the fit rows. Alarm = score above threshold for at least
    min_consecutive consecutive samples. Alarms are evaluated on the prediction rows.
    """
    d = load_scada_csv(csv_path)
    features = list(features)
    for c in [target] + features:
        if c not in d["sensors"]:
            raise ValueError("missing sensor column %s" % c)
    ids = d["id"]
    y = d["sensors"][target]
    X = np.column_stack([d["sensors"][f] for f in features])
    is_train = d["train_test"] == "train"
    is_pred = ~is_train
    if not is_train.any() or not is_pred.any():
        raise ValueError("need both train and prediction rows")
    finite = np.isfinite(y) & np.all(np.isfinite(X), axis=1)
    fit = is_train & np.isin(d["status_type_id"], list(normal_status)) & finite
    if fit.sum() <= len(features) + 1:
        raise ValueError("too few normal training rows to fit")

    mu, sd = X[fit].mean(axis=0), X[fit].std(axis=0)
    sd = np.where(sd > 0, sd, 1.0)
    Xs = (X - mu) / sd
    A = np.column_stack([np.ones(fit.sum()), Xs[fit]])
    G = A.T @ A
    pen = np.eye(G.shape[0]) * ridge
    pen[0, 0] = 0.0
    beta = np.linalg.solve(G + pen, A.T @ y[fit])
    pred = np.full(len(y), np.nan)
    ok = np.all(np.isfinite(Xs), axis=1)
    pred[ok] = beta[0] + Xs[ok] @ beta[1:]
    resid = y - pred
    resid_filled = np.where(np.isfinite(resid), resid, 0.0)
    score = trailing_mean(resid_filled, int(smooth_window))
    thr = float(score[fit].mean() + k_sigma * score[fit].std())
    above = score > thr
    alarm = _consecutive_alarm(above, max(1, int(min_consecutive)))
    # alarms are only meaningful where the target is finite
    alarm &= np.isfinite(resid)

    # event annotation
    ev = load_event_info(event_csv, event_id) if event_csv else None
    in_event = np.zeros(len(y), bool)
    if ev:
        in_event = (ids >= ev["event_start_id"]) & (ids <= ev["event_end_id"])

    p_alarm = alarm & is_pred
    m = dict(
        n_pred=int(is_pred.sum()),
        alarm_count_pred=int(p_alarm.sum()),
        alarm_count_in_event=int((p_alarm & in_event).sum()),
        false_alarm_count=int((p_alarm & ~in_event).sum()),
        alarm_count_train=int((alarm & is_train).sum()),
    )
    if ev:
        ev_rows = np.where(in_event & is_pred)[0]
        hit = np.where(alarm & in_event & is_pred)[0]
        m["event_detected"] = bool(len(hit))
        if len(hit) and len(ev_rows):
            steps = int(ids[hit[0]] - ev["event_start_id"])
            m["first_alarm_id_in_event"] = int(ids[hit[0]])
            m["detection_delay_steps"] = steps
            m["detection_delay_hours"] = steps * minutes_per_step / 60.0
        else:
            m["first_alarm_id_in_event"] = None
            m["detection_delay_steps"] = None
            m["detection_delay_hours"] = None
        m["event_coverage"] = float((alarm & in_event & is_pred).sum() / max(1, len(ev_rows)))
        outside = is_pred & ~in_event
        m["false_alarm_rate_outside"] = float((alarm & outside).sum() / max(1, outside.sum()))

    res = dict(
        n_rows=len(y), n_fit=int(fit.sum()), n_train=int(is_train.sum()), n_pred=int(is_pred.sum()),
        target=target, features=features, coef=beta, feature_mean=mu, feature_std=sd,
        threshold=thr, ridge=ridge, smooth_window=int(smooth_window), k_sigma=k_sigma,
        min_consecutive=int(min_consecutive), id=ids, time_stamp=d["time_stamp"], train_test=d["train_test"],
        status_type_id=d["status_type_id"], measured=y, predicted=pred, residual=resid, score=score,
        alarm=alarm, above=above, fit_mask=fit, in_event=in_event, event=ev, metrics=m,
        train_rmse=float(np.sqrt(np.mean(resid[fit] ** 2))),
        first_pred_id=int(ids[np.argmax(is_pred)]),
    )
    if output_csv:
        write_residual_csv(res, output_csv)
    if output_png or show:
        _plot(res, output_png, show)
    return res


def write_residual_csv(res, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("id,time_stamp,train_test,status_type_id,measured,predicted,residual,score,threshold,alarm,in_event\n")
        for i in range(res["n_rows"]):
            fh.write("%d,%s,%s,%d,%.4f,%.4f,%.4f,%.4f,%.4f,%d,%d\n" % (
                res["id"][i], res["time_stamp"][i], res["train_test"][i], res["status_type_id"][i],
                res["measured"][i], res["predicted"][i], res["residual"][i], res["score"][i], res["threshold"],
                int(res["alarm"][i]), int(res["in_event"][i])))


def format_summary(res):
    m, ev = res["metrics"], res["event"]
    lines = [
        "rows=%d train=%d prediction=%d fit_rows(normal train)=%d  train_fit_RMSE=%.3f"
        % (res["n_rows"], res["n_train"], res["n_pred"], res["n_fit"], res["train_rmse"]),
        "model: %s ~ 1 + %s  (ridge=%g)" % (res["target"], " + ".join(res["features"]), res["ridge"]),
        "coef: intercept=%.4f " % res["coef"][0] + " ".join("%s=%.4f" % (f, b) for f, b in zip(res["features"], res["coef"][1:])),
        "smooth_window=%d  k_sigma=%g  min_consecutive=%d  threshold=%.4f"
        % (res["smooth_window"], res["k_sigma"], res["min_consecutive"], res["threshold"]),
    ]
    if ev:
        lines.append("event %s: label=%s ids %d..%d" % (ev["event_id"], ev["event_label"], ev["event_start_id"], ev["event_end_id"]))
    lines.append("prediction alarms=%d  in_event=%d  outside_event(false alarms)=%d  train alarms=%d"
                 % (m["alarm_count_pred"], m["alarm_count_in_event"], m["false_alarm_count"], m["alarm_count_train"]))
    if ev:
        if m["event_detected"]:
            lines.append("event_detected=yes  first_alarm_id=%d  delay=%d steps (%.2f h)  coverage=%.3f"
                         % (m["first_alarm_id_in_event"], m["detection_delay_steps"], m["detection_delay_hours"], m["event_coverage"]))
        else:
            lines.append("event_detected=no  coverage=%.3f" % m["event_coverage"])
        lines.append("false_alarm_rate_outside=%.4f" % m["false_alarm_rate_outside"])
    return "\n".join(lines)


def _plot(res, output_png, show):
    import matplotlib.pyplot as plt

    ids = res["id"]
    b = res["first_pred_id"]
    fig, ax = plt.subplots(2, 1, figsize=(11, 6.5), sharex=True)
    ax[0].plot(ids, res["measured"], lw=0.7, label="measured " + res["target"])
    ax[0].plot(ids, res["predicted"], lw=0.7, label="predicted (normal-behavior model)")
    ax[0].set_ylabel("target sensor")
    ax[1].plot(ids, res["residual"], lw=0.4, color="0.7", label="residual")
    ax[1].plot(ids, res["score"], lw=0.9, color="tab:blue", label="smoothed residual (score)")
    ax[1].axhline(res["threshold"], color="tab:red", ls="--", lw=1, label="threshold")
    al = res["alarm"]
    ax[1].plot(ids[al], res["score"][al], "v", color="tab:red", ms=3, label="alarm")
    ax[1].set_ylabel("residual")
    ax[1].set_xlabel("row id (10-min samples)")
    for a in ax:
        a.axvline(b, color="k", ls=":", lw=1)
        if res["event"] is not None and res["in_event"].any():
            a.axvspan(res["event"]["event_start_id"], res["event"]["event_end_id"], color="orange", alpha=0.2)
        a.legend(loc="upper left", fontsize=8)
    ax[0].set_title("SCADA normal-behavior residual (dotted: train | prediction, shaded: annotated event)")
    fig.tight_layout()
    if output_png:
        Path(output_png).parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output_png, dpi=120)
    if show:
        plt.show()
    plt.close(fig)
