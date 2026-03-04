"""Export Shopify product catalog to ML-ready formats."""

import argparse
import csv
import json
import logging
import re
import time
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

SHOPIFY_API_VERSION = "2024-10"


class ShopifyCatalogExporter:
    """Exports products from Shopify Admin API."""

    def __init__(self, store: str, access_token: str):
        self.base_url = f"https://{store}/admin/api/{SHOPIFY_API_VERSION}"
        self.headers = {
            "X-Shopify-Access-Token": access_token,
            "Content-Type": "application/json",
        }
        self.client = httpx.Client(headers=self.headers, timeout=30)

    def _get(self, endpoint: str, params: dict = None) -> dict:
        """Make authenticated GET request with rate limiting."""
        url = f"{self.base_url}/{endpoint}.json"
        response = self.client.get(url, params=params)

        # Handle rate limiting
        if response.status_code == 429:
            retry_after = float(response.headers.get("Retry-After", 2))
            logger.warning(f"Rate limited. Retrying in {retry_after}s...")
            time.sleep(retry_after)
            response = self.client.get(url, params=params)

        response.raise_for_status()
        return response.json()

    def _strip_html(self, html: str) -> str:
        """Remove HTML tags and clean whitespace."""
        text = re.sub(r"<[^>]+>", " ", html)
        text = re.sub(r"&nbsp;", " ", text)
        text = re.sub(r"&amp;", "&", text)
        text = re.sub(r"&lt;", "<", text)
        text = re.sub(r"&gt;", ">", text)
        text = re.sub(r"\s+", " ", text)
        return text.strip()

    def get_products(
        self,
        collection: str = None,
        include_metafields: bool = False,
        limit: int = 250,
    ) -> list[dict]:
        """Fetch all products from the store.

        Args:
            collection: Optional collection title to filter by.
            include_metafields: Whether to fetch metafields per product.
            limit: Products per page (max 250).

        Returns:
            List of normalized product dicts.
        """
        products = []
        params = {"limit": min(limit, 250)}

        if collection:
            collection_id = self._find_collection(collection)
            if collection_id:
                params["collection_id"] = collection_id

        # Paginate through all products
        page_info = None
        while True:
            if page_info:
                params = {"limit": min(limit, 250), "page_info": page_info}

            data = self._get("products", params)
            raw_products = data.get("products", [])

            if not raw_products:
                break

            for raw in raw_products:
                product = self._normalize_product(raw)

                if include_metafields:
                    metafields = self._get_metafields(raw["id"])
                    product["metafields"] = metafields

                products.append(product)

            logger.info(f"Fetched {len(products)} products...")

            # Check for next page
            # In practice, use Link header for cursor pagination
            if len(raw_products) < limit:
                break

            page_info = None  # Simplified — real implementation uses Link header
            break  # Safety break for non-paginated demo

        logger.info(f"Total products exported: {len(products)}")
        return products

    def _normalize_product(self, raw: dict) -> dict:
        """Normalize a Shopify product into clean schema."""
        variants = []
        for v in raw.get("variants", []):
            variants.append({
                "sku": v.get("sku", ""),
                "price": v.get("price", "0"),
                "compare_at_price": v.get("compare_at_price"),
                "inventory_quantity": v.get("inventory_quantity", 0),
                "option1": v.get("option1"),
                "option2": v.get("option2"),
                "option3": v.get("option3"),
                "weight": v.get("weight", 0),
                "weight_unit": v.get("weight_unit", "kg"),
            })

        images = [img.get("src", "") for img in raw.get("images", [])]

        # Get primary variant price
        primary_price = "0"
        primary_sku = ""
        if variants:
            primary_price = variants[0].get("price", "0")
            primary_sku = variants[0].get("sku", "")

        return {
            "id": raw.get("id"),
            "name": raw.get("title", ""),
            "description": self._strip_html(raw.get("body_html", "") or ""),
            "category": raw.get("product_type", ""),
            "brand": raw.get("vendor", ""),
            "price": primary_price,
            "currency": "EUR",  # Default, could be fetched from shop settings
            "sku": primary_sku,
            "tags": [t.strip() for t in raw.get("tags", "").split(",") if t.strip()],
            "status": raw.get("status", "active"),
            "variants": variants,
            "images": images,
            "created_at": raw.get("created_at"),
            "updated_at": raw.get("updated_at"),
        }

    def _find_collection(self, title: str) -> int | None:
        """Find collection ID by title."""
        for endpoint in ["custom_collections", "smart_collections"]:
            data = self._get(endpoint, {"title": title})
            collections = data.get(endpoint, [])
            if collections:
                return collections[0]["id"]
        logger.warning(f"Collection '{title}' not found")
        return None

    def _get_metafields(self, product_id: int) -> dict:
        """Fetch metafields for a product."""
        data = self._get(f"products/{product_id}/metafields")
        metafields = {}
        for mf in data.get("metafields", []):
            key = f"{mf.get('namespace', '')}.{mf.get('key', '')}"
            metafields[key] = mf.get("value", "")
        return metafields

    def close(self):
        self.client.close()


def export_json(products: list[dict], output_path: str):
    """Export products to JSON."""
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(products, f, indent=2, ensure_ascii=False)
    logger.info(f"Exported {len(products)} products to {output_path}")


def export_csv(products: list[dict], output_path: str):
    """Export products to CSV (flattened, one row per product)."""
    if not products:
        return

    fieldnames = ["name", "description", "category", "brand", "price",
                  "currency", "sku", "tags", "status", "images"]

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for p in products:
            row = {k: p.get(k, "") for k in fieldnames}
            row["tags"] = ", ".join(p.get("tags", []))
            row["images"] = ", ".join(p.get("images", []))
            writer.writerow(row)

    logger.info(f"Exported {len(products)} products to {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Export Shopify catalog for ML")
    parser.add_argument("--store", required=True, help="Shopify store domain")
    parser.add_argument("--token", required=True, help="Admin API access token")
    parser.add_argument("--output", required=True, help="Output file path")
    parser.add_argument("--format", default="json", choices=["json", "csv"])
    parser.add_argument("--collection", help="Filter by collection title")
    parser.add_argument("--metafields", action="store_true", help="Include metafields")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    exporter = ShopifyCatalogExporter(args.store, args.token)
    try:
        products = exporter.get_products(
            collection=args.collection,
            include_metafields=args.metafields,
        )

        Path(args.output).parent.mkdir(parents=True, exist_ok=True)

        if args.format == "csv":
            export_csv(products, args.output)
        else:
            export_json(products, args.output)

    finally:
        exporter.close()


if __name__ == "__main__":
    main()
