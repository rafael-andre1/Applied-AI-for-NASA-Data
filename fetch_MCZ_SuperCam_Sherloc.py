# --------------------------
# -       Libraries        -
# --------------------------

import os
import re
from tqdm import tqdm
import json
import requests
import pandas as pd
from pathlib import Path
from PIL import Image
import numpy as np
import datetime

from concurrent.futures import ThreadPoolExecutor, as_completed


# --------------------------
# -    Global Variables    -
# --------------------------

# Path to your API key file
KEY_FILE = "key.txt"

# API base URL
BASE_URL_NEEDS_KEY = "https://api.nasa.gov/mars-photos/api/v1/rovers"
BASE_URL = "http://mars-photos.herokuapp.com/api/v1/rovers"

# Safe storage check

MAX_SIZE_GB = 40
CHECK_INTERVAL = 50  # sols

# Loads the NASA API key from a text file
if not os.path.exists(KEY_FILE): raise FileNotFoundError(f"API key file not found: {KEY_FILE}")
with open(KEY_FILE, "r") as f: API_KEY = f.read().strip()

session_time = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
log_path = Path(f"download_log_{session_time}.log")

cameras = {
    "MCZ_RIGHT": "Mast Camera Zoom - Right",
    "MCZ_LEFT": "Mast Camera Zoom - Left",
    "SHERLOC_WATSON": "SHERLOC WATSON Camera",
    "SUPERCAM_RMI": "SuperCam"
}

MARS_SOL_SECONDS = 88775.244  # length of a Martian sol in seconds


# ---------------------------
# -       Utilities         -
# ---------------------------


def drop_allna_cols(df: pd.DataFrame, name: str = "df") -> pd.DataFrame:
    """Drop all-NaN columns and log if any were removed."""
    before_cols = set(df.columns)
    cleaned = df.dropna(axis=1, how="all")
    after_cols = set(cleaned.columns)

    dropped = before_cols - after_cols
    if dropped:
        with open(log_path, "a") as logf:
            logf.write(f"\n     ISSUE - {name}: dropped all-NaN columns -> {list(dropped)}")
    return cleaned

def folderSize(folder_path):
    total = 0
    for dirpath, dirnames, filenames in os.walk(folder_path):
        for f in filenames:
            fp = os.path.join(dirpath, f)
            if os.path.isfile(fp):
                total += os.path.getsize(fp)
    return total / (1024 ** 3)  # convert bytes to GB

def cleanID(path):
    path_str = str(path)  # convert Path to string
    parts = path_str.split("\\")
    if len(parts) > 2:
        return "\\".join(parts[2:])
    return path_str

def getHour(filename):
    # Extracts the mission clock from the filename and returns LMST as HH:MM:SS.
    match = re.search(r'(\d{10})', filename)
    if match:
        rmc = int(match.group(1))
        seconds_into_sol = rmc % MARS_SOL_SECONDS
        mars_seconds_in_day = 24 * 3600
        lmst_seconds = seconds_into_sol / MARS_SOL_SECONDS * mars_seconds_in_day

        hours = int(lmst_seconds // 3600)
        minutes = int((lmst_seconds % 3600) // 60)
        seconds = int(lmst_seconds % 60)

        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    print("TIME ERROR ON ", filename)
    return None

def sortDfNew(df_new, column_name='img_src'):
    """
    Sorts a DataFrame of photos by the hour extracted from the filenames.
    
    Parameters:
        df_new (pd.DataFrame): DataFrame containing photo info.
        column_name (str): Name of the column with filenames/URLs (default 'img_src').
    
    Returns:
        pd.DataFrame: Sorted DataFrame by hour.
    """


    df_new = df_new.copy()
    df_new['hour'] = df_new[column_name].apply(getHour)
    df_new = df_new.sort_values(by='hour').reset_index(drop=True)
    return df_new

cameras_all = {
    "EDL_RUCAM": "Rover Up-Look Camera",
    "EDL_RDCAM": "Rover Down-Look Camera",
    "EDL_DDCAM": "Descent Stage Down-Look Camera",
    "EDL_PUCAM1": "Parachute Up-Look Camera A",
    "EDL_PUCAM2": "Parachute Up-Look Camera B",
    "NAVCAM_LEFT": "Navigation Camera - Left",
    "NAVCAM_RIGHT": "Navigation Camera - Right",
    "MCZ_RIGHT": "Mast Camera Zoom - Right",
    "MCZ_LEFT": "Mast Camera Zoom - Left",
    "FRONT_HAZCAM_LEFT_A": "Front Hazard Avoidance Camera - Left",
    "FRONT_HAZCAM_RIGHT_A": "Front Hazard Avoidance Camera - Right",
    "REAR_HAZCAM_LEFT": "Rear Hazard Avoidance Camera - Left",
    "REAR_HAZCAM_RIGHT": "Rear Hazard Avoidance Camera - Right",
    "SKYCAM": "MEDA Skycam",
    "SHERLOC_WATSON": "SHERLOC WATSON Camera"
}

# ----------------------------
# -    Fetch Rover Photos    -
# ----------------------------

def fetchPhotos(rover: str = "perseverance", sol: int = 1000, earth_date: str = None, camera: str = None) -> pd.DataFrame:
    
    """
    Fetch ALL photos for a given rover/sol/camera across ALL pages.
    Logs each page size. Returns a single combined DataFrame (can be empty).
    """
    
    params = {}
    if earth_date: params["earth_date"] = earth_date
    else: params["sol"] = sol
    if camera: params["camera"] = camera

    all_data = []
    page = 1
    url = f"{BASE_URL}/{rover}/photos"

    # Fetches data from every page
    while True:
        params["page"] = page
        response = requests.get(url, params=params)
        if response.status_code != 200:
            raise RuntimeError(f"Error {response.status_code}: {response.text}")

        data = response.json().get("photos", [])
        with open(log_path, "a") as logf:
            logf.write(f"\n\n     Camera: {camera}     Page: {page} -> photos={len(data)}_")

        if not data:
            with open(log_path, "a") as logf:
                logf.write(f"\n     Finished {camera} extraction in page {page}")
            break

        all_data.extend(data)
        page += 1

    return pd.DataFrame(all_data)


# --------------------------
# -   Downloading Images   -
# --------------------------

def imgDown(url: str, sol: int | None = None, num: int | None = None, camera: str | None = None, save_dir: str = "cameraImages") -> Path:
    
    """
    Save image as {save_dir}/{camera}/{camera}_{sol}_{num:04d}.jpg
    Bypass hotlinking with a browser-like User-Agent.
    """
    headers = {
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/115.0.0.0 Safari/537.36")
    }

    # Creates directory for each camera that is found
    root = Path(save_dir)
    cam_dir = root / (camera or "unknown")
    cam_dir.mkdir(parents=True, exist_ok=True)

    # Zero-pad numbering for nice sorting: 0001, 0002, ...
    num_str = f"{int(num):04d}" if num is not None else "0000"
    filename = cam_dir / f"{camera}_{sol}_{num_str}.jpg"

    # Skip if already exists (for no-delete re-runs)
    if filename.exists():
        with open(log_path, "a") as logf:
            logf.write(f"\n     ISSUE - Skipped (exists): {filename}")
        return filename

    # Download image from dataframe url
    r = requests.get(url, headers=headers, stream=True)
    if r.status_code == 200:
        with open(filename, "wb") as f:
            for chunk in r.iter_content(8192):
                f.write(chunk)
        with open(log_path, "a") as logf:
            logf.write(f"\n     Saved: {filename}")
        return filename
    else:
        raise RuntimeError(f"Failed to download {url} | Status {r.status_code}")

# --------------------------
# -    Building Dataset    -
# --------------------------


def updateDf_Sequential(sol, camera, df_prev=None):

    # Creates df with all photos, from every page related to (camera, sol)
    df_new = fetchPhotos(camera=camera, sol=sol)

    if len(df_new) != 0:

        # Attempts approximate hourly ordering 
        # (helps with preserving sequential nature, not foolproof!)
        df_new = sortDfNew(df_new=df_new)
        num=0
        image_ids = []
        for img_url in df_new["img_src"]:
            # Downloads image with correct numbering and order
            img_id = imgDown(img_url, camera=camera, sol=sol, num=num)
            image_ids.append(cleanID(img_id))
            num += 1

        df_new["ImageID"] = image_ids

        # Checks how many entries were added
        new_entries = len(df_new)  

        # Updates or creates dataframe
        if df_prev is not None:
            if df_prev.empty: print("DF_PREV IS EMPTY!!!!")
            else: 
                df_prev = drop_allna_cols(df_prev, name="df_prev")
                df_new  = drop_allna_cols(df_new,  name="df_new")
                df_return = pd.concat([df_prev, df_new])
        else: df_return = df_new

        # Returns updated dataframe number of new entries added
        return df_return, new_entries
    
    # If there are no images, remain df
    return df_prev, 0

from concurrent.futures import ThreadPoolExecutor, as_completed

def updateDf(sol, camera, df_prev=None, max_workers=8):

    df_new = fetchPhotos(camera=camera, sol=sol)

    if len(df_new) == 0:
        return df_prev, 0

    # Approximate hourly ordering
    df_new = sortDfNew(df_new=df_new)
    image_urls = df_new["img_src"].tolist()

    # Prepare args with proper index for numbering
    args_list = [(url, sol, idx, camera) for idx, url in enumerate(image_urls)]

    image_ids = [None] * len(args_list)  # placeholder to preserve order

    def download_wrapper(arg):
        url, sol, num, camera = arg
        path = imgDown(url, sol=sol, num=num, camera=camera)
        return num, cleanID(path)

    # Multi-threaded download
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(download_wrapper, arg) for arg in args_list]
        for future in as_completed(futures):
            num, img_id = future.result()
            image_ids[num] = img_id  # preserve order

    df_new["ImageID"] = image_ids

    # Merge with previous dataframe
    if df_prev is not None:
        df_prev = drop_allna_cols(df_prev, name="df_prev")
        df_new  = drop_allna_cols(df_new,  name="df_new")
        df_return = pd.concat([df_prev, df_new])
    else:
        df_return = df_new

    return df_return, len(df_new)


# --------------------------
# -          Main          -
# --------------------------


if __name__ == "__main__":
    with open("jsonPreprocessing\outputs\sols_with_coordinates.txt", "r", encoding="utf-8") as f:
        sols_to_process = json.load(f) 
    
    rover = "perseverance"
    cameras = {
        "MCZ_RIGHT": "Mast Camera Zoom - Right",
        "MCZ_LEFT": "Mast Camera Zoom - Left",
        "SHERLOC_WATSON": "SHERLOC WATSON Camera",
        "SUPERCAM_RMI": "SuperCam"
    }

    df_all = None  # holds everything accumulated in this run
    idx = 0

    for sol in tqdm(sols_to_process, desc="Processing Sols..."):

        if idx % CHECK_INTERVAL == 0 and Path("cameraImages").exists():
            size_gb = folderSize(Path("cameraImages"))
            if size_gb > MAX_SIZE_GB:
                print(f"WARNING: cameraImages folder is {size_gb:.2f} GB > {MAX_SIZE_GB} GB. Stopping gracefully.")
                break

        with open(log_path, "a") as logf:
            logf.write(f"\n\n\n{' '*24}#{'-'*25} {sol} {'-'*25}#\n")

        for camera in cameras.keys():
            df_all, new_count = updateDf(sol=sol,
                                         camera=camera,
                                         df_prev=df_all)

            with open(log_path, "a") as logf:
                logf.write(f"\n     Added {new_count} new records for {camera} at sol {sol}")

        idx += 1

    # Save CSV 
    csv_path = Path("csvs") / f"{rover}_rawUrl.csv"
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    if csv_path.exists() and df_all is not None:
        df_existing = pd.read_csv(csv_path)
        df_combined = pd.concat([df_all, df_existing], ignore_index=True)
    else: df_combined = df_all

    # Drop duplicates by image 'id' if present
    if "id" in df_combined.columns:
        df_combined_n = df_combined.drop_duplicates(subset=["id"], keep="first").reset_index(drop=True)
        countdup = abs(len(df_combined) - len(df_combined_n))
        if countdup != 0: print(f"DELETED {countdup} DUPLICATE ENTRIES!")
        df_combined = df_combined_n

    # Only pertinent csv columns
    df_combined = df_combined[["id","sol","earth_date","hour","ImageID"]]
    df_combined.to_csv(csv_path, index=False)
    print(f"Saved {len(df_combined)} total records to {csv_path}")

