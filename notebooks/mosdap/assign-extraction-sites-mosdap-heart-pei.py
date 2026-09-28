import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENV = HERE / ".venv"
VENV_PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

# If not already running inside .venv: create it, install requirements, and re-run this script with it
if Path(sys.prefix).resolve() != VENV:
    if not VENV_PYTHON.exists():
        subprocess.check_call([sys.executable, "-m", "venv", str(VENV)])
    subprocess.check_call(
        [
            str(VENV_PYTHON),
            "-m",
            "pip",
            "install",
            "-q",
            "-r",
            str(HERE / "requirements.txt"),
        ]
    )
    sys.exit(subprocess.call([str(VENV_PYTHON), __file__, *sys.argv[1:]]))

import json

import pandas as pd
import requests
import openpyxl
from pathlib import Path
from pprint import pprint

# This was provided by the CHOP team
extraction_site_template_ids = {
    "LV": "HBM787.KSLV.269",
    "LA": "HBM749.HTGT.636",
    "RV": "HBM653.BDKC.386",
    "RA": "HBM335.DFSX.429",
}

# Loads the XLSX file provided by the CHOP team as a DataFrame
df_mosdap_table = pd.read_excel("input/MOSDAP Heart for RUI.xlsx")

TOKEN = Path("input/token.txt").read_text(encoding="utf-8").strip()
BASE_URL = "https://entity.api.hubmapconsortium.org"
ENTITIES_ENDPOINT = "entities"
headers = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/json",
}


def download_template_jsons():
    """Download the extraction site JSONs to  be assigned here"""

    results = {}
    with requests.Session() as s:
        s.headers.update(headers)
        for label, hbm_id in extraction_site_template_ids.items():
            r = s.get(f"{BASE_URL}/{ENTITIES_ENDPOINT}/{hbm_id}", timeout=30)
            r.raise_for_status()
            r_json = r.json()
            print(r_json.keys())
            results[label] = r_json["rui_location"]
            with open(f"output/{hbm_id}.json", "w", encoding="utf-8") as f:
                json.dump(results[label], f, indent=2, ensure_ascii=False)
    pprint(results)


def get_organ_and_donor(s, block_id):
    r = s.get(f"{BASE_URL}/{ENTITIES_ENDPOINT}/{block_id}/ancestor-organs", timeout=30)
    r.raise_for_status()
    organ_id = r.json()[0]["hubmap_id"]

    r = s.get(f"{BASE_URL}/ancestors/{block_id}", timeout=30)
    r.raise_for_status()
    donor = next(a for a in r.json() if a["entity_type"] == "Donor")

    print(f"Block {block_id} -> organ {organ_id} -> donor {donor['hubmap_id']}")
    return pd.Series({"organ_id": organ_id, "donor_id": donor["hubmap_id"]})


def get_sex_for_blocks():
    with requests.Session() as s:
        s.headers.update(headers)
        df_mosdap_table[["organ_id", "donor_id"]] = df_mosdap_table["Hubmap Id"].apply(
            lambda block_id: get_organ_and_donor(s, block_id)
        )


def assign_extraction_site():
    df_mosdap_table["RUI JSON filename (upload here)"] = df_mosdap_table[
        "MOSDAP Sample Id"
    ].apply(lambda lab_id: parse_lab_Id(lab_id))


def parse_lab_Id(id: str):
    print(f"Parsing: {id}")
    location = id.split("-")[-1]
    if any(w in location for w in extraction_site_template_ids.keys()):
        location = "".join(c for c in location if not c.isdigit())
    else:
        location = id.split("-")[-2]

    return extraction_site_template_ids[location]


def main():
    download_template_jsons()
    get_sex_for_blocks()
    assign_extraction_site()

    print()
    print("Final table")
    pprint(df_mosdap_table)
    df_mosdap_table.to_csv("output/df_mosdap_table_with_jsons.csv", index=False)


if __name__ == "__main__":
    main()
