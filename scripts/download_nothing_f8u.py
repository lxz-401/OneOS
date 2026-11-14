#!/usr/bin/env python3
import concurrent.futures
import hashlib
import os
import sys
import urllib.request
import time

DEST_DIR = "/home/lxz/Downloads/oneos_nothing_f8u"
os.makedirs(DEST_DIR, exist_ok=True)

with open("/home/lxz/Projects/GitHub/OneOS/app-android/packages/nothing-f8u.sha256") as f:
    needed = [line.strip().split() for line in f if line.strip() and not line.startswith("#")]

with open("/home/lxz/Projects/GitHub/OneOS/app-android/packages/remote.txt") as f:
    remotes = dict(line.strip().split(None, 1) for line in f if line.strip() and not line.startswith("#"))

with open("/home/lxz/Projects/GitHub/OneOS/app-android/packages/sizes.txt") as f:
    sizes = dict(line.strip().split() for line in f if line.strip() and not line.startswith("#"))

def download_one(item):
    sha, name = item
    dest_path = os.path.join(DEST_DIR, name)
    expected_size = int(sizes.get(sha, -1))
    
    if os.path.isfile(dest_path):
        if expected_size == -1 or os.path.getsize(dest_path) == expected_size:
            with open(dest_path, "rb") as df:
                if hashlib.sha256(df.read()).hexdigest() == sha:
                    print(f"[CACHED] {name}")
                    return True, name, 0

    url = f"https://github.com/fahadalijaved/OneOS-files/releases/download/sets-1/{sha}"
    req = urllib.request.Request(url, headers={"User-Agent": "OneOS-Deploy/1.0"})
    
    tmp_path = dest_path + ".tmp"
    retries = 3
    for attempt in range(retries):
        try:
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=30) as resp, open(tmp_path, "wb") as out_f:
                h = hashlib.sha256()
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out_f.write(chunk)
                    h.update(chunk)
            
            calc_sha = h.hexdigest()
            if calc_sha != sha:
                os.remove(tmp_path)
                print(f"[RETRY {attempt+1}] {name}: hash mismatch")
                continue
            
            os.replace(tmp_path, dest_path)
            dt = time.time() - t0
            sz_mb = os.path.getsize(dest_path) / (1024 * 1024)
            print(f"[OK] {name} ({sz_mb:.2f} MB in {dt:.1f}s)")
            return True, name, os.path.getsize(dest_path)
        except Exception as e:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            print(f"[RETRY {attempt+1}] {name}: {e}")
            time.sleep(2)
            
    print(f"[FAILED] {name}")
    return False, name, 0

print(f"Starting download of {len(needed)} files into {DEST_DIR}...")
t_start = time.time()
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
    results = list(executor.map(download_one, needed))

success_count = sum(1 for ok, _, _ in results if ok)
total_bytes = sum(b for _, _, b in results)
total_time = time.time() - t_start

print(f"\nFinished: {success_count}/{len(needed)} downloaded successfully.")
print(f"Total time: {total_time:.1f}s. Total transferred: {total_bytes / (1024*1024):.2f} MB.")
if success_count < len(needed):
    sys.exit(1)
