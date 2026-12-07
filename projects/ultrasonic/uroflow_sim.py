"""
Uroflowmeter with an ultrasonic (HC-SR04 / JSN-SR04T) level sensor, with a REALISTIC
(imperfect) data simulator and a robust analysis pipeline.

Principle: the sensor looks down into a collection cylinder. As urine collects the
surface rises, so measured distance DROPS.
    volume(t) = (d_baseline - d(t)) * area ;   flow(t) = d volume / dt   (mL/s)

Usage:
    python uroflow_sim.py                -> simulate a messy void, analyse, plot
    python uroflow_sim.py log.csv        -> analyse a real log (time_s,distance_mm)
Requires: numpy pandas matplotlib
"""
import sys
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ---------------- configuration ----------------
FS        = 10.0     # nominal sampling rate, Hz
DIAMETER  = 80.0     # collection cylinder inner diameter, mm
AREA_ML_PER_MM = np.pi * (DIAMETER / 2) ** 2 / 1000.0
D_EMPTY   = 180.0    # sensor-to-bottom distance (sim only), mm
FLOW_THRESHOLD = 2.0 # mL/s, below this = no flow (raised above the sensor noise floor)
MIN_RUN_S = 1.0      # flow bursts shorter than this are ignored

# ---------------- messy simulation ----------------
def simulate(seed=11, total_s=45.0):
    rng = np.random.default_rng(seed)
    dt = 1 / FS
    tg = np.arange(0, total_s, dt)

    # --- true flow: hesitancy, multiple peaks, a mid-stream pause, terminal dribble
    on = 5.2
    bump = lambda c, w, a: a * np.exp(-0.5 * ((tg - c) / w) ** 2)
    q = (bump(on + 3.0, 1.6, 14) + bump(on + 7.5, 2.2, 22) + bump(on + 12.5, 2.0, 17)
         + bump(on + 18.0, 2.5, 9) + bump(on + 23.0, 2.0, 3))
    q[tg < on] = 0
    q[(tg > on + 14.8) & (tg < on + 15.9)] *= 0.05          # brief interruption
    ar = np.zeros_like(tg)                                    # random flow fluctuation
    for i in range(1, ar.size): ar[i] = 0.85 * ar[i - 1] + rng.normal(0, 0.12)
    q = np.clip(q * (1 + ar) * (1 + 0.10 * np.sin(2 * np.pi * 1.3 * tg)), 0, None)
    q *= 320.0 / (q.sum() * dt)                               # ~320 mL total
    vol = np.cumsum(q) * dt
    d_true = D_EMPTY - vol / AREA_ML_PER_MM

    # --- irregular sampling: timing jitter, dropped samples, one serial hiccup
    ts = tg + rng.normal(0, 0.012, tg.size)
    keep = rng.random(tg.size) > 0.03
    keep[(tg > 30.0) & (tg < 31.2)] = False
    ts = np.sort(ts[keep])
    d = np.interp(ts, tg, d_true)
    qs = np.interp(ts, tg, q)

    # --- sensor/physical errors
    q_smooth = np.zeros_like(qs)                              # ripples persist after the stream stops
    for i in range(1, qs.size): q_smooth[i] = q_smooth[i - 1] + (qs[i] - q_smooth[i - 1]) * 0.08
    sigma = 0.7 + 0.10 * qs + 0.06 * q_smooth                 # turbulence / splash noise (mm)
    d += rng.normal(0, 1, d.size) * sigma
    d += 0.7 * ts / total_s                                   # slow thermal drift
    d -= 1.5 * np.interp(ts, tg, vol) / vol[-1]               # foam raises apparent level
    d = np.round(d)                                           # ~1 mm resolution

    # --- outliers
    n = d.size
    idx = rng.choice(n, int(0.03 * n), replace=False)         # random spikes
    d[idx] += rng.choice([-1, 1], idx.size) * rng.integers(25, 90, idx.size)
    d[rng.choice(n, int(0.015 * n), replace=False)] = 0       # echo timeouts read as 0
    for s in rng.choice(np.arange(20, n - 20), 2, replace=False):   # short corrupted bursts
        d[s:s + rng.integers(2, 5)] = rng.integers(60, 100)
    h = np.searchsorted(ts, 38.0)                             # something passes over the sensor
    d[h:h + 6] = rng.integers(55, 70, 6)

    return pd.DataFrame({"time_s": np.round(ts, 3), "distance_mm": d.astype(int)}), (tg, q)

# ---------------- processing ----------------
def moving_avg(x, n):
    n = max(1, int(n))
    return np.convolve(np.pad(x, (n // 2, n - 1 - n // 2), mode="edge"), np.ones(n) / n, mode="valid")

def hampel(x, n=25, k=3.5):
    """Median/MAD outlier filter. Returns cleaned series and boolean flags."""
    h = n // 2; p = np.pad(x, h, mode="edge")
    out, flags = x.copy(), np.zeros(x.size, bool)
    for i in range(x.size):
        w = p[i:i + n]; m = np.median(w)
        mad = max(1.4826 * np.median(np.abs(w - m)), 1.0)     # floor = quantisation step
        if abs(x[i] - m) > k * mad: flags[i], out[i] = True, m
    return out, flags

def runs(mask):
    edges = np.diff(np.r_[0, mask.astype(int), 0])
    return list(zip(np.where(edges == 1)[0], np.where(edges == -1)[0]))

def analyse(df):
    t_raw, d_raw = df.time_s.values, df.distance_mm.values.astype(float)
    base = np.median(d_raw[t_raw < t_raw[0] + 2.0])           # empty-container distance
    invalid = (d_raw <= 20) | (d_raw > base + 60)             # timeouts / impossible values
    tv, dv = t_raw[~invalid], d_raw[~invalid]
    _, hf = hampel(dv)                                        # outlier test on the RAW samples
    bad = invalid.copy(); bad[np.where(~invalid)[0][hf]] = True
    tg = np.arange(t_raw[0], t_raw[-1], 1 / FS)               # uniform grid (fixes jitter + gaps)
    d_grid = np.interp(tg, tv[~hf], dv[~hf])                  # bridge over removed points
    d_s = moving_avg(d_grid, int(FS * 0.5))
    vol = np.clip((base - d_s) * AREA_ML_PER_MM, 0, None)
    flow = np.clip(np.gradient(moving_avg(vol, int(FS * 1.5)), tg), 0, None)

    good = [(a, b) for a, b in runs(flow > FLOW_THRESHOLD) if (b - a) / FS >= MIN_RUN_S]
    if not good: raise RuntimeError("No flow detected")
    i0, i1 = good[0][0], good[-1][1] - 1
    vtime = tg[i1] - tg[i0]
    vv = np.median(vol[-int(3 * FS):])                        # settled final level
    res = dict(voided_volume_mL=vv, Qmax_mL_s=flow.max(), Qave_mL_s=vv / vtime,
               time_to_Qmax_s=tg[flow.argmax()] - tg[i0], voiding_time_s=vtime,
               flow_time_s=sum(b - a for a, b in good) / FS)
    return res, dict(tg=tg, vol=vol, flow=flow, d_clean=d_s, base=base,
                     bad=bad, t_raw=t_raw, d_raw=d_raw)

# ---------------- main ----------------
if __name__ == "__main__":
    simulated = len(sys.argv) == 1
    if simulated:
        df, (tt, tq) = simulate(); df.to_csv("uroflow_data.csv", index=False)
    else:
        df, tq = pd.read_csv(sys.argv[1]), None
    res, r = analyse(df)

    lo, hi = r["d_clean"].min() - 15, r["base"] + 20

    fig, ax = plt.subplots(3, 1, figsize=(10, 9.5), sharex=True)
    ax[0].plot(r["t_raw"], np.clip(r["d_raw"], lo, hi), ".", ms=3.5, color="gray", label="Raw readings")
    isbad = r["bad"]
    ax[0].plot(r["t_raw"][isbad], np.clip(r["d_raw"][isbad], lo, hi), "x", color="red", ms=6, label="Outliers / dropouts")
    ax[0].plot(r["tg"], r["d_clean"], color="tab:green", lw=1.3, label="Cleaned")
    ax[0].set_ylim(lo, hi); ax[0].set_ylabel("Distance (mm)"); ax[0].legend(ncol=3, fontsize=8)
    ax[0].set_title("Raw ultrasonic distance (out-of-range points drawn at the axis edge)")
    ax[1].plot(r["tg"], r["vol"], color="tab:blue"); ax[1].set_ylabel("Volume (mL)")
    ax[1].set_title("Cumulative voided volume")
    ax[2].plot(r["tg"], r["flow"], color="tab:red", label="Measured flow")
    if tq is not None: ax[2].plot(tt, tq, "k--", lw=1, label="True flow (simulated)")
    ax[2].axhline(FLOW_THRESHOLD, color="gray", ls=":", lw=.8)
    ax[2].set_ylabel("Flow rate (mL/s)"); ax[2].set_xlabel("Time (s)"); ax[2].set_title("Uroflow curve"); ax[2].legend(loc="upper left")
    ax[2].text(0.98, 0.95, "\n".join(f"{k}: {v:.1f}" for k, v in res.items()), transform=ax[2].transAxes,
               ha="right", va="top", fontsize=9, bbox=dict(boxstyle="round", fc="white", ec="gray"))
    plt.tight_layout(); plt.savefig("uroflow_plot.png", dpi=130)
    print(f"samples: {len(df)}  flagged bad: {int(isbad.sum())}")
    for k, v in res.items(): print(f"{k:18s} {v:7.1f}")
