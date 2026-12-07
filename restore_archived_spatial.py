"""Restore exact county GeoPackages from the small gzip files in this repository.

Run from any directory with Python 3. Existing files are never overwritten.
"""
from pathlib import Path
import gzip
import shutil

ROOT=Path(__file__).resolve().parent
for archive in sorted((ROOT/'individual_project').rglob('*.gpkg.gz')):
    target=archive.with_suffix('')
    if target.exists():
        print('Already present:',target.relative_to(ROOT))
        continue
    with gzip.open(archive,'rb') as src,target.open('xb') as dst:
        shutil.copyfileobj(src,dst)
    print('Restored:',target.relative_to(ROOT))
