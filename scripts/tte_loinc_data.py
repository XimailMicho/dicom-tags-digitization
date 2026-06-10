#!/usr/bin/env python3
"""
LOINC FHIR API Query Script for TTE Echocardiography Measurements

This script:
1. Reads the enriched JSON file created by main.py
2. Extracts LOINC codes from the JSON
3. Queries the LOINC FHIR API for each code
4. Updates the JSON with enriched LOINC data
5. Optionally merges with Excel data for additional enrichment

Requirements:
- pip install requests pandas openpyxl
- LOINC account (free registration at loinc.org)

Usage:
    python tte_loinc_data.py --username YOUR_LOINC_USER --password YOUR_LOINC_PASS \
        --json-file dicom_tte_codes_enriched.json --output dicom_tte_codes_enriched.json
"""

import requests
import json
import pandas as pd
import argparse
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlencode

# LOINC FHIR API Base URL
LOINC_FHIR_BASE = "https://fhir.loinc.org"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def resolve_data_path(filename: str) -> Path:
    """Return a path inside the project data directory and ensure it exists."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / filename


class LOINCAPIClient:
    """Client for LOINC FHIR API with authentication."""

    def __init__(self, username: str, password: str):
        self.username = username
        self.password = password
        self.session = requests.Session()
        self.session.auth = (username, password)
        self.session.headers.update({
            "Accept": "application/fhir+json",
            "Content-Type": "application/fhir+json"
        })

    def lookup_code(self, loinc_code: str) -> Optional[Dict]:
        """
        Perform $lookup operation on a LOINC code.

        Endpoint: GET /CodeSystem/$lookup?system=http://loinc.org&code={code}
        """
        url = f"{LOINC_FHIR_BASE}/CodeSystem/$lookup"
        params = {
            "system": "http://loinc.org",
            "code": loinc_code,
            "property": "SHORTNAME,LONG_COMMON_NAME,EXAMPLE_UNITS,SCALE_TYP,METHOD_TYP,STATUS"
        }

        try:
            print(f"    Querying LOINC API for: {loinc_code}")
            response = self.session.get(url, params=params, timeout=30)

            if response.status_code == 401:
                print(f"    ✗ Authentication failed. Check your LOINC credentials.")
                return None
            elif response.status_code == 404:
                print(f"    ✗ Code {loinc_code} not found in LOINC")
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
            time.sleep(0.5)  # Be polite to the API



def parse_loinc_lookup_response(response: Dict, original_code: Dict) -> Dict:
    """Parse LOINC $lookup response and update the original code structure."""
    result = {
        "code_value": original_code.get("code_value"),
        "code_meaning": original_code.get("code_meaning"),
        "cid_source": original_code.get("cid_source"),
        "coding_scheme": original_code.get("coding_scheme"),
        "api_enrichment": {
            "loinc": {
                "display": None,
                "shortname": None,
                "long_name": None,
                "units": None,
                "scale": None,
                "method": None,
                "status": None,
                "query_status": "failed"
            },
            "snomed": original_code.get("api_enrichment", {}).get("snomed", {
                "preferred_term": None,
                "fully_specified_name": None,
                "active": None,
                "query_status": "pending"
            }),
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

    if not response or "parameter" not in response:
        return result

    # Extract display name
    for param in response.get("parameter", []):
        if param.get("name") == "display":
            result["api_enrichment"]["loinc"]["display"] = param.get("valueString")
            break

    # Extract properties
    for param in response.get("parameter", []):
        if param.get("name") == "property":
            # Build a dict of property parts for convenience
            parts = {p.get("name"): p.get("valueString") or p.get("valueCode")
                    for p in param.get("part", [])}

            # Common property names for display/labels
            if "SHORTNAME" in parts:
                result["api_enrichment"]["loinc"]["shortname"] = parts["SHORTNAME"]
            if "LONG_COMMON_NAME" in parts:
                result["api_enrichment"]["loinc"]["long_name"] = parts["LONG_COMMON_NAME"]
            if "SCALE_TYP" in parts:
                result["api_enrichment"]["loinc"]["scale"] = parts["SCALE_TYP"]
            if "METHOD_TYP" in parts:
                result["api_enrichment"]["loinc"]["method"] = parts["METHOD_TYP"]
            if "STATUS" in parts:
                result["api_enrichment"]["loinc"]["status"] = parts["STATUS"]

            # Units can be provided under different property names depending on the server
            # try a few common keys
            for key in ("EXAMPLE_UNITS", "EXAMPLE_UCUM_UNITS", "UNITS", "UCUM_UNITS", "EXAMPLE_UNIT"):
                if key in parts and parts.get(key):
                    result["api_enrichment"]["loinc"]["units"] = parts.get(key)
                    break

    result["api_enrichment"]["loinc"]["query_status"] = "success"
    # Fallback: try to extract unit hint from display text, e.g. "... [Length]" or "... [Pressure Difference]"
    if not result["api_enrichment"]["loinc"]["units"]:
        import re
        display = result["api_enrichment"]["loinc"].get("display")
        if display:
            m = re.search(r"\[(.*?)\]", display)
            if m:
                # Use the bracketed token as a hint (not a UCUM unit) — store as-is
                result["api_enrichment"]["loinc"]["units"] = m.group(1)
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


def extract_loinc_codes(enriched_data: Dict) -> List[Dict]:
    """Extract LOINC codes from enriched data structure."""
    loinc_codes = []

    if not enriched_data or "codes_by_scheme" not in enriched_data:
        return loinc_codes

    loinc_codes = enriched_data.get("codes_by_scheme", {}).get("LOINC", [])
    print(f"  Found {len(loinc_codes)} LOINC codes to query")

    return loinc_codes


def query_loinc_codes(client: LOINCAPIClient, loinc_codes: List[Dict], delay: float = 0.5) -> List[Dict]:
    """Query LOINC API for each code and return enriched results."""
    results = []
    success_count = 0
    fail_count = 0

    print(f"\nQuerying {len(loinc_codes)} LOINC codes...")
    print("=" * 70)

    for i, code_entry in enumerate(loinc_codes, 1):
        code_value = code_entry.get("code_value")
        code_meaning = code_entry.get("code_meaning", "")

        print(f"[{i}/{len(loinc_codes)}] {code_value}: {code_meaning[:50]}...")

        response = client.lookup_code(code_value)

        if response:
            enriched = parse_loinc_lookup_response(response, code_entry)
            success_count += 1
        else:
            enriched = parse_loinc_lookup_response(None, code_entry)
            fail_count += 1

        results.append(enriched)
        time.sleep(delay)

    print("=" * 70)
    print(f"\nQuery complete: {success_count} successful, {fail_count} failed")

    return results


def update_enriched_json(enriched_data: Dict, updated_loinc_codes: List[Dict]) -> Dict:
    """Update the enriched JSON with API query results."""
    if not enriched_data or "codes_by_scheme" not in enriched_data:
        return enriched_data

    # Replace LOINC codes with updated versions
    enriched_data["codes_by_scheme"]["LOINC"] = updated_loinc_codes

    # Update metadata counts
    enriched_data["metadata"]["codes_by_scheme"]["LOINC"] = len(updated_loinc_codes)

    return enriched_data


def main():
    parser = argparse.ArgumentParser(
        description="Query LOINC FHIR API for TTE measurements and enrich JSON file"
    )
    parser.add_argument(
        "--username", "-u", required=True, help="LOINC username"
    )
    parser.add_argument(
        "--password", "-p", required=True, help="LOINC password"
    )
    parser.add_argument(
        "--json-file", "-j", default="dicom_tte_codes_enriched.json",
        help="Path to enriched JSON file (from main.py)"
    )
    parser.add_argument(
        "--output", "-o", default="dicom_tte_codes_loinc_enriched.json",
        help="Output enriched JSON file with LOINC data"
    )
    parser.add_argument(
        "--delay", "-d", type=float, default=0.5,
        help="Delay between API calls in seconds"
    )
    parser.add_argument(
        "--limit", "-l", type=int, default=None,
        help="Limit number of codes to query (for testing)"
    )

    args = parser.parse_args()

    print("=" * 70)
    print("LOINC FHIR API - TTE Codes Enrichment")
    print("=" * 70)

    args.json_file = str(resolve_data_path(args.json_file))
    args.output = str(resolve_data_path(args.output))

    # Load enriched JSON
    enriched_data = load_enriched_json(args.json_file)
    if not enriched_data:
        print("Failed to load JSON file. Exiting.")
        sys.exit(1)

    # Extract LOINC codes
    loinc_codes = extract_loinc_codes(enriched_data)

    if not loinc_codes:
        print("No LOINC codes found in JSON file. Exiting.")
        sys.exit(1)

    # Apply limit if specified
    if args.limit:
        loinc_codes = loinc_codes[:args.limit]
        print(f"Limited to {args.limit} codes for testing")

    # Initialize API client
    print(f"\nInitializing LOINC API client...")
    print(f"  Base URL: {LOINC_FHIR_BASE}")
    client = LOINCAPIClient(args.username, args.password)

    # Test authentication
    print(f"\nTesting authentication...")
    test = client.lookup_code("8867-4")  # Heart rate
    if not test:
        print("✗ Authentication failed!")
        sys.exit(1)
    print("✓ Authentication successful!")

    # Query all LOINC codes
    updated_codes = query_loinc_codes(client, loinc_codes, args.delay)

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
                       if c.get("api_enrichment", {}).get("loinc", {}).get("query_status") == "success")
    fail_count = len(updated_codes) - success_count

    print(f"Total LOINC codes queried: {len(updated_codes)}")
    print(f"Successful API queries: {success_count}")
    print(f"Failed API queries: {fail_count}")
    print(f"\nOutput file: {args.output}")
    print("\n✓ Enrichment process complete!")
    print("  Files created:")
    print(f"    - Input: dicom_tte_codes_enriched.json (original)")
    print(f"    - Output: {args.output} (with LOINC data enriched)")
    print("\n  Next steps:")
    print("  1. Query SNOMED codes using a similar script (input: dicom_tte_codes_enriched.json)")
    print("  2. Look up DCM (DICOM) codes in the DICOM registry")
    print("  3. Merge with Excel data for normal ranges")
    print("  4. Generate DICOM SR documents")
    print("=" * 70)


if __name__ == "__main__":
    main()

