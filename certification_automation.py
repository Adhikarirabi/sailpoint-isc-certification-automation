#!/usr/bin/env python3
"""
SailPoint Identity Security Cloud (ISC) Access Certification Automation.

Pulls access certification campaigns from the SailPoint ISC REST API,
identifies overdue and pending certification items, and exports a
summary CSV report for reviewers and auditors.

Configuration (set these as environment variables before running):
    ISC_BASE_URL      Example: https://YOUR-TENANT.api.identitynow.com
    ISC_CLIENT_ID     Your ISC API client ID (from an ISC API client)
    ISC_CLIENT_SECRET Your ISC API client secret

The script authenticates with OAuth2 client credentials, lists
certification campaigns, lists the certifications in each campaign,
flags any certification whose due date has passed while it is still
open, and writes a summary CSV plus a printed summary.

Required ISC API scopes for the API client:
    sp:scopes:all  (or at minimum read access to certifications and
    certification campaigns)

Usage:
    pip install -r requirements.txt
    export ISC_BASE_URL="https://YOUR-TENANT.api.identitynow.com"
    export ISC_CLIENT_ID="your-client-id"
    export ISC_CLIENT_SECRET="your-client-secret"
    python3 certification_automation.py
    python3 certification_automation.py --output my_report.csv
"""

import argparse
import csv
import os
import sys
from datetime import date, datetime

import requests


DEFAULT_OUTPUT = "certification_summary.csv"
PAGE_SIZE = 250
TOKEN_PATH = "/oauth/token"
CAMPAIGNS_PATH = "/v3/certification-campaigns"
CERTIFICATIONS_PATH = "/v3/certifications"

OPEN_STATUSES = {"PENDING", "IN_PROGRESS", "ACTIVE", "OPEN", "NOT_STARTED"}


def get_config():
    """Read configuration from environment variables."""
    base_url = os.environ.get("ISC_BASE_URL", "").strip().rstrip("/")
    client_id = os.environ.get("ISC_CLIENT_ID", "").strip()
    client_secret = os.environ.get("ISC_CLIENT_SECRET", "").strip()

    missing = []
    if not base_url:
        missing.append("ISC_BASE_URL")
    if not client_id:
        missing.append("ISC_CLIENT_ID")
    if not client_secret:
        missing.append("ISC_CLIENT_SECRET")

    if missing:
        print(
            "Missing required environment variables: " + ", ".join(missing),
            file=sys.stderr,
        )
        print(
            "Set ISC_BASE_URL, ISC_CLIENT_ID and ISC_CLIENT_SECRET and try again.",
            file=sys.stderr,
        )
        sys.exit(1)

    return base_url, client_id, client_secret


def get_access_token(base_url, client_id, client_secret):
    """Get an OAuth2 access token using client credentials."""
    url = base_url + TOKEN_PATH
    payload = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
    }
    response = requests.post(url, data=payload, timeout=30)
    response.raise_for_status()
    token = response.json().get("access_token")
    if not token:
        raise ValueError("Token response did not contain an access_token.")
    return token


def api_get(base_url, token, path, params=None):
    """GET one page from the ISC API and return the parsed JSON list."""
    url = base_url + path
    headers = {
        "Authorization": "Bearer " + token,
        "Accept": "application/json",
    }
    response = requests.get(url, headers=headers, params=params or {}, timeout=30)
    response.raise_for_status()
    data = response.json()
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("items", data.get("data", []))
    return []


def list_all(base_url, token, path, params=None):
    """Follow pagination and return every record from an endpoint."""
    params = dict(params or {})
    all_records = []
    offset = 0
    while True:
        page_params = dict(params)
        page_params["limit"] = PAGE_SIZE
        page_params["offset"] = offset
        page = api_get(base_url, token, path, page_params)
        if not page:
            break
        all_records.extend(page)
        if len(page) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
    return all_records


def parse_date(value):
    """Parse an ISO date or datetime string into a date, or return None."""
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def certification_due_date(cert):
    """Return the due date of a certification, checking common field names."""
    for key in ("dueDate", "due", "deadline", "expirationDate"):
        parsed = parse_date(cert.get(key))
        if parsed is not None:
            return parsed
    return None


def reviewer_name(cert):
    """Return the reviewer display name from common field shapes."""
    reviewer = cert.get("reviewer") or cert.get("reviewerIdentity") or {}
    if isinstance(reviewer, dict):
        return reviewer.get("displayName") or reviewer.get("name") or ""
    return str(reviewer)


def campaign_name_for(cert, campaigns_by_id):
    """Return the campaign name for a certification, if it references one."""
    campaign = cert.get("campaign") or {}
    if isinstance(campaign, dict):
        name = campaign.get("name")
        if name:
            return name
        campaign_id = campaign.get("id")
        if campaign_id and campaign_id in campaigns_by_id:
            return campaigns_by_id[campaign_id]
    campaign_id = cert.get("campaignId")
    if campaign_id and campaign_id in campaigns_by_id:
        return campaigns_by_id[campaign_id]
    return ""


def summarize_certifications(certifications, campaigns_by_id, today):
    """Build one report row per certification with overdue and pending flags."""
    rows = []
    for cert in certifications:
        status = str(cert.get("status", "")).upper()
        due = certification_due_date(cert)
        days_overdue = 0
        is_overdue = False
        if due is not None and status in OPEN_STATUSES and due < today:
            is_overdue = True
            days_overdue = (today - due).days

        total_items = cert.get("totalItems", cert.get("itemCount", ""))
        pending_items = cert.get("pendingItems", cert.get("pendingItemCount", ""))
        completed_items = cert.get("completedItems", cert.get("completedItemCount", ""))

        rows.append(
            {
                "campaign_name": campaign_name_for(cert, campaigns_by_id),
                "certification_id": cert.get("id", ""),
                "certification_name": cert.get("name", ""),
                "reviewer": reviewer_name(cert),
                "status": status,
                "due_date": due.isoformat() if due else "",
                "days_overdue": days_overdue,
                "is_overdue": "Yes" if is_overdue else "No",
                "total_items": total_items,
                "pending_items": pending_items,
                "completed_items": completed_items,
            }
        )
    return rows


def write_csv(rows, output_path):
    """Write the summary rows to a CSV file."""
    fieldnames = [
        "campaign_name",
        "certification_id",
        "certification_name",
        "reviewer",
        "status",
        "due_date",
        "days_overdue",
        "is_overdue",
        "total_items",
        "pending_items",
        "completed_items",
    ]
    with open(output_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return output_path


def print_summary(rows):
    """Print a short summary of the results to the console."""
    total = len(rows)
    overdue = [row for row in rows if row["is_overdue"] == "Yes"]
    pending = [
        row
        for row in rows
        if row["status"] in OPEN_STATUSES and row["is_overdue"] == "No"
    ]
    completed = total - len(overdue) - len(pending)

    print("Certification summary")
    print("  Total certifications: " + str(total))
    print("  Overdue: " + str(len(overdue)))
    print("  Pending (still open, not yet due): " + str(len(pending)))
    print("  Completed or closed: " + str(completed))
    if overdue:
        print("")
        print("Overdue certifications:")
        for row in overdue:
            print(
                "  - "
                + row["certification_name"]
                + " ("
                + row["reviewer"]
                + "), due "
                + row["due_date"]
                + ", "
                + str(row["days_overdue"])
                + " days overdue"
            )


def main():
    parser = argparse.ArgumentParser(
        description="Pull SailPoint ISC certification campaigns and report "
        "overdue and pending items."
    )
    parser.add_argument(
        "--output",
        default=DEFAULT_OUTPUT,
        help="Path of the CSV report to write (default: %(default)s).",
    )
    args = parser.parse_args()

    base_url, client_id, client_secret = get_config()
    token = get_access_token(base_url, client_id, client_secret)

    campaigns = list_all(base_url, token, CAMPAIGNS_PATH)
    campaigns_by_id = {
        campaign.get("id"): campaign.get("name", "")
        for campaign in campaigns
        if campaign.get("id")
    }

    certifications = list_all(base_url, token, CERTIFICATIONS_PATH)
    rows = summarize_certifications(certifications, campaigns_by_id, date.today())
    output_path = write_csv(rows, args.output)
    print_summary(rows)
    print("")
    print("Report written to " + output_path)


if __name__ == "__main__":
    main()
