 #!/usr/bin/env python3
"""
Apply LOINC v2 results into the enriched JSON structure.

Reads:
 - base enriched JSON: ../data/dicom_tte_codes_enriched.json
 - v2 results: ../data/loinc_enriched.json (list of dicts produced by tte_loinc_data_v2.py)

Produces:
 - ../data/dicom_tte_codes_loinc_enriched_v2.json (base structure with api_enrichment.loinc filled from v2)

Usage:
    python apply_loinc_v2.py --base dicom_tte_codes_enriched.json --v2 loinc_enriched.json --output dicom_tte_codes_loinc_enriched_v2.json

"""
from pathlib import Path
import json
import argparse
from typing import Dict, Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def resolve(p: str) -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / p


def load_json(p: Path):
    if not p.exists():
        raise FileNotFoundError(p)
    return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser = argparse.ArgumentParser(description='Apply LOINC v2 results into enriched JSON')
    parser.add_argument('--base', '-b', default='dicom_tte_codes_enriched.json')
    parser.add_argument('--v2', '-v', default='loinc_enriched.json')
    parser.add_argument('--output', '-o', default='dicom_tte_codes_loinc_enriched_v2.json')
    args = parser.parse_args()

    base_path = resolve(args.base)
    v2_path = resolve(args.v2)
    out_path = resolve(args.output)

    print('Loading base:', base_path)
    base = load_json(base_path)
    print('Loading v2 results:', v2_path)
    v2 = load_json(v2_path)

    # Build map from code -> v2 entry
    v2_map = {}
    if isinstance(v2, list):
        for e in v2:
            code = e.get('loinc_code') or e.get('code') or e.get('query_code')
            if code:
                v2_map[str(code)] = e
    elif isinstance(v2, dict):
        # try to detect list inside dict
        if 'result' in v2 and isinstance(v2['result'], list):
            for e in v2['result']:
                code = e.get('loinc_code') or e.get('code') or e.get('query_code')
                if code:
                    v2_map[str(code)] = e

    loinc_list = base.get('codes_by_scheme', {}).get('LOINC', [])
    updated = 0
    for item in loinc_list:
        code = item.get('code_value')
        if not code:
            continue
        src = v2_map.get(str(code))
        if not src:
            continue
        # update api_enrichment.loinc fields
        loinc = item.setdefault('api_enrichment', {}).setdefault('loinc', {})
        # v2 keys may be 'loinc_display','loinc_shortname','loinc_long_name','loinc_units','loinc_scale','loinc_method','loinc_status','api_success'
        if 'loinc_display' in src and src.get('loinc_display'):
            loinc['display'] = src.get('loinc_display')
        if 'loinc_shortname' in src and src.get('loinc_shortname'):
            loinc['shortname'] = src.get('loinc_shortname')
        if 'loinc_long_name' in src and src.get('loinc_long_name'):
            loinc['long_name'] = src.get('loinc_long_name')
        if 'loinc_units' in src and src.get('loinc_units'):
            loinc['units'] = src.get('loinc_units')
        if 'loinc_scale' in src and src.get('loinc_scale'):
            loinc['scale'] = src.get('loinc_scale')
        if 'loinc_method' in src and src.get('loinc_method'):
            loinc['method'] = src.get('loinc_method')
        if 'loinc_status' in src and src.get('loinc_status'):
            loinc['status'] = src.get('loinc_status')
        # set query_status
        loinc['query_status'] = 'success' if src.get('api_success') else 'failed'

        # also, if manual unit missing, fill it from loinc units
        manual = item.setdefault('manual_enrichment', {})
        if not manual.get('unit') and loinc.get('units'):
            manual['unit'] = loinc.get('units')

        updated += 1

    print(f'Updated {updated} LOINC items from v2 results')

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(base, indent=2, ensure_ascii=False), encoding='utf-8')
    print('Saved updated enriched file to', out_path)


if __name__ == '__main__':
    main()

