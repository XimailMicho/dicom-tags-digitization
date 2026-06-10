#!/usr/bin/env python3
"""
Export merged TTE JSON to an Excel workbook

Reads the merged JSON produced by `tte_merge_enriched.py` (default: ../data/dicom_tte_codes_merged.json)
and writes a formatted Excel file with one row per code and useful columns for manual review.

Usage:
    python export_to_excel.py
    python export_to_excel.py --json ../data/dicom_tte_codes_merged.json --output ../data/dicom_tte_codes.xlsx

"""
from pathlib import Path
import json
import argparse
from typing import Dict, Any, List
import pandas as pd


DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def resolve_data_path(filename: str) -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / filename


def load_merged_json(filepath: Path) -> Dict[str, Any]:
    if not filepath.exists():
        raise FileNotFoundError(f"Merged JSON not found: {filepath}")
    with open(filepath, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_v2_loinc_data(filepath: Path) -> Dict[str, Any]:
    """Load v2 LOINC format (list of flat dicts) and return code -> entry map."""
    if not filepath.exists():
        return {}
    try:
        data = json.loads(filepath.read_text(encoding='utf-8'))
        if not isinstance(data, list):
            return {}
        result = {}
        for entry in data:
            code = entry.get('loinc_code')
            if code:
                result[str(code)] = entry
        return result
    except Exception:
        return {}


def merge_v2_units_into_data(data: Dict[str, Any], v2_map: Dict[str, Any]) -> Dict[str, Any]:
    """Merge v2 LOINC units into enriched data structure."""
    if not v2_map:
        return data
    loinc_list = data.get('codes_by_scheme', {}).get('LOINC', [])
    for item in loinc_list:
        code = item.get('code_value')
        if not code:
            continue
        v2_entry = v2_map.get(str(code))
        if not v2_entry:
            continue
        # Update loinc enrichment if missing
        loinc = item.setdefault('api_enrichment', {}).setdefault('loinc', {})
        if not loinc.get('display') and v2_entry.get('loinc_display'):
            loinc['display'] = v2_entry.get('loinc_display')
        if not loinc.get('shortname') and v2_entry.get('loinc_shortname'):
            loinc['shortname'] = v2_entry.get('loinc_shortname')
        if not loinc.get('long_name') and v2_entry.get('loinc_long_name'):
            loinc['long_name'] = v2_entry.get('loinc_long_name')
        if not loinc.get('units') and v2_entry.get('loinc_units'):
            loinc['units'] = v2_entry.get('loinc_units')
        if not loinc.get('scale') and v2_entry.get('loinc_scale'):
            loinc['scale'] = v2_entry.get('loinc_scale')
        # Update manual enrichment unit if still empty
        manual = item.setdefault('manual_enrichment', {})
        if not manual.get('unit') and loinc.get('units'):
            manual['unit'] = loinc.get('units')
    return data


def flatten_codes(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    schemes = data.get('codes_by_scheme', {})

    def extract_unit_from_display(display: str):
        if not display:
            return None
        import re
        m = re.search(r"\[(.*?)\]", display)
        if m:
            return m.group(1).strip()
        return None

    for scheme_name, items in schemes.items():
        for item in items:
            manual = item.get('manual_enrichment', {}) or {}
            api = item.get('api_enrichment', {}) or {}
            loinc = api.get('loinc', {}) or {}
            snomed = api.get('snomed', {}) or {}
            dcm = api.get('dcm', {}) or {}

            name = item.get('code_meaning') or loinc.get('display') or snomed.get('preferred_term') or dcm.get('definition')
            abbreviation = manual.get('abbreviation')
            unit = manual.get('unit') or loinc.get('units')
            if not unit:
                # fallback: try to extract unit hint from LOINC display (e.g. "... [Length]")
                unit = extract_unit_from_display(loinc.get('display'))

            row = {
                'Coding Scheme': scheme_name,
                'Code': item.get('code_value'),
                'Abbreviation': abbreviation,
                'Unit': unit,
                'Name': name,
                'LOINC Display': loinc.get('display'),
                'LOINC ShortName': loinc.get('shortname'),
                'SNOMED Preferred': snomed.get('preferred_term'),
                'DCM Definition': dcm.get('definition'),
                'Normal Lower': manual.get('normal_range_lower'),
                'Normal Upper': manual.get('normal_range_upper'),
                'Gender Specific': manual.get('gender_specific', False),
                'Male Lower': manual.get('male_lower'),
                'Male Upper': manual.get('male_upper'),
                'Female Lower': manual.get('female_lower'),
                'Female Upper': manual.get('female_upper'),
                'CID Source': item.get('cid_source'),
                'Source': manual.get('source')
            }

            rows.append(row)

    return rows


def auto_adjust_column_widths(ws, df: pd.DataFrame):
    for i, col in enumerate(df.columns, 1):
        max_length = max(
            [len(str(col))] + [len(str(v)) for v in df[col].fillna('')]
        )
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = min(max_length + 2, 60)


def export_excel(rows: List[Dict[str, Any]], output_path: Path):
    df = pd.DataFrame(rows)

    # Order columns sensibly
    cols = [
        'Coding Scheme', 'Code', 'Abbreviation', 'Unit', 'Name',
        'LOINC Display', 'LOINC ShortName', 'SNOMED Preferred', 'DCM Definition',
        'Normal Lower', 'Normal Upper', 'Gender Specific',
        'Male Lower', 'Male Upper', 'Female Lower', 'Female Upper',
        'CID Source', 'Source'
    ]

    cols = [c for c in cols if c in df.columns]
    df = df[cols]

    # Write to Excel
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='All Codes', index=False)

        # Basic formatting: adjust column widths
        workbook = writer.book
        ws = writer.sheets['All Codes']
        try:
            auto_adjust_column_widths(ws, df)
        except Exception:
            pass

    print(f"Saved Excel workbook to: {output_path}")


def main():
    parser = argparse.ArgumentParser(description='Export merged TTE JSON to Excel')
    parser.add_argument('--json', '-j', default='dicom_tte_codes_merged.json', help='Merged JSON file (in data dir)')
    parser.add_argument('--output', '-o', default='dicom_tte_codes.xlsx', help='Output Excel filename (in data dir)')
    args = parser.parse_args()

    json_path = resolve_data_path(args.json)
    output_path = resolve_data_path(args.output)

    try:
        data = load_merged_json(json_path)
    except FileNotFoundError:
        # Fallback: try base enriched file
        fallback = resolve_data_path('dicom_tte_codes_enriched.json')
        print(f"Merged JSON not found at {json_path}. Trying fallback {fallback}")
        data = load_merged_json(fallback)

    # Try to load and merge v2 LOINC data for better units
    v2_path = resolve_data_path('loinc_enriched.json')
    v2_map = load_v2_loinc_data(v2_path)
    if v2_map:
        print(f"Merging {len(v2_map)} LOINC entries from v2 format")
        data = merge_v2_units_into_data(data, v2_map)

    rows = flatten_codes(data)
    export_excel(rows, output_path)


if __name__ == '__main__':
    main()

