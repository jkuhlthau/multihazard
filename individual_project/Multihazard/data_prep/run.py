"""Run Agent 1 only; downstream stages have separate entry points."""
import argparse
from pathlib import Path
if __package__:
    from .prepare import run
else:
    from prepare import run

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=["data_prep"], required=True)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.json"))
    parser.add_argument("--only", help="Comma-separated dataset IDs for a partial run")
    parser.add_argument("--resume", type=Path, help="Reuse successful file outputs from a prior handoff with identical configuration")
    parser.add_argument("--aoi", type=Path, help="AOI polygon file; relative paths are relative to the current working directory")
    parser.add_argument("--aoi-layer", help="Layer name for a multi-layer AOI file")
    parser.add_argument("--aoi-field", help="Boundary attribute used to select an AOI, e.g. GEOID")
    parser.add_argument("--aoi-value", help="Exact attribute value, e.g. 19015; preserves leading zeros")
    parser.add_argument("--analysis-crs", help="Projected CRS in metres for vector clipping, e.g. EPSG:5070")
    args = parser.parse_args()
    overrides = {key: value for key, value in {
        "aoi": str(args.aoi.resolve()) if args.aoi else None,
        "aoi_layer": args.aoi_layer, "aoi_field": args.aoi_field,
        "aoi_value": args.aoi_value, "analysis_crs": args.analysis_crs,
    }.items() if value is not None}
    raise SystemExit(run(args.config, args.only, args.resume, overrides))
