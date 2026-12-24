"""Smart-meter voltage correlation matrix and phase clustering (lv-voltage-corr-phase-cluster).

Pipeline
1. Read a wide voltage CSV: first column time, one column per user (volts).
2. First-order difference of every user series (removes offsets and slow drift).
3. Pearson correlation matrix between users.
4. Agglomerative clustering with average linkage on distance d = 1 - r, cut at
   ``n_clusters`` clusters (default 3 = phases A/B/C). Implemented from scratch so
   Python (numpy) and base MATLAB give the same merges.
5. Optional archive labels (user_id, archive_phase): map clusters to phases by the
   one-to-one assignment with the most agreements (all permutations, ties keep the
   lexicographically first), then report accuracy and the misclassified users.

Teaching use only; results are not a basis for field phase identification.
"""

from __future__ import annotations

import csv
import itertools
from pathlib import Path

import numpy as np

PHASE_NAMES = ["A", "B", "C", "D", "E", "F", "G", "H"]


def load_voltage_csv(path):
    """Return (users, V) with V shaped (n_samples, n_users). Blank cells are NaN."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    if len(rows) < 3:
        raise ValueError("voltage CSV needs a header and at least 2 data rows")
    users = [h.strip() for h in rows[0][1:]]
    if len(users) < 3 or len(set(users)) != len(users):
        raise ValueError("voltage CSV needs at least 3 uniquely named user columns")
    V = np.full((len(rows) - 1, len(users)), np.nan)
    for i, row in enumerate(rows[1:]):
        if not row or all(c.strip() == "" for c in row):
            continue
        for j in range(len(users)):
            cell = row[j + 1].strip() if j + 1 < len(row) else ""
            if cell != "":
                V[i, j] = float(cell)
    return users, V


def load_labels_csv(path):
    """Return dict user_id -> archive phase (upper-case string)."""
    labels = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = [h.strip().lower() for h in next(reader)]
        iu = header.index("user_id") if "user_id" in header else 0
        ip = header.index("archive_phase") if "archive_phase" in header else 1
        for row in reader:
            if len(row) <= max(iu, ip) or row[iu].strip() == "":
                continue
            labels[row[iu].strip()] = row[ip].strip().upper()
    return labels


def fill_missing(V, max_gap=4):
    """Linearly interpolate interior gaps up to max_gap samples; drop rows still NaN."""
    V = V.astype(float).copy()
    n = V.shape[0]
    for j in range(V.shape[1]):
        col = V[:, j]
        bad = np.isnan(col)
        if not bad.any():
            continue
        idx = np.where(bad)[0]
        start = 0
        while start < len(idx):
            end = start
            while end + 1 < len(idx) and idx[end + 1] == idx[end] + 1:
                end += 1
            a, b = idx[start], idx[end]
            if b - a + 1 <= max_gap and a > 0 and b < n - 1:
                col[a:b + 1] = np.interp(np.arange(a, b + 1), [a - 1, b + 1], [col[a - 1], col[b + 1]])
            start = end + 1
    keep = ~np.isnan(V).any(axis=1)
    return V[keep], int((~keep).sum())


def diff_correlation(V):
    """Pearson correlation matrix of the first differences (columns = users)."""
    D = np.diff(V, axis=0)
    sd = D.std(axis=0)
    if np.any(sd == 0):
        raise ValueError("a user series is constant after differencing")
    C = np.corrcoef(D, rowvar=False)
    C = np.clip(C, -1.0, 1.0)
    np.fill_diagonal(C, 1.0)
    return C


def average_linkage_cluster(C, n_clusters=3):
    """Agglomerative clustering, average linkage, distance 1 - r.

    Returns (labels 1..n_clusters, merges) where merges is a list of
    (distance, size_of_new_cluster) in merge order. Ties pick the pair whose
    members appear first in column order.
    """
    n = C.shape[0]
    if not 1 <= n_clusters <= n:
        raise ValueError("n_clusters must be between 1 and the number of users")
    dist = 1.0 - C
    clusters = {i: [i] for i in range(n)}
    next_id = n
    merges = []
    while len(clusters) > n_clusters:
        ids = sorted(clusters, key=lambda k: clusters[k][0])
        best = None
        for ai in range(len(ids)):
            for bi in range(ai + 1, len(ids)):
                a, b = ids[ai], ids[bi]
                d = float(np.mean(dist[np.ix_(clusters[a], clusters[b])]))
                if best is None or d < best[0] - 1e-12:
                    best = (d, a, b)
        d, a, b = best
        merged = sorted(clusters[a] + clusters[b])
        merges.append((d, len(merged)))
        del clusters[a]
        del clusters[b]
        clusters[next_id] = merged
        next_id += 1
    groups = sorted(clusters.values(), key=lambda g: g[0])
    labels = np.zeros(n, dtype=int)
    for ci, g in enumerate(groups, start=1):
        labels[g] = ci
    return labels, merges


def map_clusters_to_phases(cluster_labels, archive, n_clusters):
    """Best one-to-one mapping cluster -> phase by agreement count."""
    phases = sorted({p for p in archive if p})
    if len(phases) > len(PHASE_NAMES) + 0:
        raise ValueError("too many distinct archive phases")
    best = None
    # candidate phases: archive phases, padded with unused names if fewer than clusters
    cand = list(phases)
    for name in PHASE_NAMES:
        if len(cand) >= n_clusters:
            break
        if name not in cand:
            cand.append(name)
    cand = sorted(cand)
    for perm in itertools.permutations(cand, n_clusters):
        agree = sum(
            1 for c, p in zip(cluster_labels, archive)
            if p and perm[c - 1] == p
        )
        if best is None or agree > best[0]:
            best = (agree, perm)
    return {c + 1: best[1][c] for c in range(n_clusters)}, best[0]


def lv_voltage_corr_phase_cluster(voltage_csv, labels_csv=None, n_clusters=3,
                                 output_dir=None, make_plot=True, max_gap=4):
    users, V = load_voltage_csv(voltage_csv)
    V, n_dropped = fill_missing(V, max_gap=max_gap)
    if V.shape[0] < 3:
        raise ValueError("not enough valid samples after removing missing rows")
    C = diff_correlation(V)
    labels, merges = average_linkage_cluster(C, n_clusters=n_clusters)

    archive = None
    mapping = {c: f"C{c}" for c in range(1, n_clusters + 1)}
    if labels_csv:
        lab = load_labels_csv(labels_csv)
        archive = [lab.get(u, "") for u in users]
        mapping, _ = map_clusters_to_phases(labels, archive, n_clusters)
    predicted = [mapping[int(c)] for c in labels]

    rows = []
    for i, u in enumerate(users):
        members = np.where(labels == labels[i])[0]
        others = members[members != i]
        mean_in = float(np.mean(C[i, others])) if len(others) else float("nan")
        out = np.where(labels != labels[i])[0]
        mean_out = float(np.mean(C[i, out])) if len(out) else float("nan")
        row = {
            "user_id": u,
            "cluster": int(labels[i]),
            "predicted_phase": predicted[i],
            "mean_corr_in_cluster": mean_in,
            "mean_corr_out_cluster": mean_out,
        }
        if archive is not None:
            row["archive_phase"] = archive[i]
            row["correct"] = "" if archive[i] == "" else int(archive[i] == predicted[i])
        rows.append(row)

    summary = {
        "n_users": len(users),
        "n_samples_used": int(V.shape[0]),
        "n_rows_dropped": n_dropped,
        "n_clusters": int(n_clusters),
    }
    for c in range(1, n_clusters + 1):
        summary[f"size_cluster_{c}"] = int((labels == c).sum())
        summary[f"phase_cluster_{c}"] = mapping[c]
    misclassified = []
    if archive is not None:
        scored = [r for r in rows if r["archive_phase"] != ""]
        n_ok = sum(r["correct"] for r in scored)
        summary["n_labeled"] = len(scored)
        summary["n_correct"] = int(n_ok)
        summary["accuracy"] = n_ok / len(scored) if scored else float("nan")
        misclassified = [r["user_id"] for r in scored if not r["correct"]]
        summary["n_misclassified"] = len(misclassified)

    # within / between cluster mean correlation
    iu = np.triu_indices(len(users), 1)
    same_pair = labels[iu[0]] == labels[iu[1]]
    summary["mean_corr_within"] = float(np.mean(C[iu][same_pair])) if same_pair.any() else float("nan")
    summary["mean_corr_between"] = float(np.mean(C[iu][~same_pair])) if (~same_pair).any() else float("nan")

    order = sorted(range(len(users)), key=lambda i: (int(labels[i]), i))
    result = {
        "users": users,
        "corr": C,
        "cluster": labels,
        "mapping": mapping,
        "rows": rows,
        "summary": summary,
        "misclassified": misclassified,
        "order": order,
        "merges": merges,
        "voltage": V,
    }
    if output_dir:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        _write_outputs(result, out, archive is not None)
        if make_plot:
            try:
                plot_result(result, out / "lv_phase_cluster.png")
            except ImportError:
                pass
    return result


def _fmt(x):
    if isinstance(x, float):
        return "" if np.isnan(x) else f"{x:.6f}"
    return str(x)


def _write_outputs(res, out, has_labels):
    users, C = res["users"], res["corr"]
    with open(out / "lv_voltage_corr.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["user_id"] + users)
        for i, u in enumerate(users):
            w.writerow([u] + [f"{C[i, j]:.6f}" for j in range(len(users))])
    cols = ["user_id", "cluster", "predicted_phase"] + (["archive_phase", "correct"] if has_labels else []) \
        + ["mean_corr_in_cluster", "mean_corr_out_cluster"]
    with open(out / "lv_phase_assignment.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for r in res["rows"]:
            w.writerow([_fmt(r[c]) for c in cols])
    with open(out / "lv_phase_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["metric", "value"])
        for k, v in res["summary"].items():
            w.writerow([k, _fmt(v)])
    with open(out / "lv_phase_misclassified.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["user_id", "archive_phase", "predicted_phase", "cluster"])
        for r in res["rows"]:
            if has_labels and r["archive_phase"] != "" and not r["correct"]:
                w.writerow([r["user_id"], r["archive_phase"], r["predicted_phase"], r["cluster"]])


def plot_result(res, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    users, C, labels = res["users"], res["corr"], res["cluster"]
    order = res["order"]
    V = res["voltage"]
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.2), gridspec_kw={"width_ratios": [1.2, 1.1, 1]})

    ax = axes[0]
    t = np.arange(min(96, V.shape[0]))
    palette = {1: "tab:red", 2: "tab:green", 3: "tab:blue", 4: "tab:orange"}
    shown = set()
    for i in range(len(users)):
        c = int(labels[i])
        lab = f"cluster {c} -> {res['mapping'][c]}" if c not in shown else None
        shown.add(c)
        ax.plot(t, V[t, i], color=palette.get(c, "gray"), lw=0.7, alpha=0.7, label=lab)
    ax.set_title("User voltages, first day (coloured by cluster)")
    ax.set_xlabel("15-min sample")
    ax.set_ylabel("Voltage (V)")
    ax.legend(fontsize=8)

    ax = axes[1]
    Co = C[np.ix_(order, order)]
    im = ax.imshow(Co, cmap="RdBu_r", vmin=-1, vmax=1)
    names = [users[i] for i in order]
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels(names, rotation=90, fontsize=6)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names, fontsize=6)
    bounds = np.cumsum([int((labels == c).sum()) for c in sorted(set(labels.tolist()))])[:-1]
    for b in bounds:
        ax.axhline(b - 0.5, color="k", lw=0.8)
        ax.axvline(b - 0.5, color="k", lw=0.8)
    ax.set_title("Correlation of first differences\n(users ordered by cluster)")
    fig.colorbar(im, ax=ax, fraction=0.046)

    ax = axes[2]
    x = np.arange(len(users))
    colors = []
    for r in res["rows"]:
        wrong = "correct" in r and r["correct"] == 0
        colors.append("black" if wrong else palette.get(r["cluster"], "gray"))
    ax.bar(x, [r["mean_corr_in_cluster"] for r in res["rows"]], color=colors)
    ax.plot(x, [r["mean_corr_out_cluster"] for r in res["rows"]], "k.", ms=4, label="mean corr to other clusters")
    ax.set_xticks(x)
    ax.set_xticklabels(users, rotation=90, fontsize=6)
    ax.set_ylabel("Mean correlation")
    s = res["summary"]
    title = "In-cluster mean correlation per user"
    if "accuracy" in s:
        title += f"\naccuracy {s['accuracy']:.3f}, misclassified (black): {', '.join(res['misclassified']) or 'none'}"
    ax.set_title(title, fontsize=10)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def format_summary(res):
    s = res["summary"]
    lines = [
        f"users={s['n_users']} samples_used={s['n_samples_used']} rows_dropped={s['n_rows_dropped']} clusters={s['n_clusters']}",
        "cluster sizes: " + ", ".join(
            f"{c}->{s[f'phase_cluster_{c}']} n={s[f'size_cluster_{c}']}" for c in range(1, s["n_clusters"] + 1)),
        f"mean corr within={s['mean_corr_within']:.4f} between={s['mean_corr_between']:.4f}",
    ]
    if "accuracy" in s:
        lines.append(
            f"accuracy={s['accuracy']:.4f} ({s['n_correct']}/{s['n_labeled']}) "
            f"misclassified: {', '.join(res['misclassified']) or 'none'}")
    return "\n".join(lines)
