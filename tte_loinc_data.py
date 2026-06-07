#!/usr/bin/env python3
"""
LOINC FHIR API Query Script for TTE Echocardiography Measurements

This script:
1. Extracts LOINC codes from your existing JSON file
2. Queries the LOINC FHIR API for each code
3. Enriches the data with information from your Excel file
4. Outputs a comprehensive CSV with all measurement details

Requirements:
- pip install requests pandas openpyxl
- LOINC account (free registration at loinc.org)

Usage:
    python loinc_tte_query.py --username YOUR_LOINC_USER --password YOUR_LOINC_PASS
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

# Your existing LOINC codes from the JSON file
TTE_LOINC_CODES = {
    # LV Measurements
    "18043-0": "Left ventricular Ejection fraction",
    "18051-3": "Left ventricular Fractional shortening",
    "18026-5": "Left ventricular End Diastolic Volume",
    "18148-7": "Left ventricular End Systolic Volume",
    "29436-3": "Left ventricular Internal End Diastolic Dimension",
    "29438-9": "Left ventricular Internal End Systolic Dimension",
    "18154-5": "Interventricular septum Thickness at end diastole",
    "18152-9": "Left ventricular Posterior Wall Thickness at end diastole",
    "8867-4": "Heart rate",

    # Doppler/Flow
    "11726-7": "Aortic valve Peak Velocity",
    "20247-3": "Aortic valve Peak Gradient",
    "20256-4": "Aortic valve Mean Gradient",
    "20352-1": "Left ventricular outflow tract Mean Velocity",
    "20354-7": "Left ventricular outflow tract Velocity Time Integral",

    # Mitral Valve
    "18037-2": "Mitral valve E-Wave Peak Velocity",
    "17978-8": "Mitral valve A-Wave Peak Velocity",
    "18038-0": "Mitral valve E/A ratio",
    "20217-6": "Mitral valve Deceleration time",
    "20216-8": "Mitral valve Deceleration slope",

    # Right Heart
    "18070-3": "Right atrial pressure",
    "20304-2": "Right ventricular Internal Dimension at Diastole",

    # Additional codes from your JSON
    "G-038E": "Cardiovascular Orifice Area",  # SNOMED - not LOINC
    "G-038F": "Cardiovascular Orifice Diameter",  # SNOMED - not LOINC
    "G-0380": "Right ventricular Systolic pressure",  # SNOMED - not LOINC
    "F-00078": "Stroke Index",  # SNOMED - not LOINC
    "F-32120": "Stroke Volume",  # SNOMED - not LOINC
    "F-32110": "Cardiac Index",  # SNOMED - not LOINC
    "F-32100": "Cardiac Output",  # SNOMED - not LOINC
}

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
            "property": "code,display,definition,status,class,component,system,scale,method"
        }

        try:
            print(f"  Querying LOINC code: {loinc_code}")
            response = self.session.get(url, params=params, timeout=30)

            if response.status_code == 401:
                print(f"  ERROR: Authentication failed. Check your LOINC credentials.")
                return None
            elif response.status_code == 404:
                print(f"  WARNING: Code {loinc_code} not found in LOINC")
                return None
            elif response.status_code != 200:
                print(f"  ERROR: HTTP {response.status_code} - {response.text[:200]}")
                return None

            return response.json()

        except requests.exceptions.RequestException as e:
            print(f"  ERROR: Request failed - {e}")
            return None

        finally:
            time.sleep(0.5)  # Be polite to the API

    def search_codes(self, search_term: str) -> Optional[Dict]:
        """
        Search for LOINC codes by term.

        Endpoint: GET /CodeSystem/$lookup with search parameters
        """
        url = f"{LOINC_FHIR_BASE}/CodeSystem/$lookup"
        params = {
            "system": "http://loinc.org",
            "display": search_term,
            "_count": 20
        }

        try:
            print(f"  Searching for: {search_term}")
            response = self.session.get(url, params=params, timeout=30)
            return response.json() if response.status_code == 200 else None
        except Exception as e:
            print(f"  ERROR: {e}")
            return None


def parse_loinc_lookup_response(response: Dict) -> Dict:
    """Parse LOINC $lookup response to extract key fields."""
    result = {
        "code": None,
        "display": None,
        "definition": None,
        "status": None,
        "class": None,
        "component": None,
        "system": None,
        "scale": None,
        "method": None,
        "shortname": None,
        "long_common_name": None,
        "units": None
    }

    if not response or "parameter" not in response:
        return result

    for param in response.get("parameter", []):
        name = param.get("name", "")
        value = param.get("valueString") or param.get("valueCode") or param.get("valueBoolean")

        if name == "code":
            result["code"] = value
        elif name == "display":
            result["display"] = value
        elif name == "definition":
            result["definition"] = value
        elif name == "status":
            result["status"] = value
        elif name == "class":
            result["class"] = value
        elif name == "component":
            result["component"] = value
        elif name == "system":
            result["system"] = value
        elif name == "scale":
            result["scale"] = value
        elif name == "method":
            result["method"] = value
        elif name == "shortname":
            result["shortname"] = value
        elif name == "long-common-name":
            result["long_common_name"] = value
        elif name == "units":
            result["units"] = value

    return result


def load_excel_data(excel_path: str) -> pd.DataFrame:
    """Load and parse the Excel file with normal ranges."""
    print(f"\nLoading Excel data from: {excel_path}")

    try:
        # Read the Excel file
        df = pd.read_excel(excel_path, sheet_name="Sheet1", header=2)

        # Clean up column names
        df.columns = [str(col).strip() for col in df.columns]

        print(f"  Loaded {len(df)} rows from Excel")
        return df

    except Exception as e:
        print(f"  ERROR loading Excel: {e}")
        return pd.DataFrame()


def merge_with_excel_data(loinc_results: List[Dict], excel_df: pd.DataFrame) -> pd.DataFrame:
    """Merge LOINC API results with Excel normal ranges data."""

    # Create DataFrame from LOINC results
    loinc_df = pd.DataFrame(loinc_results)

    # Try to match based on measurement name or code
    # This is a simplified merge - you may need to adjust matching logic

    merged_data = []

    for _, loinc_row in loinc_df.iterrows():
        code = loinc_row.get("code", "")
        display = loinc_row.get("display", "") or loinc_row.get("long_common_name", "")

        # Find matching Excel row
        excel_match = None

        # Try to match by common terms
        for _, excel_row in excel_df.iterrows():
            excel_name = str(excel_row.get("Name", "")).lower()
            excel_abbr = str(excel_row.get("Abbreviation", "")).lower()

            if display and any(term in excel_name for term in display.lower().split()):
                excel_match = excel_row
                break
            if code and code in str(excel_row.get("PACS Canonical Key", "")):
                excel_match = excel_row
                break

        merged_row = {
            "LOINC_Code": code,
            "Display_Name": display,
            "Short_Name": loinc_row.get("shortname", ""),
            "Definition": loinc_row.get("definition", ""),
            "Status": loinc_row.get("status", ""),
            "Class": loinc_row.get("class", ""),
            "Component": loinc_row.get("component", ""),
            "System": loinc_row.get("system", ""),
            "Scale": loinc_row.get("scale", ""),
            "Method": loinc_row.get("method", ""),
            "Units": loinc_row.get("units", ""),
        }

        # Add Excel data if matched
        if excel_match is not None:
            merged_row.update({
                "Excel_Match": "Yes",
                "Abbreviation": excel_match.get("Abbreviation", ""),
                "Unit": excel_match.get("unit", ""),
                "Male_Normal_Lower": excel_match.get("Male Normal Range Lower Bound", ""),
                "Male_Normal_Upper": excel_match.get("Male Normal Range Upper Bound", ""),
                "Female_Normal_Lower": excel_match.get("Female Normal Range Lower Bound", ""),
                "Female_Normal_Upper": excel_match.get("Female Normal Range Upper Bound", ""),
                "Source": excel_match.get("Source & Page", ""),
            })
        else:
            merged_row["Excel_Match"] = "No"

        merged_data.append(merged_row)

    return pd.DataFrame(merged_data)


def main():
    parser = argparse.ArgumentParser(description="Query LOINC FHIR API for TTE measurements")
    parser.add_argument("--username", "-u", required=True, help="LOINC username")
    parser.add_argument("--password", "-p", required=True, help="LOINC password")
    parser.add_argument("--json-file", default="SRTags.json", help="Path to JSON file with codes")
    parser.add_argument("--excel-file", default="DOC-20260603-WA0012.xlsx", help="Path to Excel file")
    parser.add_argument("--output", "-o", default="loinc_tte_enriched.csv", help="Output CSV file")
    parser.add_argument("--delay", type=float, default=0.5, help="Delay between API calls (seconds)")

    args = parser.parse_args()

    print("=" * 70)
    print("LOINC FHIR API Query for TTE Echocardiography Measurements")
    print("=" * 70)

    # Initialize API client
    print(f"\nInitializing LOINC API client...")
    print(f"  Base URL: {LOINC_FHIR_BASE}")
    client = LOINCAPIClient(args.username, args.password)

    # Load Excel data for enrichment
    excel_df = load_excel_data(args.excel_file)

    # Query each LOINC code
    print(f"\nQuerying {len(TTE_LOINC_CODES)} LOINC codes...")
    print("-" * 70)

    results = []
    success_count = 0
    fail_count = 0

    for code, description in TTE_LOINC_CODES.items():
        # Skip non-LOINC codes (SNOMED/DCM)
        if code.startswith(("G-", "F-", "T-", "R-", "M-")):
            print(f"\nSkipping non-LOINC code: {code} ({description})")
            continue

        print(f"\n[{len(results)+1}/{len([c for c in TTE_LOINC_CODES.keys() if not c.startswith(('G-', 'F-', 'T-', 'R-', 'M-'))])}] {code}: {description}")

        response = client.lookup_code(code)

        if response:
            parsed = parse_loinc_lookup_response(response)
            parsed["query_code"] = code
            parsed["expected_description"] = description
            results.append(parsed)
            success_count += 1
        else:
            # Add placeholder for failed lookups
            results.append({
                "query_code": code,
                "expected_description": description,
                "code": code,
                "display": description,
                "status": "API_LOOKUP_FAILED"
            })
            fail_count += 1

        time.sleep(args.delay)

    print("-" * 70)
    print(f"\nQuery complete: {success_count} successful, {fail_count} failed")

    # Merge with Excel data
    print(f"\nMerging with Excel data...")
    final_df = merge_with_excel_data(results, excel_df)

    # Save results
    print(f"\nSaving results to: {args.output}")
    final_df.to_csv(args.output, index=False, encoding='utf-8')

    # Also save as JSON
    json_output = args.output.replace('.csv', '.json')
    print(f"Saving JSON to: {json_output}")
    final_df.to_json(json_output, orient='records', indent=2)

    # Print summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    print(f"Total codes queried: {success_count + fail_count}")
    print(f"Successful lookups: {success_count}")
    print(f"Failed lookups: {fail_count}")
    print(f"Excel matches: {final_df['Excel_Match'].value_counts().get('Yes', 0)}")
    print(f"\nOutput files:")
    print(f"  CSV: {args.output}")
    print(f"  JSON: {json_output}")

    # Print sample of results
    print("\nSample results (first 5):")
    print(final_df[["LOINC_Code", "Display_Name", "Scale", "Excel_Match"]].head().to_string())


if __name__ == "__main__":
    main()

