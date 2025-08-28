# import os
# import numpy as np
# import pandas as pd
# from astropy.io import fits
# from scipy.signal import savgol_filter

# # Paths
# RAW_DATA_FOLDER = "data_raw"
# PREPROCESSED_FOLDER = "data_preprocessed"
# os.makedirs(PREPROCESSED_FOLDER, exist_ok=True)

# def preprocess_lightcurve(file_path, save_path):
#     """Preprocess a Kepler light curve and save cleaned CSV."""
#     # Load file
#     with fits.open(file_path, memmap=False) as hdul:
#         data = hdul[1].data
#         time = data['TIME']
#         flux = data['PDCSAP_FLUX']
#         quality = data['SAP_QUALITY']

#     # Step 1: Remove NaNs & bad quality points
#     mask = (~np.isnan(time)) & (~np.isnan(flux)) & (quality == 0)
#     time = time[mask]
#     flux = flux[mask]

#     if len(time) < 10:
#         print(f"⚠ Skipping {os.path.basename(file_path)} (too few points)")
#         return False

#     # Step 2: Normalize flux
#     flux = flux / np.median(flux)

#     # Step 3: Detrend long-term variations
#     flux_detrended = flux / savgol_filter(flux, 101, 3)

#     # Step 4: Sigma clipping (remove outliers)
#     median_flux = np.median(flux_detrended)
#     std_flux = np.std(flux_detrended)
#     clip_mask = (flux_detrended > median_flux - 5*std_flux) & (flux_detrended < median_flux + 5*std_flux)
#     time = time[clip_mask]
#     flux_detrended = flux_detrended[clip_mask]

#     # Step 5: Save cleaned curve
#     df = pd.DataFrame({"time": time, "flux": flux_detrended})
#     df.to_csv(save_path, index=False)
#     return True

# # Process all raw files, skip if already processed
# for filename in os.listdir(RAW_DATA_FOLDER):
#     if not filename.endswith(".fits"):
#         continue

#     clean_name = filename.replace(".fits", "_cleaned.csv")
#     clean_path = os.path.join(PREPROCESSED_FOLDER, clean_name)

#     if os.path.exists(clean_path):
#         print(f"✅ Skipping {filename} (already processed)")
#         continue

#     raw_path = os.path.join(RAW_DATA_FOLDER, filename)
#     success = preprocess_lightcurve(raw_path, clean_path)
#     if success:
#         print(f"✔ Processed {filename} → {clean_name}")

# print("\n📊 Preprocessing complete.")
# print(f"Processed files saved in: {PREPROCESSED_FOLDER}")


# using this code got partially cleaned data stored in processed_data_2
import os
import numpy as np
from scipy.signal import savgol_filter
from astropy.stats import sigma_clip

# ==== CONFIG ====
INPUT_DIR = "processed_lightcurves"  # your ~1000 existing curves
OUTPUT_DIR = "preprocessed_data"
SG_WINDOW = 101                      # odd number, ~2 days for Kepler LC
SG_POLY = 3
SIGMA_CLIP_LEVEL = 5
RESAMPLE_STEP = 0.020433              # days (~29.4 min for Kepler LC)

os.makedirs(OUTPUT_DIR, exist_ok=True)

def finalize_lightcurve(time, flux):
    """Extra cleaning on partially processed light curves."""
    # 1. Remove NaNs
    mask = ~np.isnan(time) & ~np.isnan(flux)
    time, flux = time[mask], flux[mask]

    if len(time) < 10:
        return None, None

    # 2. Normalize
    median_flux = np.nanmedian(flux)
    if median_flux != 0:
        flux = flux / median_flux

    # 3. Additional detrending (in case flatten missed some trends)
    if len(flux) >= SG_WINDOW:
        trend = savgol_filter(flux, SG_WINDOW, SG_POLY)
        flux = flux / trend

    # 4. Sigma clip outliers
    clipped = sigma_clip(flux, sigma=SIGMA_CLIP_LEVEL, maxiters=5)
    time, flux = time[~clipped.mask], flux[~clipped.mask]

    # 5. Uniform resampling
    t_min, t_max = time.min(), time.max()
    uniform_time = np.arange(t_min, t_max, RESAMPLE_STEP)
    uniform_flux = np.interp(uniform_time, time, flux)

    return uniform_time, uniform_flux


def main():
    files = [f for f in os.listdir(INPUT_DIR) if f.endswith(".npz")]
    print(f"📂 Found {len(files)} partially cleaned curves to finalize.")

    for file in files:
        try:
            data = np.load(os.path.join(INPUT_DIR, file))
            time, flux = data["time"], data["flux"]

            time_pp, flux_pp = finalize_lightcurve(time, flux)
            if time_pp is None:
                print(f"⚠️ Skipping {file} (too few points).")
                continue

            np.savez_compressed(os.path.join(OUTPUT_DIR, file),
                                time=time_pp, flux=flux_pp)

            print(f"✅ Finalized {file} → {len(time_pp)} points")

        except Exception as e:
            print(f"❌ Error processing {file}: {e}")

if __name__ == "__main__":
    main()
