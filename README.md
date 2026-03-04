# shopify-catalog-cli

CLI tool for exporting Shopify product catalogs into ML-ready formats.

Connects to Shopify Admin API, pulls products with all variants/images/metafields, and outputs clean JSON or CSV ready for training pipelines.

## Install

```bash
pip install -r requirements.txt
```

## Usage

```bash
# Export full catalog as JSON
python export.py --store mystore.myshopify.com --token shpat_xxxxx --output catalog.json

# Export as CSV
python export.py --store mystore.myshopify.com --token shpat_xxxxx --output catalog.csv --format csv

# Filter by collection
python export.py --store mystore.myshopify.com --token shpat_xxxxx --collection "Winter 2025" --output winter.json

# Include metafields
python export.py --store mystore.myshopify.com --token shpat_xxxxx --metafields --output catalog_full.json
```

## Output Schema

```json
{
  "name": "Product Title",
  "description": "HTML-stripped description",
  "category": "Product type",
  "brand": "Vendor",
  "price": "29.99",
  "currency": "EUR",
  "sku": "SKU-001",
  "variants": [...],
  "tags": ["tag1", "tag2"],
  "images": ["url1", "url2"],
  "metafields": {...}
}
```

## Why

Shopify's CSV export is messy — one row per variant, HTML in descriptions, no metafields. This tool gives you a clean, flat product list ready for ML pipelines.
