# backend/listing_search.py
# GET /api/listings?q=hoodie&sort=price_asc&page=1&limit=20
from flask import Blueprint, jsonify, request
from psycopg2.extras import RealDictCursor


from db import get_connection as get_db_connection

listing_search = Blueprint("listing_search", __name__)

# Whitelist: user input only selects a key, it never goes into SQL directly.
# id is the tie-breaker so paging stays stable when prices/dates match.
SORTS = {
    # Prefixed with l. because the query now joins storefronts and users - updated by Jasmine Mark 11/14/26
    "newest": "l.created_at DESC, l.id DESC",
    "price_asc": "l.price ASC NULLS LAST, l.id ASC",
    "price_desc": "l.price DESC NULLS LAST, l.id DESC",
    "popular": "(SELECT COUNT(*) FROM wishlist w WHERE w.listing_id = l.id) DESC, l.created_at DESC, l.id DESC",
}


def _int_arg(name, default, low, high):
    try:
        value = int(request.args.get(name, default))
    except (TypeError, ValueError):
        return default
    return max(low, min(value, high))


@listing_search.get("/api/listings")
def search_listings():
    q = (request.args.get("q") or "").strip()[:100]
    sort_key = request.args.get("sort", "newest")
    if sort_key not in SORTS:
        sort_key = "newest"

    limit = _int_arg("limit", 20, 1, 50)
    page = _int_arg("page", 1, 1, 100000)
    offset = (page - 1) * limit

    params = []
    # Only listed items from stores whose owner is active
    conditions = ["l.status IN ('ACTIVE', 'SOLD_OUT')", "u.is_active = TRUE", "s.is_active = TRUE"]
    if q:
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append("l.title ILIKE %s") #bug fix: column is title, not name - updated by Jasmine Mark 11/14/26
        params.append(f"%{escaped}%")
    where = "WHERE " + " AND ".join(conditions)

    params += [limit, offset]

    # Safe to use an f-string here: `where` and the ORDER BY come from
    # fixed strings above, and all user values are passed as parameters.
    # storefront_name and image_url (the primary photo, else the first one) feed the
    # product cards on New Drops and Hot - Obi Achebe 12/11/26
    sql = f"""
        SELECT l.id, l.storefront_id, l.title AS name, l.price, l.created_at,
               s.brand_name AS storefront_name,
               (SELECT i.image_url FROM listing_images i
                 WHERE i.listing_id = l.id
                 ORDER BY i.is_primary DESC, i.id ASC
                 LIMIT 1) AS image_url,
               COUNT(*) OVER() AS total
        FROM listings l
        JOIN storefronts s ON s.id = l.storefront_id
        JOIN users u ON u.id = s.owner_id
        {where}
        ORDER BY {SORTS[sort_key]}
        LIMIT %s OFFSET %s
    """

    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    finally:
        conn.close()

    total = rows[0]["total"] if rows else 0
    items = [
        {
            "id": r["id"],
            "storefront_id": r["storefront_id"],
            "name": r["name"],
            "price": float(r["price"]) if r["price"] is not None else None,
            "created_at": r["created_at"].isoformat(),
            "storefront_name": r.get("storefront_name"),
            "image_url": r.get("image_url"),
        }
        for r in rows
    ]
    return jsonify(items=items, total=total, page=page, limit=limit, sort=sort_key, q=q)


# In app.py:
#   from backend.listing_search import listing_search
#   app.register_blueprint(listing_search)
