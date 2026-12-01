# By Elali McNair 4/19/26
import os
import sys
import unittest
import uuid

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
BACKEND_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

for path in (PROJECT_ROOT, BACKEND_ROOT):
    if path not in sys.path:
        sys.path.append(path)

from app import create_app
from backend.config.db import get_connection
from backend.tests.conftest import TEST_PASSWORD as PASSWORD, create_verified_user, reset_rate_limits


class TestWishlistFeature(unittest.TestCase):
    """
    Updated 12/1/26 (Kyren Calvin): the app ignores the X-User-Id header and only trusts the
    login session, so these tests now create their own verified user, storefront and listing,
    log in through /auth/login, and delete everything afterwards (instead of borrowing the
    first user/listing in the database, which skipped the tests on an empty database).
    """

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.app.config["WTF_CSRF_ENABLED"] = False
        if get_connection() is None:
            raise unittest.SkipTest("Database not available.")

    def setUp(self):
        reset_rate_limits(self.app)  # login allows 5 attempts/minute
        tag = uuid.uuid4().hex[:8]
        self.username = f"wl_user_{tag}"
        self.seller = f"wl_seller_{tag}"
        self.client = self.app.test_client()

        self.user_id = create_verified_user(self.username)
        seller_id = create_verified_user(self.seller)
        storefront_id = self._query(
            "INSERT INTO storefronts (owner_id, brand_name) VALUES (%s, %s) RETURNING id",
            (seller_id, f"WL Store {tag}"), commit=True,
        )[0][0]
        self.listing_id = self._query(
            """INSERT INTO listings (storefront_id, title, price, fulfillment_type, quantity_on_hand, status)
               VALUES (%s, 'WL Hoodie', 30.00, 'IN_STOCK', 5, 'ACTIVE') RETURNING id""",
            (storefront_id,), commit=True,
        )[0][0]

        login = self.client.post("/auth/login", data={"username": self.username, "password": PASSWORD})
        self.assertIn(login.status_code, (200, 302), "test user could not log in")

    def tearDown(self):
        # Deleting the users cascades to the storefront, listing and wishlist rows.
        self._query("DELETE FROM users WHERE username IN (%s, %s)", (self.username, self.seller), commit=True)

    def _query(self, sql, params=(), commit=False):
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute(sql, params)
            rows = cur.fetchall() if cur.description else []
            if commit:
                conn.commit()
            return rows
        finally:
            cur.close()
            conn.close()

    def test_add_get_check_and_remove_wishlist_item(self):
        add_response = self.client.post(
            "/api/wishlist",
            json={"listing_id": self.listing_id},
        )
        self.assertEqual(add_response.status_code, 201, add_response.get_data(as_text=True))

        check_response = self.client.get(
            f"/api/wishlist/{self.listing_id}/check",
        )
        self.assertEqual(check_response.status_code, 200)
        self.assertTrue(check_response.get_json()["in_wishlist"])

        wishlist_response = self.client.get(
            "/api/wishlist",
        )
        self.assertEqual(wishlist_response.status_code, 200, wishlist_response.get_data(as_text=True))

        wishlist = wishlist_response.get_json().get("wishlist", [])
        matched_item = next(
            (item for item in wishlist if int(item.get("listing_id", -1)) == self.listing_id),
            None,
        )

        self.assertIsNotNone(matched_item)
        self.assertIn("listing", matched_item)
        self.assertIn("storefront", matched_item)
        self.assertIn("title", matched_item["listing"])
        self.assertIn("price", matched_item["listing"])
        self.assertIn("brand_name", matched_item["storefront"])

        remove_response = self.client.delete(
            f"/api/wishlist/{self.listing_id}",
        )
        self.assertEqual(remove_response.status_code, 200, remove_response.get_data(as_text=True))

        final_check_response = self.client.get(
            f"/api/wishlist/{self.listing_id}/check",
        )
        self.assertEqual(final_check_response.status_code, 200)
        self.assertFalse(final_check_response.get_json()["in_wishlist"])

    def test_duplicate_add_returns_error(self):
        first_response = self.client.post(
            "/api/wishlist",
            json={"listing_id": self.listing_id},
        )
        self.assertEqual(first_response.status_code, 201, first_response.get_data(as_text=True))

        second_response = self.client.post(
            "/api/wishlist",
            json={"listing_id": self.listing_id},
        )
        self.assertEqual(second_response.status_code, 400, second_response.get_data(as_text=True))
        self.assertIn("already in wishlist", second_response.get_data(as_text=True).lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
