# EE East/Central Dashboard

Auto-refreshing dashboard for Alex Ho's Emerging Enterprise East/Central book of business.

**Live URL:** https://alexho-amplitude.github.io/ee-east-central-dashboard/

## What it shows
- TSM Report — 177 accounts with sentiment, ARR, renewal timeline, outlook, and clickable stat widgets
- 250K+ Accounts — accounts above the strategic ARR threshold
- PS Projects — active Professional Services engagements

## Auto-refresh
A GitHub Actions workflow runs **every weekday at 7 AM ET**, querying Salesforce for the latest
TSM sentiment, ARR, renewal dates, and outlook, then commits an updated `index.html`.
GitHub Pages picks up the new file automatically — no manual steps needed.

You can also trigger a manual refresh from the **Actions** tab → **Refresh Dashboard** → **Run workflow**.

## Setup (one-time)

### 1. Enable GitHub Pages
Go to **Settings → Pages → Source → Deploy from branch** and select `main` / `/ (root)`.

### 2. Add Salesforce secrets
Go to **Settings → Secrets and variables → Actions → New repository secret** and add:

| Secret | Value |
|--------|-------|
| `SF_CLIENT_ID` | Connected App Consumer Key |
| `SF_CLIENT_SECRET` | Connected App Consumer Secret |
| `SF_USERNAME` | Your Salesforce login (e.g. alex.ho@amplitude.com) |
| `SF_PASSWORD` | Your Salesforce password |
| `SF_SECURITY_TOKEN` | Salesforce security token (Settings → Reset My Security Token) |
| `SF_INSTANCE_URL` | `https://amplitude.my.salesforce.com` |

### 3. Connected App requirements
The Connected App in Salesforce needs:
- OAuth scopes: `api`, `refresh_token`
- Callback URL: `https://login.salesforce.com/services/oauth2/callback`
- "Enable for all users" or the running user added as a permitted user

### 4. Run the first refresh
Trigger manually: **Actions → Refresh Dashboard → Run workflow**

## Adding a new TSM
Edit `scripts/refresh_data.py` and add their Salesforce User ID to the `TSM_IDS` dict:
```python
TSM_IDS = {
    'Alex Ho':      '0055b00000ONf9JAAT',
    'Ariana Henck': '005VH00000MUZzlYAH',
    'Mike Jackson': '0055b00000NnNZ6AAN',
    'Scott Wilson': '<their-id-here>',   # Add once active in Salesforce
}
```
Find their ID via Salesforce SOQL: `SELECT Id FROM User WHERE Name = 'Scott Wilson' LIMIT 1`
