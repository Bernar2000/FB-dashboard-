# Facebook Ads Dashboard

A local Facebook Ads Manager alternative — track campaigns, ad sets, and ads across multiple accounts in one place.

![Python](https://img.shields.io/badge/Python-3.8+-blue) ![License](https://img.shields.io/badge/License-MIT-green)

## Features

- **Multi-account support** — connect unlimited ad accounts grouped by access token
- **Three-level navigation** — Campaigns → Ad Sets → Ads (like Facebook Ads Manager)
- **Creative previews** — thumbnail, headline and body text visible in the ads table
- **Key metrics** — Spend, ROAS, Results, Results Value, Leads, CPL, CPM, CTR (link), Unique Clicks, CPC (link), Cost/Result
- **Flexible date ranges** — presets (Today, Last 7/14/30 days, This Month…) + custom calendar picker
- **Column management** — drag-and-drop reorder, show/hide any column, reset to defaults
- **Inline editing** — pause/resume campaigns and edit daily budgets directly from the table
- **Rate limit protection** — request queue with 600ms delay, server-side 150 req/hr cap, clear error messages for Facebook error codes
- **Local database** — every data load is saved to SQLite (`ads_data.db`) for historical analysis
- **Token persistence** — tokens saved in browser localStorage, no need to re-enter on restart

## Requirements

- Python 3.8+
- A Facebook Developer App with Marketing API enabled
- Access Token(s) with `ads_read`, `ads_management`, `business_management` permissions

No external Python packages needed — uses only the standard library.

## Quick Start

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/fb-ads-dashboard.git
cd fb-ads-dashboard
```

### 2. Configure your accounts

Open `fb_dashboard.py` and edit the `TOKEN_GROUPS` and `ACCOUNTS` sections:

```javascript
var TOKEN_GROUPS=[
  {
    id:'group1',
    name:'CZ Accounts',
    label:'CZ',
    token:'',   // paste your token here, or leave empty and enter in the UI
    color:'#1877f2'
  }
];

var ACCOUNTS=[
  {id:'act_XXXXXXXXXXXXXXXXX', name:'My Account 1', cur:'CZK', group:'group1'},
  {id:'act_XXXXXXXXXXXXXXXXX', name:'My Account 2', cur:'CZK', group:'group1'},
];
```

**To find your Account IDs**, open this URL in your browser (replace with your token):
```
https://graph.facebook.com/v21.0/me/adaccounts?fields=name,account_id,currency&access_token=YOUR_TOKEN
```

### 3. Run

```bash
python3 fb_dashboard.py
```

The browser opens automatically at `http://localhost:8765`.

### 4. Enter your token(s)

Paste your Access Token(s) in the token fields and click **Load**.

## Getting an Access Token

1. Go to [developers.facebook.com](https://developers.facebook.com) → create a **Business** app
2. Add **Marketing API** product
3. Go to **Tools → Graph API Explorer** → select your app
4. Click **Generate Access Token** → check `ads_read`, `ads_management`, `business_management`
5. Go to **Tools → Access Token Debugger** → click **Extend Access Token** (valid 60 days)

For a permanent token, create a **System User** in Business Manager — it never expires.

## Desktop Shortcut (macOS)

Create a file `Dashboard.command` on your Desktop:

```bash
#!/bin/bash
cd ~/Documents
python3 fb_dashboard.py
```

Then make it executable:
```bash
chmod +x ~/Desktop/Dashboard.command
```

Double-click to launch.

## Data Storage

All data loads are automatically saved to `ads_data.db` (SQLite) in the same folder as the script. This builds up historical data for future analysis.

The database is excluded from Git via `.gitignore` — your ad data stays local.

## Rate Limits

The dashboard is designed to stay well within Facebook's API limits:

- Minimum 600ms between requests (sequential, never parallel)
- Server-side cap: 150 requests/hour (Facebook allows 200)
- Live counter in the toolbar: `API: X/150 per hour`
- Friendly error messages for all Facebook error codes (4, 17, 32, 190, 200, 613…)

## Project Structure

```
fb-ads-dashboard/
├── fb_dashboard.py   # Main app — Python server + HTML dashboard
├── ads_data.db       # SQLite database (auto-created, git-ignored)
├── README.md
├── .gitignore
└── LICENSE
```

## License

MIT — free to use, modify and distribute.
