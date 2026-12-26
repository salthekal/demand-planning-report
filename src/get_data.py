"""Download the raw data (UCI Online Retail II, 1,067,371 invoice lines) into data/raw/online_retail_ii.pkl.

The file comes from the R data package github.com/allanvc/onlineretail2, a copy of UCI dataset 502.
Run: python src/get_data.py
"""
import os
import subprocess
import pyreadr

RAW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "raw")
PKG = os.path.join(RAW, "onlineretail2")

os.makedirs(RAW, exist_ok=True)
if not os.path.exists(PKG):
    subprocess.run(["git", "clone", "--depth", "1", "https://github.com/allanvc/onlineretail2", PKG], check=True)
df = pyreadr.read_r(os.path.join(PKG, "data", "onlineretail2.rda"))["onlineretail2"]
df.to_pickle(os.path.join(RAW, "online_retail_ii.pkl"))
print(f"{len(df):,} lines, {df.InvoiceDate.min()} to {df.InvoiceDate.max()}")
