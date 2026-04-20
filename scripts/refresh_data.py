#!/usr/bin/env python3
"""
Refresh the EE East/Central dashboard data from Salesforce.
Called by GitHub Actions on a daily schedule.

Required GitHub Secrets:
  SF_CLIENT_ID       - Connected App Consumer Key
  SF_CLIENT_SECRET   - Connected App Consumer Secret
  SF_USERNAME        - Salesforce login username
  SF_PASSWORD        - Salesforce login password
  SF_SECURITY_TOKEN  - Salesforce security token (can be empty string if IP is trusted)
  SF_INSTANCE_URL    - e.g. https://amplitude.my.salesforce.com (optional, defaults to login.salesforce.com)
"""

import os
import re
import sys
from datetime import date
from simple_salesforce import Salesforce


# ── TSM User IDs in Salesforce ────────────────────────────────────────────────
# Update these if TSMs change. Find via: SELECT Id, Name FROM User WHERE Name = '...' LIMIT 1
TSM_IDS = {
    'Alex Ho':      '0055b00000ONf9JAAT',
    'Ariana Henck': '005VH00000MUZzlYAH',
    'Mike Jackson': '0055b00000NnNZ6AAN',
    # Add Scott Wilson and Mike Farrell IDs once they are active in Salesforce
}

# Exclude accounts with renewals before this date (filters old churned accounts)
ACTIVE_CUTOFF = '2025-01-01'

# TSMs that need the cutoff filter (Alex's book is current, others have historical records)
NEEDS_CUTOFF = {'Ariana Henck', 'Mike Jackson'}


# ── Salesforce fields to pull ─────────────────────────────────────────────────
SOQL_FIELDS = ', '.join([
    'Id', 'Name', 'c_ARR__c', 'Subscription_End_Date_1__c',
    'Products_Purchased_1__c', 'TSM_Renewal_Outlook__c',
    'TSM_Sentiment_Color__c', 'TSM_Sentiment_Latest_Comment__c',
    'GTM_Segment__c',
])


# ── Auth ──────────────────────────────────────────────────────────────────────
def connect():
    return Salesforce(
        username=os.environ['SF_USERNAME'],
        password=os.environ['SF_PASSWORD'],
        security_token=os.environ.get('SF_SECURITY_TOKEN', ''),
        consumer_key=os.environ['SF_CLIENT_ID'],
        consumer_secret=os.environ['SF_CLIENT_SECRET'],
        instance_url=os.environ.get('SF_INSTANCE_URL', 'https://login.salesforce.com'),
    )


# ── Query ─────────────────────────────────────────────────────────────────────
def query_tsm(sf, tsm_name, csm_id):
    cutoff_clause = (
        f"AND Subscription_End_Date_1__c >= {ACTIVE_CUTOFF}"
        if tsm_name in NEEDS_CUTOFF else ""
    )
    soql = f"""
        SELECT {SOQL_FIELDS}
        FROM Account
        WHERE c_CSM_Lookup__c = '{csm_id}'
          AND c_ARR__c > 0
          {cutoff_clause}
        ORDER BY Name
        LIMIT 300
    """
    result = sf.query_all(soql.strip())
    return result['records']


# ── Data helpers ──────────────────────────────────────────────────────────────
def is_stale(comment):
    if not comment:
        return False
    return 'automatically reset' in comment.lower() or 'stale sentiment' in comment.lower()


def clean(s):
    """Escape single quotes and strip newlines for JS string literal."""
    if not s:
        return ''
    return str(s).replace("\\", "\\\\").replace("'", "\\\'").replace('\n', ' ').replace('\r', '')


def build_entry(rec, tsm_name):
    return {
        'account':   clean(rec.get('Name') or ''),
        'tsm':       tsm_name,
        'csa':       '-',
        'arr':       int(rec.get('c_ARR__c') or 0),
        'renewal':   (rec.get('Subscription_End_Date_1__c') or '')[:10],
        'outlook':   clean(rec.get('TSM_Renewal_Outlook__c') or ''),
        'sentiment': clean(rec.get('TSM_Sentiment_Color__c') or '-'),
        'stale':     is_stale(rec.get('TSM_Sentiment_Latest_Comment__c')),
        'products':  clean(rec.get('Products_Purchased_1__c') or ''),
        'region':    clean(rec.get('GTM_Segment__c') or 'Emerging Enterprise'),
        'comment':   clean(rec.get('TSM_Sentiment_Latest_Comment__c') or ''),
    }


def to_js(e):
    stale = 'true' if e['stale'] else 'false'
    return (
        f"  {{ account:'{e['account']}', tsm:'{e['tsm']}', csa:'{e['csa']}', "
        f"arr:{e['arr']}, renewal:'{e['renewal']}', outlook:'{e['outlook']}', "
        f"sentiment:'{e['sentiment']}', stale:{stale}, products:'{e['products']}', "
        f"region:'{e['region']}', comment:'{e['comment']}' }}"
    )


# ── HTML patching ─────────────────────────────────────────────────────────────
def patch_html(html, entries, pulled_date):
    # Replace TSM_DATA block
    js_entries = ',\n'.join(to_js(e) for e in entries)
    new_data = f"const TSM_DATA = [\n{js_entries}\n];"

    tsm_start = html.find('const TSM_DATA = [')
    tsm_end   = html.find('];', tsm_start)
    if tsm_start == -1 or tsm_end == -1:
        raise RuntimeError("Could not locate TSM_DATA block in index.html")
    html = html[:tsm_start] + new_data + html[tsm_end + 2:]

    # Update pull date in banner
    html = re.sub(r'Pulled \w+ \d+, \d{4}', f'Pulled {pulled_date}', html)

    # Update TODAY constant so days-to-renewal calc stays accurate
    today_iso = date.today().isoformat()
    html = re.sub(
        r"const TODAY = new Date\('[^']+'\);",
        f"const TODAY = new Date('{today_iso}');",
        html,
    )

    # Update banner breakdown counts
    by_tsm = {}
    for e in entries:
        by_tsm[e['tsm']] = by_tsm.get(e['tsm'], 0) + 1

    alex_n   = by_tsm.get('Alex Ho', 0)
    ariana_n = by_tsm.get('Ariana Henck', 0)
    mike_n   = by_tsm.get('Mike Jackson', 0)
    total_n  = len(entries)
    arr_m    = sum(e['arr'] for e in entries) / 1_000_000

    html = re.sub(
        r'Alex Ho \(\d+\) \+ Ariana Henck \(\d+\) \+ Mike Jackson \(\d+\)',
        f'Alex Ho ({alex_n}) + Ariana Henck ({ariana_n}) + Mike Jackson ({mike_n})',
        html,
    )
    html = re.sub(
        r'Total: <strong[^>]*>\d+ accounts · \$[\d.]+M ARR</strong>',
        f'Total: <strong style="color:var(--text)">{total_n} accounts · ${arr_m:.1f}M ARR</strong>',
        html,
    )

    # Update page title date
    html = re.sub(
        r'EE East/Central Weekly Dashboard — \w+ \d+, \d{4}',
        f'EE East/Central Weekly Dashboard — {pulled_date}',
        html,
    )

    return html


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    print("Connecting to Salesforce...")
    sf = connect()

    all_entries = []
    for tsm_name, csm_id in TSM_IDS.items():
        print(f"  Querying {tsm_name}...", end=' ', flush=True)
        records = query_tsm(sf, tsm_name, csm_id)
        entries = [build_entry(r, tsm_name) for r in records]
        all_entries.extend(entries)
        tsm_arr = sum(e['arr'] for e in entries)
        print(f"{len(entries)} accounts · ${tsm_arr:,} ARR")

    total_arr = sum(e['arr'] for e in all_entries)
    print(f"\nTotal: {len(all_entries)} accounts · ${total_arr:,} ARR")

    pulled_date = date.today().strftime('%b %d, %Y')

    with open('index.html', 'r') as f:
        html = f.read()

    html = patch_html(html, all_entries, pulled_date)

    with open('index.html', 'w') as f:
        f.write(html)

    print(f"Done — index.html refreshed for {pulled_date}")


if __name__ == '__main__':
    main()
