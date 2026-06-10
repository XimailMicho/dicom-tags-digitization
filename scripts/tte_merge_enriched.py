#!/usr/bin/env python3
"""
DICOM Registry Lookup for TTE codes.

This script processes DICOM/DCM codes and creates a final merged enriched JSON file
that combines LOINC, SNOMED, and DICOM data for all TTE measurement codes.

Usage:
    python tte_merge_enriched.py --json-file dicom_tte_codes_enriched.json \
        --loinc-file dicom_tte_codes_loinc_enriched.json \
        --snomed-file dicom_tte_codes_snomed_enriched.json
"""

import json
import argparse
import sys
from typing import Dict, List
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def resolve_data_path(filename: str) -> Path:
    """Return a path inside the project data directory and ensure it exists."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / filename


def load_json_file(filepath: str) -> Dict:
    """Load a JSON file."""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"✗ File not found: {filepath}")
        return None
    except json.JSONDecodeError:
        print(f"✗ Invalid JSON in: {filepath}")
        return None


def merge_enrichments(base_data: Dict, loinc_data: Dict, snomed_data: Dict) -> Dict:
    """Merge LOINC and SNOMED enrichments into base data."""
    if not base_data:
        return None

    # Create merged result starting from base
    merged = {
        "metadata": base_data.get("metadata", {}),
        "codes_by_scheme": {
            "LOINC": [],
            "SNOMED": [],
            "DICOM": base_data.get("codes_by_scheme", {}).get("DICOM", []),
            "OTHER": base_data.get("codes_by_scheme", {}).get("OTHER", [])
        }
    }

    # Merge LOINC enrichments
    if loinc_data and "codes_by_scheme" in loinc_data:
        loinc_codes = loinc_data.get("codes_by_scheme", {}).get("LOINC", [])
        merged["codes_by_scheme"]["LOINC"] = loinc_codes
        print(f"✓ Merged {len(loinc_codes)} enriched LOINC codes")
    else:
        merged["codes_by_scheme"]["LOINC"] = base_data.get("codes_by_scheme", {}).get("LOINC", [])
        print("⚠ LOINC enrichment file not provided or invalid")

    # Merge SNOMED enrichments
    if snomed_data and "codes_by_scheme" in snomed_data:
        snomed_codes = snomed_data.get("codes_by_scheme", {}).get("SNOMED", [])
        merged["codes_by_scheme"]["SNOMED"] = snomed_codes
        print(f"✓ Merged {len(snomed_codes)} enriched SNOMED codes")
    else:
        merged["codes_by_scheme"]["SNOMED"] = base_data.get("codes_by_scheme", {}).get("SNOMED", [])
        print("⚠ SNOMED enrichment file not provided or invalid")

    return merged


def save_merged_json(data: Dict, filepath: str):
    """Save merged JSON to file."""
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"✓ Saved merged data to: {filepath}")


def main():
    parser = argparse.ArgumentParser(
        description="Merge enriched LOINC and SNOMED data into combined JSON"
    )
    parser.add_argument(
        "--json-file", "-j", default="dicom_tte_codes_enriched.json",
        help="Base enriched JSON file"
    )
    parser.add_argument(
        "--loinc-file", default="dicom_tte_codes_loinc_enriched.json",
        help="LOINC enriched JSON file"
    )
    parser.add_argument(
        "--snomed-file", default="dicom_tte_codes_snomed_enriched.json",
        help="SNOMED enriched JSON file"
    )
    parser.add_argument(
        "--output", "-o", default="dicom_tte_codes_merged.json",
        help="Output merged JSON file"
    )

    args = parser.parse_args()

    print("=" * 70)
    print("Merge Enriched Data - TTE Codes")
    print("=" * 70)

    args.json_file = str(resolve_data_path(args.json_file))
    args.loinc_file = str(resolve_data_path(args.loinc_file))
    args.snomed_file = str(resolve_data_path(args.snomed_file))
    args.output = str(resolve_data_path(args.output))

    # Load files
    print(f"\nLoading JSON files...")
    base_data = load_json_file(args.json_file)
    loinc_data = load_json_file(args.loinc_file)
    snomed_data = load_json_file(args.snomed_file)

    if not base_data:
        print("Failed to load base JSON file. Exiting.")
        sys.exit(1)

    # Merge
    print(f"\nMerging enrichments...")
    merged = merge_enrichments(base_data, loinc_data, snomed_data)

    if not merged:
        print("Merge failed. Exiting.")
        sys.exit(1)

    # Save
    print(f"\nSaving merged data...")
    save_merged_json(merged, args.output)

    # Summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    total_codes = (
        len(merged["codes_by_scheme"].get("LOINC", [])) +
        len(merged["codes_by_scheme"].get("SNOMED", [])) +
        len(merged["codes_by_scheme"].get("DICOM", [])) +
        len(merged["codes_by_scheme"].get("OTHER", []))
    )
    print(f"Total codes in merged file: {total_codes}")
    print(f"  - LOINC: {len(merged['codes_by_scheme'].get('LOINC', []))}")
    print(f"  - SNOMED: {len(merged['codes_by_scheme'].get('SNOMED', []))}")
    print(f"  - DICOM: {len(merged['codes_by_scheme'].get('DICOM', []))}")
    print(f"  - OTHER: {len(merged['codes_by_scheme'].get('OTHER', []))}")
    print(f"\nNext step: Merge with Excel data for normal ranges")
    print("=" * 70)


if __name__ == "__main__":
    main()

