#!/usr/bin/env python3
"""
Simplified LOINC FHIR API Query - JSON Only Version

This script:
1. Reads LOINC codes from dicom_tte_codes.json
2. Queries the LOINC FHIR API for each code
3. Outputs enriched JSON with LOINC official data

Usage:
    python loinc_query_simple.py --username USER --password PASS
"""

import requests
import json
import base64
import time
import argparse
from pathlib import Path
from typing import Dict, Optional

LOINC_FHIR_BASE = "https://fhir.loinc.org"
DEFAULT_JSON_FILE = "dicom_tte_codes.json"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def resolve_data_path(filename: str) -> Path:
    """Return a path inside the project data directory and ensure it exists."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / filename


class LOINCClient:
    """Simple LOINC FHIR API client."""

    def __init__(self, username: str, password: str):
        self.session = requests.Session()
        credentials = f"{username}:{password}"
        encoded = base64.b64encode(credentials.encode()).decode()
        self.session.headers.update({
            "Authorization": f"Basic {encoded}",
            "Accept": "application/fhir+json"
        })

    def lookup(self, code: str) -> Optional[Dict]:
        """Lookup a single LOINC code."""
        url = f"{LOINC_FHIR_BASE}/CodeSystem/$lookup"
        params = {
            "system": "http://loinc.org",
            "code": code,
            "property": ["code", "display", "SHORTNAME", "LONG_COMMON_NAME",
                        "EXAMPLE_UNITS", "SCALE_TYP", "METHOD_TYP", "STATUS"]
        }

        try:
            response = self.session.get(url, params=params, timeout=30)
            return response.json() if response.status_code == 200 else None
        except Exception as e:
            print(f"  Error: {e}")
            return None
        finally:
            time.sleep(0.3)


def parse_response(response: Optional[Dict], original_code: Dict) -> Dict:
    """Parse LOINC response and merge with original data."""
    result = {
        # Original data from JSON
        "loinc_code": original_code.get("code_value"),
        "original_meaning": original_code.get("code_meaning"),
        "cid_source": original_code.get("cid_source"),

        # LOINC API data (to be filled)
        "loinc_display": None,
        "loinc_shortname": None,
        "loinc_long_name": None,
        "loinc_units": None,
        "loinc_scale": None,
        "loinc_method": None,
        "loinc_status": None,
        "api_success": False
    }

    if not response or "parameter" not in response:
        return result

    result["api_success"] = True

    for param in response.get("parameter", []):
        name = param.get("name", "")

        if name == "display":
            result["loinc_display"] = param.get("valueString")

        elif name == "property":
            parts = {p.get("name"): p.get("valueString") or p.get("valueCode") 
                    for p in param.get("part", [])}

            prop_code = parts.get("code")
            prop_value = parts.get("value")

            if prop_code == "SHORTNAME":
                result["loinc_shortname"] = prop_value
            elif prop_code == "LONG_COMMON_NAME":
                result["loinc_long_name"] = prop_value
            elif prop_code == "EXAMPLE_UNITS":
                result["loinc_units"] = prop_value
            elif prop_code == "SCALE_TYP":
                result["loinc_scale"] = prop_value
            elif prop_code == "METHOD_TYP":
                result["loinc_method"] = prop_value
            elif prop_code == "STATUS":
                result["loinc_status"] = prop_value

    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-u", "--username", required=True)
    parser.add_argument("-p", "--password", required=True)
    parser.add_argument("-j", "--json-file", default=DEFAULT_JSON_FILE)
    parser.add_argument("-o", "--output", default="loinc_enriched.json")
    parser.add_argument("-l", "--limit", type=int, default=None)
    args = parser.parse_args()

    args.json_file = str(resolve_data_path(args.json_file))
    args.output = str(resolve_data_path(args.output))

    # Load LOINC codes from JSON
    print(f"Loading codes from {args.json_file}...")
    with open(args.json_file, 'r') as f:
        all_codes = json.load(f)

    # Filter only LOINC codes
    loinc_codes = [c for c in all_codes if c.get("coding_scheme") == "LN"]
    print(f"Found {len(loinc_codes)} LOINC codes")

    if args.limit:
        loinc_codes = loinc_codes[:args.limit]
        print(f"Limited to {args.limit} codes for testing")

    # Initialize client
    client = LOINCClient(args.username, args.password)

    # Test authentication
    print("Testing authentication...")
    test = client.lookup("8867-4")  # Heart rate
    if not test:
        print("✗ Authentication failed!")
        return
    print("✓ Authentication successful!")

    # Query all codes
    print(f"\nQuerying {len(loinc_codes)} codes...")
    results = []

    for i, code in enumerate(loinc_codes, 1):
        code_value = code.get("code_value")
        print(f"[{i}/{len(loinc_codes)}] {code_value} - {code.get('code_meaning', 'N/A')[:50]}...")

        response = client.lookup(code_value)
        parsed = parse_response(response, code)
        results.append(parsed)

        status = "✓" if parsed["api_success"] else "✗"
        print(f"    {status} {parsed.get('loinc_display', 'Failed')[:50]}...")

    # Save results
    print(f"\nSaving {len(results)} results to {args.output}...")
    with open(args.output, 'w') as f:
        json.dump(results, f, indent=2)

    # Summary
    success = sum(1 for r in results if r["api_success"])
    print(f"\nDone! {success}/{len(results)} successful lookups")
    print(f"Output: {args.output}")


if __name__ == "__main__":
    main()

