#!/usr/bin/env python3
"""
DICOM TTE (Transthoracic Echocardiogram) Measurement Codes Scraper

This script scrapes echocardiography measurement codes from the DICOM standard website.
It extracts LOINC, SNOMED, and DCM codes from multiple CID (Context ID) pages.

Usage:
    python dicom_tte_scraper.py

Output:
    - dicom_tte_codes.csv: All codes in CSV format
    - dicom_tte_codes.json: All codes in JSON format
"""

import requests
from bs4 import BeautifulSoup
import csv
import json
import time
import re
from pathlib import Path
from typing import List, Dict, Optional
from urllib.parse import urljoin

# DICOM CID URLs for TTE measurements
CID_URLS = {
    "CID_12300": "https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_12300.html",
    "CID_12301": "https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_12301.html",
    "CID_12234": "https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_12234.html",
    "CID_12235": "https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_12235.html",
    "CID_12236": "https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_12236.html",
    "CID_12237": "https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_12237.html",
    "CID_12238": "https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_12238.html",
    "CID_12239": "https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_12239.html",
    "CID_12240": "https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_12240.html",
}

# Headers to mimic browser
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
}

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def resolve_data_path(filename: str) -> Path:
    """Return a path inside the project data directory and ensure it exists."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / filename

def fetch_page(url: str) -> Optional[str]:
    """Fetch HTML content from URL."""
    try:
        print(f"  Fetching: {url}")
        response = requests.get(url, headers=HEADERS, timeout=30)
        response.raise_for_status()
        time.sleep(1)  # Be polite to the server
        return response.text
    except requests.RequestException as e:
        print(f"  ERROR: Failed to fetch {url}: {e}")
        return None

def parse_cid_table(html: str, cid_name: str) -> List[Dict]:
    """Parse HTML table to extract DICOM codes."""
    soup = BeautifulSoup(html, 'html.parser')
    codes = []

    # Find all tables
    tables = soup.find_all('table')

    for table in tables:
        # Get table headers
        headers = []
        header_row = table.find('thead')
        if header_row:
            headers = [th.get_text(strip=True) for th in header_row.find_all('th')]

        # If no thead, check first row
        if not headers:
            first_row = table.find('tr')
            if first_row:
                headers = [th.get_text(strip=True) for th in first_row.find_all(['th', 'td'])]

        # Find data rows
        rows = table.find_all('tr')[1:] if not header_row else table.find('tbody').find_all('tr') if table.find('tbody') else table.find_all('tr')[1:]

        for row in rows:
            cells = row.find_all(['td', 'th'])
            if len(cells) >= 3:
                cell_texts = [cell.get_text(strip=True) for cell in cells]

                # Try to identify Coding Scheme, Code Value, and Code Meaning
                coding_scheme = None
                code_value = None
                code_meaning = None

                for i, text in enumerate(cell_texts):
                    if i < len(headers):
                        header = headers[i].lower() if i < len(headers) else ""

                        if 'coding scheme' in header or 'scheme designator' in header:
                            coding_scheme = text
                        elif 'code value' in header or 'value' in header:
                            code_value = text
                        elif 'code meaning' in header or 'meaning' in header:
                            code_meaning = text

                # If we couldn't match by headers, try by position
                if not coding_scheme and len(cell_texts) >= 3:
                    coding_scheme = cell_texts[0]
                    code_value = cell_texts[1]
                    code_meaning = cell_texts[2]

                # Validate and clean
                if coding_scheme and code_value and code_meaning:
                    # Clean up coding scheme
                    coding_scheme = coding_scheme.strip().upper()
                    if coding_scheme in ['LN', 'LOINC']:
                        coding_scheme = 'LN'
                    elif coding_scheme in ['SRT', 'SNOMED']:
                        coding_scheme = 'SRT'
                    elif coding_scheme in ['DCM', 'DICOM']:
                        coding_scheme = 'DCM'

                    codes.append({
                        'coding_scheme': coding_scheme,
                        'code_value': code_value.strip(),
                        'code_meaning': code_meaning.strip(),
                        'cid_source': cid_name
                    })

    return codes

def scrape_all_cids() -> List[Dict]:
    """Scrape all CID pages."""
    all_codes = []

    print("=" * 60)
    print("DICOM TTE MEASUREMENT CODES SCRAPER")
    print("=" * 60)

    for cid_name, url in CID_URLS.items():
        print(f"\nProcessing {cid_name}...")
        html = fetch_page(url)
        if html:
            codes = parse_cid_table(html, cid_name)
            print(f"  Found {len(codes)} codes")
            all_codes.extend(codes)

    return all_codes

def remove_duplicates(codes: List[Dict]) -> List[Dict]:
    """Remove duplicate codes based on coding scheme + code value."""
    seen = set()
    unique = []

    for code in codes:
        key = (code['coding_scheme'], code['code_value'])
        if key not in seen:
            seen.add(key)
            unique.append(code)

    return unique

def save_to_csv(codes: List[Dict], filename: str):
    """Save codes to CSV file."""
    if not codes:
        print(f"No codes to save to {filename}")
        return

    fieldnames = ['coding_scheme', 'code_value', 'code_meaning', 'cid_source']
    output_path = resolve_data_path(filename)

    with open(output_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(codes)

    print(f"\nSaved {len(codes)} codes to {output_path}")

def save_to_json(codes: List[Dict], filename: str):
    """Save codes to JSON file."""
    if not codes:
        print(f"No codes to save to {filename}")
        return

    output_path = resolve_data_path(filename)

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(codes, f, indent=2, ensure_ascii=False)

    print(f"Saved {len(codes)} codes to {output_path}")

def print_summary(codes: List[Dict]):
    """Print summary of scraped codes."""
    print("\n" + "=" * 60)
    print("SCRAPING SUMMARY")
    print("=" * 60)

    # Count by coding scheme
    ln_count = len([c for c in codes if c['coding_scheme'] == 'LN'])
    srt_count = len([c for c in codes if c['coding_scheme'] == 'SRT'])
    dcm_count = len([c for c in codes if c['coding_scheme'] == 'DCM'])
    other_count = len(codes) - ln_count - srt_count - dcm_count

    print(f"Total unique codes: {len(codes)}")
    print(f"  - LOINC (LN):     {ln_count}")
    print(f"  - SNOMED (SRT):   {srt_count}")
    print(f"  - DICOM (DCM):    {dcm_count}")
    print(f"  - Other:          {other_count}")

    # Count by CID source
    print(f"\nBy CID Source:")
    cid_counts = {}
    for code in codes:
        cid = code['cid_source']
        cid_counts[cid] = cid_counts.get(cid, 0) + 1

    for cid, count in sorted(cid_counts.items()):
        print(f"  - {cid}: {count}")


def create_enriched_json_structure(codes: List[Dict]) -> Dict:
    """Create a structured JSON for API queries and data enrichment."""
    enriched = {
        "metadata": {
            "total_codes": len(codes),
            "codes_by_scheme": {
                "LOINC": len([c for c in codes if c['coding_scheme'] == 'LN']),
                "SNOMED": len([c for c in codes if c['coding_scheme'] == 'SRT']),
                "DICOM": len([c for c in codes if c['coding_scheme'] == 'DCM']),
                "OTHER": len([c for c in codes if c['coding_scheme'] not in ['LN', 'SRT', 'DCM']])
            },
            "cids_processed": sorted(list(set(c['cid_source'] for c in codes)))
        },
        "codes_by_scheme": {
            "LOINC": [],
            "SNOMED": [],
            "DICOM": [],
            "OTHER": []
        }
    }

    # Organize codes by scheme
    for code in codes:
        scheme = code['coding_scheme']

        # Determine bucket
        if scheme == 'LN':
            bucket = 'LOINC'
        elif scheme == 'SRT':
            bucket = 'SNOMED'
        elif scheme == 'DCM':
            bucket = 'DICOM'
        else:
            bucket = 'OTHER'

        # Add with empty fields for API enrichment
        enriched_code = {
            "code_value": code['code_value'],
            "code_meaning": code['code_meaning'],
            "cid_source": code['cid_source'],
            "coding_scheme": scheme,
            # Fields to be populated by API queries
            "api_enrichment": {
                "loinc": {
                    "display": None,
                    "shortname": None,
                    "long_name": None,
                    "units": None,
                    "scale": None,
                    "method": None,
                    "status": None,
                    "query_status": "pending"
                },
                "snomed": {
                    "preferred_term": None,
                    "fully_specified_name": None,
                    "active": None,
                    "query_status": "pending"
                },
                "dcm": {
                    "definition": None,
                    "query_status": "pending"
                }
            },
            # Fields for manual enrichment (from Excel)
            "manual_enrichment": {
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
            }
        }

        enriched["codes_by_scheme"][bucket].append(enriched_code)

    return enriched

def main():
    """Main execution function."""
    # Scrape all CIDs
    all_codes = scrape_all_cids()

    # Remove duplicates
    unique_codes = remove_duplicates(all_codes)
    print(f"\nRemoved {len(all_codes) - len(unique_codes)} duplicates")

    # Save results
    save_to_csv(unique_codes, "dicom_tte_codes.csv")
    save_to_json(unique_codes, "dicom_tte_codes.json")

    # Create enriched structure for API queries
    enriched_data = create_enriched_json_structure(unique_codes)
    filename_enriched = resolve_data_path("dicom_tte_codes_enriched.json")
    with open(filename_enriched, 'w', encoding='utf-8') as f:
        json.dump(enriched_data, f, indent=2, ensure_ascii=False)
    print(f"Saved enriched structure to {filename_enriched}")

    # Print summary
    print_summary(unique_codes)

    print("\n" + "=" * 60)
    print("OUTPUT FILES CREATED:")
    print("=" * 60)
    print(f"1. dicom_tte_codes.csv - Simple CSV export")
    print(f"2. dicom_tte_codes.json - Simple JSON export")
    print(f"3. dicom_tte_codes_enriched.json - Ready for API enrichment")
    print("\n" + "=" * 60)
    print("NEXT STEPS:")
    print("=" * 60)
    print("1. Run main.py (this script) to scrape DICOM codes")
    print("   → Creates: dicom_tte_codes.csv/json/enriched.json")
    print("\n2. Query LOINC codes:")
    print("   python tte_loinc_data.py -u USERNAME -p PASSWORD")
    print("   → Reads: dicom_tte_codes_enriched.json")
    print("   → Creates: dicom_tte_codes_loinc_enriched.json")
    print("\n3. Query SNOMED codes (coming soon)")
    print("   → Input: dicom_tte_codes_enriched.json")
    print("   → Creates: dicom_tte_codes_snomed_enriched.json")
    print("\n4. Query DICOM registry codes (coming soon)")
    print("   → Input: dicom_tte_codes_enriched.json")
    print("   → Creates: dicom_tte_codes_dcm_enriched.json")
    print("\n5. Merge Excel data for normal ranges (coming soon)")
    print("   → Inputs: All enriched JSON files + Excel file")
    print("   → Creates: dicom_tte_final.json + Excel export")
    print("\n6. Generate DICOM SR documents (coming soon)")
    print("   → Input: Final enriched JSON")
    print("   → Creates: DICOM SR files for Weasis")
    print("=" * 60)

if __name__ == "__main__":
    main()

