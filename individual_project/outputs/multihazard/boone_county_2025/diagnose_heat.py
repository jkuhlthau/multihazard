import sys, traceback
from pathlib import Path
sys.path.insert(0, 'individual_project/Multihazard/vulnerability')
import heat_indicator
try:
    heat_indicator.execute(Path('individual_project/Multihazard/vulnerability/boone_county_2025.json').resolve(), output_root=Path('individual_project/outputs/multihazard/boone_county_2025').resolve())
except Exception as exc:
    tb = exc.__traceback__
    while tb.tb_next:
        tb = tb.tb_next
    loc = tb.tb_frame.f_locals
    print(type(exc).__name__, exc)
    for key in ('key', 'heat_soil', 'ref', 'metrics'):
        print(key, loc.get(key))
