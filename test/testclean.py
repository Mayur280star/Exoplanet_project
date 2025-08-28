import os
import numpy as np
import matplotlib.pyplot as plt
from astropy.stats import sigma_clip, mad_std  # Import mad_std
import pandas as pd

# ---------- CONFIG ----------
INPUT_DIR = "preprocessed_fixed_3"
QC_PLOTS_DIR = "qc_plots_test"
FIXED_DIR = "preprocessed_fixed_test"
os.makedirs(QC_PLOTS_DIR, exist_ok=True)
os.makedirs(FIXED_DIR, exist_ok=True)

# Process only a few files for testing
MAX_FILES = 8  # change to control how many curves to test
GAP_THRESHOLD = 0.5
SPIKE_SIGMA = 5.0
MIN_POINTS = 20

# Removed custom mad function as it's not compatible with sigma_clip's axis argument
# def mad(x):
#    return np.median(np.abs(x - np.median(x)))

def detect_gaps(time):
    dt = np.diff(time)
    return np.where(dt > GAP_THRESHOLD)[0]

def fix_gaps_with_nans(time, flux, gap_idxs):
    """Force post-gap segments to NaN so no fake ramps remain."""
    fixed = flux.copy()
    for gi in gap_idxs:
        right_slice = slice(gi + 1, min(len(flux), gi + 1 + 5))  # only first few points after gap
        fixed[right_slice] = np.nan
    return fixed

def fix_spikes(flux):
    """Remove both single and small cluster spikes."""
    # Use astropy.stats.mad_std instead of the custom mad function
    clipped = sigma_clip(flux, sigma=SPIKE_SIGMA, maxiters=1, cenfunc='median', stdfunc=mad_std)
    flux_fixed = clipped.filled(np.nan)
    # Interpolate NaNs using pandas.Series.interpolate for more flexibility
    nans = np.isnan(flux_fixed)
    if np.any(~nans):
        # Create a pandas Series to leverage its interpolate method
        s = pd.Series(flux_fixed)
        flux_fixed = s.interpolate(method='linear', limit_direction='both').values
    return flux_fixed

# ---------- MAIN TEST LOOP ----------
files = sorted([f for f in os.listdir(INPUT_DIR) if f.endswith('.npz')])[:MAX_FILES]
for fname in files:
    data = np.load(os.path.join(INPUT_DIR, fname))
    time, flux = data['time'], data['flux']

    if len(time) < MIN_POINTS:
        continue

    gap_idxs = detect_gaps(time)

    # Step 1: gap fixing
    fixed_flux = fix_gaps_with_nans(time, flux, gap_idxs)

    # Step 2: spike fixing
    fixed_flux = fix_spikes(fixed_flux)

    # Save fixed version
    np.savez_compressed(os.path.join(FIXED_DIR, fname), time=time, flux=fixed_flux)

    # Plot for comparison
    plt.figure(figsize=(9, 4))
    plt.plot(time, flux, '.', ms=1, alpha=0.5, label='orig')
    plt.plot(time, fixed_flux, '.', ms=1, alpha=0.8, label='fixed')
    for gi in gap_idxs:
        plt.axvline(time[gi], color='red', alpha=0.3)
    plt.title(fname)
    plt.xlabel("time")
    plt.ylabel("flux")
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(QC_PLOTS_DIR, fname.replace('.npz', '.png')), dpi=150)
    plt.close()

print(f"Test run complete. Plots in: {QC_PLOTS_DIR}")
print(f"Fixed files in: {FIXED_DIR}")
