# using this we got the final pre processed data stored in processed_fixed_3 and also generated png copies : stored in Qc_plots_png_1 of each curve to examine correctness
import os
import numpy as np
import matplotlib.pyplot as plt
from scipy.signal import savgol_filter
from astropy.stats import sigma_clip
import pandas as pd

# ---------- USER CONFIG ----------
INPUT_DIR = "preprocessed_data_2"      # folder with your .npz preprocessed files
REPORT_CSV = "preprocessing_report.csv"
QC_PLOTS_DIR = "qc_plots"
FIXED_DIR = "preprocessed_fixed_3"     # optional fixed outputs
os.makedirs(QC_PLOTS_DIR, exist_ok=True)
os.makedirs(FIXED_DIR, exist_ok=True)

# Detection thresholds (tweak for your dataset)
GAP_THRESHOLD = 0.5        # days; any dt > this is considered a gap
SPIKE_SIGMA = 6.0         # points > median +/- SPIKE_SIGMA*MAD flagged as spikes
SMOOTH_WINDOW = 101       # for trend detection (odd)
MIN_POINTS = 20           # skip tiny files

# Fix options
FIX_INTERPOLATED_GAPS = True   # if True, replace interpolated segments across gaps with NaN
FIX_SPIKES = True              # sigma-clip single-point spikes (replace with np.nan then interpolate)

# ---------- helper functions ----------
def mad(x):
    return np.median(np.abs(x - np.median(x)))

def detect_gaps(time, gap_thresh=GAP_THRESHOLD):
    dt = np.diff(time)
    gap_idxs = np.where(dt > gap_thresh)[0]  # index i means gap between i and i+1
    return gap_idxs, dt

def detect_spikes(flux, sigma_level=SPIKE_SIGMA):
    med = np.median(flux)
    m = mad(flux)
    if m == 0:
        # fallback to std if mad is zero
        m = np.std(flux) if np.std(flux) > 0 else 1e-12
    thresh = sigma_level * m
    spikes = np.where(np.abs(flux - med) > thresh)[0]
    return spikes, med, m

def segment_trend_slope(time, flux, seg_len_days=50):
    # split into coarse segments by time and compute linear slope in each
    t0 = time[0]
    slopes = []
    seg_edges = []
    i = 0
    while i < len(time):
        tstart = t0 + i*0.0
        # create segment of roughly seg_len_days in time
        mask = (time >= time[i]) & (time < time[i] + seg_len_days)
        if not np.any(mask):
            i += 1
            continue
        tt = time[mask]
        ff = flux[mask]
        if len(tt) > 3:
            A = np.vstack([tt, np.ones_like(tt)]).T
            m, c = np.linalg.lstsq(A, ff, rcond=None)[0]
            slopes.append(m)
            seg_edges.append((tt[0], tt[-1]))
        i = np.where(mask)[0][-1] + 1
    return slopes, seg_edges

def ensure_gaps_as_nans(time, flux, gap_idxs):
    """
    If data was interpolated across a gap (flux continuous while dt large),
    we force those region points to NaN so ML sees a real gap.
    Strategy: for each gap, set a small window after the gap to NaN if flux shows linear ramp.
    """
    flux_fixed = flux.copy()
    dt = np.diff(time)
    for gi in gap_idxs:
        # examine a window of 10 points after and before the gap if present
        left_slice = slice(max(0, gi-5), gi+1)
        right_slice = slice(gi+1, min(len(time), gi+1+6))
        if left_slice.stop - left_slice.start < 3 or right_slice.stop - right_slice.start < 3:
            continue
        left = flux[left_slice]
        right = flux[right_slice]
        # fit lines and check if flux is roughly linear across gap (small curvature)
        # if right mean is within small percent of left mean but ramp slope nonzero => likely interpolation
        if (np.all(np.isfinite(left)) and np.all(np.isfinite(right))):
            slope_left = np.polyfit(time[left_slice], left, 1)[0]
            slope_right = np.polyfit(time[right_slice], right, 1)[0]
            # if slopes are similar and non-zero -> could be interpolation; mark right side NaN
            if np.sign(slope_left) == np.sign(slope_right) and (abs(slope_left) > 1e-6 or abs(slope_right) > 1e-6):
                flux_fixed[right_slice] = np.nan
    return flux_fixed

def fix_spikes_by_interpolation(time, flux, spikes_idx):
    flux_fixed = flux.copy()
    for idx in spikes_idx:
        # replace spike by linear interpolated value from neighbors (skip if endpoints)
        left = idx-1
        right = idx+1
        if left < 0 or right >= len(flux):
            flux_fixed[idx] = np.nan
        else:
            flux_fixed[idx] = 0.5*(flux[left] + flux[right])
    # optional small smoothing or fill small NaNs
    nanpos = np.isnan(flux_fixed)
    if nanpos.any():
        flux_fixed[nanpos] = np.interp(time[nanpos], time[~nanpos], flux_fixed[~nanpos])
    return flux_fixed

# ---------- Main QC loop ----------
rows = []
files = sorted([f for f in os.listdir(INPUT_DIR) if f.endswith('.npz')])
for fname in files:
    path = os.path.join(INPUT_DIR, fname)
    try:
        data = np.load(path)
        time = data['time'].astype(float)
        flux = data['flux'].astype(float)
    except Exception as e:
        print(f"[ERR] load {fname}: {e}")
        continue

    if len(time) < MIN_POINTS:
        rows.append((fname, len(time), np.nan, np.nan, np.nan, np.nan, "TOO_SHORT"))
        continue

    # metrics
    dt = np.diff(time)
    median_dt = np.median(dt)
    gap_idxs, dt_arr = detect_gaps(time)
    n_gaps = len(gap_idxs)
    gap_frac = np.sum(dt_arr > GAP_THRESHOLD) / len(dt_arr)

    spikes_idx, medf, madf = detect_spikes(flux)
    n_spikes = len(spikes_idx)
    spike_frac = n_spikes / len(flux)

    flux_median = np.median(flux)
    flux_mean = np.mean(flux)
    flux_std = np.std(flux)
    flux_mad = mad(flux)

    # trend slopes coarse
    slopes, seg_edges = segment_trend_slope(time, flux, seg_len_days=50)
    mean_slope = np.nan
    if len(slopes) > 0:
        mean_slope = np.median(slopes)

    # flag heuristics
    flag = ""
    if spike_frac > 0.001:  # >0.1% spikes
        flag += "SPIKES;"
    if gap_frac > 0.01:
        flag += "GAPS;"
    if abs(mean_slope) > 1e-4:
        flag += "SLOPE;"
    if not (0.8 < flux_median < 1.2):
        flag += "NORM?;"

    # optionally fix interpolated gaps: if a gap exists but flux continuous, force NaNs
    fixed_flux = flux.copy()
    if FIX_INTERPOLATED_GAPS and n_gaps > 0:
        fixed_flux = ensure_gaps_as_nans(time, fixed_flux, gap_idxs)

    # optionally fix spikes
    if FIX_SPIKES and n_spikes > 0:
        fixed_flux = fix_spikes_by_interpolation(time, fixed_flux, spikes_idx)

    # re-evaluate some metrics after fixes
    clipped_after = np.sum(np.isnan(fixed_flux)) / len(fixed_flux)
    # Save fixed file if any changes happened
    changed = not np.allclose(flux, fixed_flux, equal_nan=True)
    if changed:
        save_path = os.path.join(FIXED_DIR, fname)
        np.savez_compressed(save_path, time=time, flux=fixed_flux)
    # create plot for visual check
    try:
        plt.figure(figsize=(9,4))
        plt.plot(time, flux, '.', ms=1, alpha=0.6, label='orig')
        plt.plot(time, fixed_flux, '.', ms=1, alpha=0.9, label='fixed')
        for gi in gap_idxs:
            plt.axvline(time[gi], color='red', alpha=0.3)
        plt.title(f"{fname} | gaps={n_gaps} spikes={n_spikes} flags={flag}")
        plt.xlabel("time")
        plt.ylabel("flux")
        plt.legend()
        plt.tight_layout()
        plt.savefig(os.path.join(QC_PLOTS_DIR, fname.replace('.npz','.png')), dpi=150)
        plt.close()
    except Exception as e:
        print("plot error", e)

    rows.append((fname, len(time), n_gaps, n_spikes, spike_frac, gap_frac, flag, changed, clipped_after))

# Save report
cols = ['file','n_points','n_gaps','n_spikes','spike_frac','gap_frac','flags','changed','nan_frac_after']
df_report = pd.DataFrame(rows, columns=cols)
df_report.to_csv(REPORT_CSV, index=False)
print("QC complete. Report:", REPORT_CSV)
print("Plots in:", QC_PLOTS_DIR)
print("Fixed files (if any) in:", FIXED_DIR)
