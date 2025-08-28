#using this code i got the 1000 curves incompletly cleaned data which is stored in processed_lightcurves_1
import os
import numpy as np
import pandas as pd
import lightkurve as lk

# --- SETTINGS ---
processed_log = "processed_kics.txt"
save_dir = "processed_lightcurves"
os.makedirs(save_dir, exist_ok=True)
max_targets = 2500  

# --- LOAD ALREADY PROCESSED ---
if os.path.exists(processed_log):
    with open(processed_log, "r") as f:
        processed_kics = set(line.strip() for line in f)
else:
    processed_kics = set()

# --- CLEANING FUNCTION ---
def preprocess_lightcurve(lc):
    """Remove NaNs, normalize, and flatten trends."""
    return lc.remove_nans().normalize().flatten(window_length=401)

# --- MAIN PROCESS ---
def process_koi(kic_id):
    if kic_id in processed_kics:
        return None  # Already processed

    try:
        search = lk.search_lightcurve(f"KIC {kic_id}", mission="Kepler", cadence="long")
        if search is None or len(search) == 0:
            return f"❌ No data for KIC {kic_id}"

        lc_collection = search.download_all()
        if lc_collection is None:
            return f"❌ Download failed for KIC {kic_id}"

        lc = lc_collection.stitch()

        # Try to access PDCSAP_FLUX first, else SAP_FLUX
        if hasattr(lc, "PDCSAP_FLUX"):
            lc_flux = lc.PDCSAP_FLUX
        elif hasattr(lc, "SAP_FLUX"):
            lc_flux = lc.SAP_FLUX
        else:
            return f"❌ No usable flux for KIC {kic_id}"

        lc_clean = preprocess_lightcurve(lc_flux)

        # Save cleaned light curve
        np.savez(
            os.path.join(save_dir, f"KIC_{kic_id}.npz"),
            time=lc_clean.time.value,
            flux=lc_clean.flux.value
        )

        with open(processed_log, "a") as f:
            f.write(f"{kic_id}\n")

        return f"✅ Saved KIC {kic_id}"

    except Exception as e:
        return f"❌ Error for KIC {kic_id}: {e}"

# --- LOAD KOI DATA ---
print("📥 Downloading KOI table...")
koi_url = ("https://exoplanetarchive.ipac.caltech.edu/"
           "cgi-bin/nstedAPI/nph-nstedAPI?table=cumulative&format=csv")
koi_df = pd.read_csv(koi_url)

confirmed = koi_df[
    (koi_df['koi_disposition'] == 'CONFIRMED') &
    (~koi_df['koi_period'].isna()) &
    (~koi_df['koi_time0bk'].isna())
].reset_index(drop=True)

print(f"✅ Found {len(confirmed)} confirmed KOIs.")

# --- PROCESS LOOP ---
target_kics = confirmed.head(max_targets)["kepid"].astype(str).tolist()

saved_count = 0
error_count = 0

for kic_id in target_kics:
    result = process_koi(kic_id)
    if result:
        print(result)
        if result.startswith("✅"):
            saved_count += 1
        elif result.startswith("❌"):
            error_count += 1

    if saved_count >= 2000:  # Stop once we have enough
        break

print("\n--- FINAL REPORT ---")
print(f"✅ Saved: {saved_count} cleaned light curves.")
print(f"❌ Errors: {error_count}")


# import os
# import numpy as np
# import pandas as pd
# from scipy import stats
# from astropy.timeseries import LombScargle, BoxLeastSquares
# from scipy.signal import savgol_filter
# from tqdm import tqdm

# # --- SETTINGS ---
# CURVE_DIR = "processed_lightcurves"
# FEATURE_FILE = "lightcurve_features.npz"
# MIN_POINTS = 500  # Minimum number of cadences to process

# # --- LOAD EXISTING FEATURES ---
# if os.path.exists(FEATURE_FILE):
#     data = np.load(FEATURE_FILE, allow_pickle=True)
#     features_all = [np.array(f, dtype=np.float32) for f in data["features"]]
#     files_all = list(data["files"])
#     processed_set = set(files_all)
#     print(f"ℹ Found existing feature file with {len(files_all)} entries.")
# else:
#     features_all = []
#     files_all = []
#     processed_set = set()
#     print("ℹ No existing feature file found — starting fresh.")

# # --- Preprocessing function ---
# def preprocess_lightcurve(time, flux):
#     """Remove NaNs, normalize, and detrend."""
#     mask = np.isfinite(time) & np.isfinite(flux)
#     time, flux = time[mask], flux[mask]

#     if len(flux) < MIN_POINTS:
#         return None, None

#     med = np.median(flux)
#     flux = (flux - med) / med

#     try:
#         trend = savgol_filter(flux, window_length=401, polyorder=2, mode="interp")
#         flux_detrended = flux - trend
#     except Exception:
#         return None, None

#     return time, flux_detrended

# # --- Feature extraction ---
# def extract_features(time, flux):
#     feats = []

#     # 1. Basic statistics
#     feats += [
#         np.mean(flux), np.std(flux), np.var(flux),
#         np.min(flux), np.max(flux),
#         stats.skew(flux), stats.kurtosis(flux),
#         np.ptp(flux)
#     ]

#     # 2. Percentiles & IQR
#     percentiles = np.percentile(flux, [1, 5, 10, 25, 75, 90, 95, 99])
#     feats.extend(percentiles)
#     feats.append(percentiles[4] - percentiles[3])
#     feats.append(percentiles[5] - percentiles[2])

#     # 3. Lomb–Scargle
#     try:
#         freq, power = LombScargle(time, flux).autopower(
#             minimum_frequency=1 / 100, maximum_frequency=10
#         )
#         best_freq = freq[np.argmax(power)]
#         feats.append(1 / best_freq)
#         feats.append(np.max(power))
#     except Exception:
#         feats.extend([0, 0])

#     # 4. Box Least Squares
#     try:
#         bls = BoxLeastSquares(time, flux)
#         periods = np.linspace(0.5, 30, 5000)
#         bls_power = bls.power(periods, 0.1)
#         best_idx = np.argmax(bls_power.power)
#         feats.extend([
#             bls_power.period[best_idx],
#             bls_power.depth[best_idx],
#             bls_power.duration[best_idx],
#             bls_power.power[best_idx]
#         ])
#     except Exception:
#         feats.extend([0, 0, 0, 0])

#     # 5. Autocorrelation (first 10 lags)
#     ac = np.correlate(flux - np.mean(flux), flux - np.mean(flux), mode="full")
#     ac = ac[ac.size // 2:] / ac[ac.size // 2]
#     feats.extend(ac[1:11])

#     return np.array(feats, dtype=np.float32)

# # --- Figure out expected length (from first good curve) ---
# EXPECTED_LEN = None

# # --- Process loop ---
# npz_files = [f for f in os.listdir(CURVE_DIR) if f.endswith(".npz")]
# print(f"📂 Found {len(npz_files)} lightcurves to process.")

# for fname in tqdm(npz_files, desc="Processing lightcurves"):
#     if fname in processed_set:
#         continue

#     try:
#         data = np.load(os.path.join(CURVE_DIR, fname))
#         time, flux = data["time"], data["flux"]

#         time, flux = preprocess_lightcurve(time, flux)
#         if time is None:
#             continue

#         feats = extract_features(time, flux)

#         # Set expected length from first good extraction
#         if EXPECTED_LEN is None:
#             EXPECTED_LEN = len(feats)
#             print(f"ℹ Expected feature length set to {EXPECTED_LEN}")

#         # Skip inconsistent feature vectors
#         if len(feats) != EXPECTED_LEN:
#             print(f"⚠ Skipping {fname} (feature length {len(feats)} != {EXPECTED_LEN})")
#             continue

#         features_all.append(feats)
#         files_all.append(fname)
#         processed_set.add(fname)

#     except Exception as e:
#         print(f"❌ Error processing {fname}: {e}")

# # --- Save updated features ---
# features_all = np.array(features_all, dtype=np.float32)
# files_all = np.array(files_all)
# np.savez(FEATURE_FILE, features=features_all, files=files_all)
# print(f"✅ Saved features for {len(files_all)} lightcurves to {FEATURE_FILE}")
