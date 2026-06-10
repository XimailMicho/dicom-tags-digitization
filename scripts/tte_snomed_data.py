#!/usr/bin/env python3
"""
SNOMED CT API Query Script for TTE Echocardiography Measurements

This script:
1. Reads the enriched JSON file created by main.py
2. Extracts SNOMED/SRT codes from the JSON
3. Queries the SNOMED CT browser API for each code
4. Updates the JSON with enriched SNOMED data

Requirements:
- pip install requests

SNOMED CT Browser: https://browser.ihtsdotools.org/snowstorm/snomed-ct/browser

Usage:
    python tte_snomed_data.py --json-file dicom_tte_codes_enriched.json \
        --output dicom_tte_codes_snomed_enriched.json
"""

import requests
import json
import argparse
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

# SNOMED CT Browser API
SNOMED_BROWSER_BASE = "https://browser.ihtsdotools.org/snowstorm/snomed-ct"
SNOMED_API_BASE = "https://browser.ihtsdotools.org/snowstorm/snomed-ct/browser"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def resolve_data_path(filename: str) -> Path:
    """Return a path inside the project data directory and ensure it exists."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / filename


class SNOMEDAPIClient:
    """Client for SNOMED CT browser API."""

    def __init__(self, timeout: int = 30):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "Accept": "application/json"
        })

    def lookup_code(self, snomed_code: str) -> Optional[Dict]:
        """
        Lookup a SNOMED CT code.

        The SNOMED CT browser provides a public API (no auth needed).
        We'll use the Snowstorm API which is the backend for the browser.
        """
        # Try the Snowstorm FHIR API first
        url = f"{SNOMED_BROWSER_BASE}/MAIN/concepts/{snomed_code}"

        try:
            print(f"    Querying SNOMED API for: {snomed_code}")
            response = self.session.get(url, timeout=self.timeout)

            if response.status_code == 404:
                print(f"    ✗ Code {snomed_code} not found in SNOMED CT")
                return None
            elif response.status_code != 200:
                print(f"    ✗ HTTP {response.status_code}")
                return None

            print(f"    ✓ Success")
            return response.json()

        except requests.exceptions.RequestException as e:
            print(f"    ✗ Request failed - {e}")
            return None

        finally:
            time.sleep(0.3)  # Be polite to the API


def parse_snomed_response(response: Dict, original_code: Dict) -> Dict:
    """Parse SNOMED CT response and update the original code structure."""
    result = {
        "code_value": original_code.get("code_value"),
        "code_meaning": original_code.get("code_meaning"),
        "cid_source": original_code.get("cid_source"),
        "coding_scheme": original_code.get("coding_scheme"),
        "api_enrichment": {
            "loinc": original_code.get("api_enrichment", {}).get("loinc", {
                "display": None,
                "shortname": None,
                "long_name": None,
                "units": None,
                "scale": None,
                "method": None,
                "status": None,
                "query_status": "pending"
            }),
            "snomed": {
                "preferred_term": None,
                "fully_specified_name": None,
                "definition": None,
                "active": None,
                "query_status": "failed"
            },
            "dcm": original_code.get("api_enrichment", {}).get("dcm", {
                "definition": None,
                "query_status": "pending"
            })
        },
        "manual_enrichment": original_code.get("manual_enrichment", {
            "abbreviation": None,
            "unit": None,
            "normal_range_lower": None,
            "normal_range_upper": None,
            "gender_specific": False,
            "male_lower": None,
            "male_upper": None,
            "female_lower": None,
            "female_upper": None,
            "source": None
        })
    }

    if not response:
        return result

    try:
        # Extract SNOMED CT data
        if "preferredTerm" in response:
            result["api_enrichment"]["snomed"]["preferred_term"] = response["preferredTerm"]

        if "fsn" in response and "term" in response["fsn"]:
            result["api_enrichment"]["snomed"]["fully_specified_name"] = response["fsn"]["term"]

        if "definitions" in response and len(response["definitions"]) > 0:
            result["api_enrichment"]["snomed"]["definition"] = response["definitions"][0].get("term")

        if "active" in response:
            result["api_enrichment"]["snomed"]["active"] = response["active"]

        result["api_enrichment"]["snomed"]["query_status"] = "success"

    except Exception as e:
        print(f"    ✗ Parse error - {e}")
        return result

    return result


def load_enriched_json(json_file: str) -> Dict:
    """Load the enriched JSON file with all codes."""
    print(f"\nLoading enriched codes from: {json_file}")
    try:
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        print(f"  ✓ Loaded successfully")
        return data
    except Exception as e:
        print(f"  ✗ Error loading file: {e}")
        return None


def extract_snomed_codes(enriched_data: Dict) -> List[Dict]:
    """Extract SNOMED codes from enriched data structure."""
    snomed_codes = []

    if not enriched_data or "codes_by_scheme" not in enriched_data:
        return snomed_codes

    snomed_codes = enriched_data.get("codes_by_scheme", {}).get("SNOMED", [])
    print(f"  Found {len(snomed_codes)} SNOMED codes to query")

    return snomed_codes


def query_snomed_codes(client: SNOMEDAPIClient, snomed_codes: List[Dict], delay: float = 0.3) -> List[Dict]:
    """Query SNOMED API for each code and return enriched results."""
    results = []
    success_count = 0
    fail_count = 0

    print(f"\nQuerying {len(snomed_codes)} SNOMED codes...")
    print("=" * 70)

    for i, code_entry in enumerate(snomed_codes, 1):
        code_value = code_entry.get("code_value")
        code_meaning = code_entry.get("code_meaning", "")

        print(f"[{i}/{len(snomed_codes)}] {code_value}: {code_meaning[:50]}...")

        response = client.lookup_code(code_value)

        if response:
            enriched = parse_snomed_response(response, code_entry)
            success_count += 1
        else:
            enriched = parse_snomed_response(None, code_entry)
            fail_count += 1

        results.append(enriched)
        time.sleep(delay)

    print("=" * 70)
    print(f"\nQuery complete: {success_count} successful, {fail_count} failed")

    return results


def update_enriched_json(enriched_data: Dict, updated_snomed_codes: List[Dict]) -> Dict:
    """Update the enriched JSON with API query results."""
    if not enriched_data or "codes_by_scheme" not in enriched_data:
        return enriched_data

    # Replace SNOMED codes with updated versions
    enriched_data["codes_by_scheme"]["SNOMED"] = updated_snomed_codes

    # Update metadata counts
    enriched_data["metadata"]["codes_by_scheme"]["SNOMED"] = len(updated_snomed_codes)

    return enriched_data


def main():
    parser = argparse.ArgumentParser(
        description="Query SNOMED CT API for TTE measurements and enrich JSON file"
    )
    parser.add_argument(
        "--json-file", "-j", default="dicom_tte_codes_enriched.json",
        help="Path to enriched JSON file (from main.py)"
    )
    parser.add_argument(
        "--output", "-o", default="dicom_tte_codes_snomed_enriched.json",
        help="Output enriched JSON file with SNOMED data"
    )
    parser.add_argument(
        "--delay", "-d", type=float, default=0.3,
        help="Delay between API calls in seconds"
    )
    parser.add_argument(
        "--limit", "-l", type=int, default=None,
        help="Limit number of codes to query (for testing)"
    )

    args = parser.parse_args()

    print("=" * 70)
    print("SNOMED CT API - TTE Codes Enrichment")
    print("=" * 70)

    args.json_file = str(resolve_data_path(args.json_file))
    args.output = str(resolve_data_path(args.output))

    # Load enriched JSON
    enriched_data = load_enriched_json(args.json_file)
    if not enriched_data:
        print("Failed to load JSON file. Exiting.")
        sys.exit(1)

    # Extract SNOMED codes
    snomed_codes = extract_snomed_codes(enriched_data)

    if not snomed_codes:
        print("No SNOMED codes found in JSON file. Exiting.")
        sys.exit(1)

    # Apply limit if specified
    if args.limit:
        snomed_codes = snomed_codes[:args.limit]
        print(f"Limited to {args.limit} codes for testing")

    # Initialize API client
    print(f"\nInitializing SNOMED CT API client...")
    print(f"  Base URL: {SNOMED_BROWSER_BASE}")
    print(f"  Note: SNOMED CT browser API is public (no authentication needed)")

    client = SNOMEDAPIClient()

    # Query all SNOMED codes
    updated_codes = query_snomed_codes(client, snomed_codes, args.delay)

    # Update enriched JSON
    enriched_data = update_enriched_json(enriched_data, updated_codes)

    # Save updated JSON
    print(f"\nSaving updated enriched data to: {args.output}")
    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(enriched_data, f, indent=2, ensure_ascii=False)
    print("✓ Saved successfully")

    # Print summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)

    success_count = sum(1 for c in updated_codes
                       if c.get("api_enrichment", {}).get("snomed", {}).get("query_status") == "success")
    fail_count = len(updated_codes) - success_count

    print(f"Total SNOMED codes queried: {len(updated_codes)}")
    print(f"Successful API queries: {success_count}")
    print(f"Failed API queries: {fail_count}")
    print(f"\nOutput file: {args.output}")
    print("\n✓ Enrichment process complete!")
    print("  Files created:")
    print(f"    - Input: dicom_tte_codes_enriched.json (original)")
    print(f"    - Output: {args.output} (with SNOMED data enriched)")
    print("\n  Next steps:")
    print("  1. Look up DCM (DICOM) codes in the DICOM registry")
    print("  2. Merge with Excel data for normal ranges")
    print("  3. Generate DICOM SR documents")
    print("=" * 70)


if __name__ == "__main__":
    main()

