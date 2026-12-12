# Unpack a GGV Sim_*.exe simulator installer: find its SPIS archive and extract the files.
# Usage: python3 extract_sim.py Sim_GP160.exe OUTPUT_DIR
import sys
from spis_extract import extract
src, out = sys.argv[1], sys.argv[2]
d = open(src, 'rb').read()
i = d.find(b'SPIS\x1aLH5')
if i < 4: sys.exit('no SPIS archive found')
extract(d[i-4:], out)
