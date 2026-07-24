# Dubai Real Estate Scraper

A production-ready generic Selenium scraper targeting Dubai real estate portals.
Built with `undetected-chromedriver` for stealth — no proxies needed at standard volume.

## Supported Sites
- Tier-2 Listing Portals & Agencies : fazwaz.ae, hausandhaus.com, zoom.properties
- Major Real Estate Developer Databases : Emaar Properties, DAMAC Properties, Nakheel Sales, Deyaar       Development & Sobha Realty
- Government Registries (Public Data Only) : Dubai Land Department (DLD) Transaction Registry

## Features
- Schema-driven: define fields at runtime — no hardcoding required
- Infinite scroll support
- Pagination (next-button and URL-pattern modes)
- Login automation with cookie persistence
- File download handling (CSV, Excel, PDF)
- Auto-retry on network failures
- Human-like typing and delays for stealth

## Requirements
```bash
pip install selenium undetected-chromedriver pandas openpyxl
```

## Usage
```bash
python selenium_template.py
```

Then follow the prompts:
1. Paste the URL to scrape
2. Choose loading mode (scroll / pagination / single page)
3. Define the CSS selectors for your data fields
4. Get a clean DataFrame output

## Output Example
| Title | Price | District | Beds | Area |
|-------|-------|----------|------|------|
| Marina Heights | 1,200,000 | Dubai Marina | 2 | 1100 |
| Downtown Apt | 2,500,000 | Downtown Dubai | 3 | 1800 |

## Author
ANDRIANTSOA Finaritrarimanana