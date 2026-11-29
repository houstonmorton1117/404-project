"""
init_db.py

Purpose:
This file initializes the PostgreSQL database schema for The Vault.
It creates all required database tables if they do not already exist.

Run this file manually when:
- Setting up the project for the first time
- Deploying to a new environment
- Ensuring the database schema is properly initialized
"""

# The Vault Campus Marketplace
# CSC 405 Sp 26'
# Updated by Day Ekoi - Iteration 5 - 4/20/26 - added contact_info, preview_image_1-4, categories columns to storefronts; added ALTER TABLE migrations

# updated by jasmine mark 11/14/26 - re-raise errors on failure so startup can report them, and rollback half-finished changes

import psycopg2
import os
from dotenv import load_dotenv

load_dotenv()


def create_vault_tables():
    # errors are re-reasied (not just printed) so startup can report them
    conn = None
    try:
        conn = psycopg2.connect(
            host=os.getenv("DB_HOST"),
            database=os.getenv("DB_NAME"),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            port=int(os.getenv("DB_PORT", 5432)),  # respect DB_PORT like config/db.py does
        )

        cur = conn.cursor()

        # ________________________________________________________
        # USERS TABLE
        # ________________________________________________________
        create_users_table = """
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username VARCHAR(50) UNIQUE NOT NULL,
                password TEXT NOT NULL,
                email VARCHAR(100) UNIQUE NOT NULL,
                role VARCHAR(10) DEFAULT 'user',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """
        cur.execute(create_users_table)

        # Login security: track failed attempts and temporary lockouts
        cur.execute("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS failed_login_attempts INTEGER NOT NULL DEFAULT 0;
        """)

        cur.execute("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS locked_until TIMESTAMPTZ;
        """)

        # Added by Joshua Hall on 11/13/2026 - Email verification status
        # New accounts are unverified until they confirm their email.
        cur.execute("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS email_verified BOOLEAN NOT NULL DEFAULT FALSE;
        """)

        # Added by Joshua Hall on 11/29/2026 - Exempt legacy accounts from email verification
        cur.execute("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS email_verification_exempt BOOLEAN NOT NULL DEFAULT FALSE;
        """)

        cur.execute("""
            UPDATE users
            SET email_verification_exempt = TRUE
            WHERE created_at < '2026-11-13 00:00:00'
            AND email_verification_exempt = FALSE;
        """)

        cur.execute("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS verification_code_hash TEXT;
        """)

        cur.execute("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS verification_expires_at TIMESTAMPTZ;
        """)

        # Added by Joshua Hall on 11/14/2026 - Limit email verification attempts
        cur.execute("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS verification_attempts INTEGER NOT NULL DEFAULT 0;
        """)

        # Added by Joshua Hall on 11/14/2026 - Track verification email resend cooldown
        cur.execute("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS verification_sent_at TIMESTAMPTZ;
        """)
        # Account deactivation: admins deactivate users instead of deleting them, so their storefronts, listings and orders are kept. Existing users start active. - Jasmine Mark 11/12/26
        cur.execute("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;
        """)


        # ________________________________________________________
        # STOREFRONTS TABLE (One storefront per user)
        # Added by Day Ekoi 2/26/26
        # Updated by Day Ekoi 4/20/26 - added contact_info, preview_image_1-4 columns
        # ________________________________________________________
        create_storefronts_table = """
            CREATE TABLE IF NOT EXISTS storefronts (
                id SERIAL PRIMARY KEY,
                owner_id INTEGER NOT NULL UNIQUE,
                brand_name VARCHAR(80) NOT NULL,
                bio TEXT,
                logo_url TEXT,
                banner_url TEXT,
                contact_info TEXT,
                preview_image_1 TEXT,
                preview_image_2 TEXT,
                preview_image_3 TEXT,
                preview_image_4 TEXT,
                categories TEXT,
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                CONSTRAINT fk_storefront_owner
                    FOREIGN KEY(owner_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            );
        """
        cur.execute(create_storefronts_table)

        # Migrations for existing databases - Added by Day Ekoi 4/20/26
        cur.execute("ALTER TABLE storefronts ADD COLUMN IF NOT EXISTS contact_info TEXT;")
        cur.execute("ALTER TABLE storefronts ADD COLUMN IF NOT EXISTS preview_image_1 TEXT;")
        cur.execute("ALTER TABLE storefronts ADD COLUMN IF NOT EXISTS preview_image_2 TEXT;")
        cur.execute("ALTER TABLE storefronts ADD COLUMN IF NOT EXISTS preview_image_3 TEXT;")
        cur.execute("ALTER TABLE storefronts ADD COLUMN IF NOT EXISTS preview_image_4 TEXT;")
        cur.execute("ALTER TABLE storefronts ADD COLUMN IF NOT EXISTS categories TEXT;")
        # Backfill is_active so existing rows are never NULL (NULL was treated as deactivated)
        cur.execute("ALTER TABLE storefronts ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE;")
        cur.execute("UPDATE storefronts SET is_active = TRUE WHERE is_active IS NULL;")

        # ________________________________________________________
        # LISTINGS TABLE (Each listing belongs to a storefront)
        # Added by Day Ekoi 2/26/26
        # ________________________________________________________
        create_listings_table = """
            CREATE TABLE IF NOT EXISTS listings (
                id SERIAL PRIMARY KEY,
                storefront_id INTEGER NOT NULL,

                title VARCHAR(120) NOT NULL,
                description TEXT,
                price NUMERIC(10,2) NOT NULL CHECK (price >= 0),

                fulfillment_type VARCHAR(20) NOT NULL
                    CHECK (fulfillment_type IN ('IN_STOCK', 'PREORDER')),

                quantity_on_hand INTEGER CHECK (quantity_on_hand >= 0),

                sizes_available TEXT,

                status VARCHAR(20) DEFAULT 'ACTIVE'
                    CHECK (status IN ('ACTIVE', 'INACTIVE', 'SOLD_OUT', 'DELETED')),

                storefront_restore_status VARCHAR(20),
                deleted_restore_status VARCHAR(20),

                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                CONSTRAINT fk_listing_storefront
                    FOREIGN KEY(storefront_id)
                    REFERENCES storefronts(id)
                    ON DELETE CASCADE
            );
        """
        cur.execute(create_listings_table)
        cur.execute("ALTER TABLE listings ADD COLUMN IF NOT EXISTS storefront_restore_status VARCHAR(20);")
        cur.execute("ALTER TABLE listings ADD COLUMN IF NOT EXISTS deleted_restore_status VARCHAR(20);")
        cur.execute("ALTER TABLE listings ADD COLUMN IF NOT EXISTS is_made_to_order BOOLEAN DEFAULT FALSE;")
        cur.execute("UPDATE listings SET is_made_to_order = FALSE WHERE is_made_to_order IS NULL;")

        # ________________________________________________________
        # LISTING IMAGES TABLE (Multiple images per listing)
        # Added by Day Ekoi 2/26/26
        # ________________________________________________________
        create_listing_images_table = """
            CREATE TABLE IF NOT EXISTS listing_images (
                id SERIAL PRIMARY KEY,
                listing_id INTEGER NOT NULL,
                image_url TEXT NOT NULL,
                is_primary BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                CONSTRAINT fk_image_listing
                    FOREIGN KEY(listing_id)
                    REFERENCES listings(id)
                    ON DELETE CASCADE
            );
        """
        cur.execute(create_listing_images_table)

        # ________________________________________________________
        # LISTING SIZES TABLE (Inventory per size)
        # Added by Day Ekoi 2/26/26
        # ________________________________________________________
        create_listing_sizes_table = """
            CREATE TABLE IF NOT EXISTS listing_sizes (
                id SERIAL PRIMARY KEY,
                listing_id INTEGER NOT NULL,
                size VARCHAR(20) NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity >= 0),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                CONSTRAINT fk_size_listing
                    FOREIGN KEY(listing_id)
                    REFERENCES listings(id)
                    ON DELETE CASCADE,

                CONSTRAINT unique_listing_size
                    UNIQUE (listing_id, size)
            );
        """
        cur.execute(create_listing_sizes_table)

        # ________________________________________________________
        # PURCHASES TABLE (Purchase history for users)
        # Added by Elali McNair 3/3/26
        # The frontend protion of this code is not finished or implemented yet. Therfore, this code is not oporational or properly implemented yet.
        # ________________________________________________________
        create_purchases_table = """
            CREATE TABLE IF NOT EXISTS purchases (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL,
                listing_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                purchase_price NUMERIC(10,2) NOT NULL CHECK (purchase_price >= 0),
                purchase_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                CONSTRAINT fk_purchase_user
                    FOREIGN KEY(user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE,

                CONSTRAINT fk_purchase_listing
                    FOREIGN KEY(listing_id)
                    REFERENCES listings(id)
                    ON DELETE CASCADE
            );
        """
        cur.execute(create_purchases_table)

        # ________________________________________________________
        # WISHLIST TABLE (User wishlists)
        # Added by Elali McNair 3/3/26
        # The frontend protion of this code is not finished or implemented yet. Therfore, this code is not oporational or properly implemented yet.
        # ________________________________________________________
        create_wishlist_table = """
            CREATE TABLE IF NOT EXISTS wishlist (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL,
                listing_id INTEGER NOT NULL,
                added_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                CONSTRAINT fk_wishlist_user
                    FOREIGN KEY(user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE,

                CONSTRAINT fk_wishlist_listing
                    FOREIGN KEY(listing_id)
                    REFERENCES listings(id)
                    ON DELETE CASCADE,

                CONSTRAINT unique_user_listing_wishlist
                    UNIQUE (user_id, listing_id)
            );
        """
        cur.execute(create_wishlist_table)

        # ________________________________________________________
        # RETURNS TABLE
        # Tracks return requests without hard deletion.
        # ________________________________________________________
        create_returns_table = """
            CREATE TABLE IF NOT EXISTS returns (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL,
                order_number VARCHAR(120) NOT NULL,
                reason TEXT NOT NULL,
                has_damage BOOLEAN NOT NULL,
                damage_image_url TEXT,
                status VARCHAR(20) NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'reviewed', 'approved', 'rejected', 'resolved')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_deleted BOOLEAN DEFAULT FALSE,

                CONSTRAINT fk_return_user
                    FOREIGN KEY(user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            );
        """
        cur.execute(create_returns_table)

        cur.execute("ALTER TABLE returns ADD COLUMN IF NOT EXISTS damage_image_url TEXT;")
        cur.execute("ALTER TABLE returns ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;")
        cur.execute("ALTER TABLE returns ADD COLUMN IF NOT EXISTS is_deleted BOOLEAN DEFAULT FALSE;")

        # Return approvals - added 11/14/26. An admin can now mark a return 'approved' (which refunds
        # the order automatically) or 'rejected'. Databases created before this still have the old
        # three-status rule, so swap it for the new one once.
        cur.execute("""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conname = 'returns_status_check'
                      AND pg_get_constraintdef(oid) LIKE '%approved%'
                ) THEN
                    ALTER TABLE returns DROP CONSTRAINT IF EXISTS returns_status_check;
                    ALTER TABLE returns ADD CONSTRAINT returns_status_check
                        CHECK (status IN ('pending', 'reviewed', 'approved', 'rejected', 'resolved'));
                END IF;
            END $$;
        """)

        # ________________________________________________________
        # CART ITEMS TABLE (Persistent Bag)
        # Added by Ryan Grimes 4/12/26
        # ________________________________________________________
        create_cart_items_table = """
            CREATE TABLE IF NOT EXISTS cart_items (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL,
                item_id INTEGER,
                item_name VARCHAR(255) NOT NULL,
                price NUMERIC(10,2) NOT NULL CHECK (price >= 0),
                quantity INTEGER NOT NULL DEFAULT 1,
                size VARCHAR(50),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                CONSTRAINT fk_cart_user
                    FOREIGN KEY(user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            );
        """
        cur.execute(create_cart_items_table)

        # ________________________________________________________
        # ORDERS TABLE (Checkout orders)
        # Added by Day Ekoi 4/22/26
        # ________________________________________________________
        create_orders_table = """
            CREATE TABLE IF NOT EXISTS orders (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL,
                confirmation_number VARCHAR(50) UNIQUE NOT NULL,
                buyer_first_name VARCHAR(100) NOT NULL,
                buyer_last_name VARCHAR(100) NOT NULL,
                buyer_email VARCHAR(255) NOT NULL,
                buyer_contact VARCHAR(100) NOT NULL,
                buyer_meeting_location TEXT NOT NULL,
                total_amount NUMERIC(10,2) NOT NULL,
                order_status VARCHAR(20) DEFAULT 'SUBMITTED',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                CONSTRAINT fk_order_user
                    FOREIGN KEY(user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            );
        """
        cur.execute(create_orders_table)

        # Simulated in-platform payment fields - added for I3 payments feature.
        # Only the last 4 digits of the card are ever stored; the full card
        # number and CVV are validated in memory during checkout and discarded.
        cur.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS payment_method VARCHAR(20) DEFAULT 'CARD';")
        cur.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS card_last4 VARCHAR(4);")
        cur.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS payment_status VARCHAR(20) DEFAULT 'PAID';")
        cur.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS transaction_ref VARCHAR(40);")

        # Payment statuses - added 11/14/26 for the payment token system.
        # New orders start as AUTHORIZED (card on hold) and become PAID once the charge goes through;
        # the Stripe webhook and approved returns can move them to FAILED or REFUNDED.
        # Only these four values are allowed from now on. NOT VALID means rows saved before this
        # change aren't re-checked, so an older database with other values still starts up.
        # Each step only runs if it hasn't been done yet, because this file runs on every startup.
        cur.execute("""
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name = 'orders' AND column_name = 'payment_status'
                      AND column_default LIKE '%PAID%'
                ) THEN
                    ALTER TABLE orders ALTER COLUMN payment_status SET DEFAULT 'AUTHORIZED';
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'orders_payment_status_check') THEN
                    ALTER TABLE orders ADD CONSTRAINT orders_payment_status_check
                        CHECK (payment_status IN ('AUTHORIZED', 'PAID', 'FAILED', 'REFUNDED')) NOT VALID;
                END IF;
            END $$;
        """)
        # The Stripe webhook looks orders up by their payment intent id.
        cur.execute("CREATE INDEX IF NOT EXISTS idx_orders_transaction_ref ON orders (transaction_ref);")

        # ________________________________________________________
        # ORDER ITEMS TABLE (Items per order)
        # Added by Day Ekoi 4/22/26
        # ________________________________________________________
        create_order_items_table = """
            CREATE TABLE IF NOT EXISTS order_items (
                id SERIAL PRIMARY KEY,
                order_id INTEGER NOT NULL,
                listing_id INTEGER,
                item_name VARCHAR(255) NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                price_at_purchase NUMERIC(10,2) NOT NULL,
                selected_size VARCHAR(50),

                CONSTRAINT fk_order_item_order
                    FOREIGN KEY(order_id)
                    REFERENCES orders(id)
                    ON DELETE CASCADE
            );
        """
        cur.execute(create_order_items_table)

        # ________________________________________________________
        # STOREFRONT FOLLOWS TABLE (Users following a storefront)
        # Added by Houston Morton - Iteration 4
        # ________________________________________________________
        create_storefront_follows_table = """
            CREATE TABLE IF NOT EXISTS storefront_follows (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL,
                storefront_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                CONSTRAINT fk_follow_user
                    FOREIGN KEY(user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE,
                CONSTRAINT fk_follow_storefront
                    FOREIGN KEY(storefront_id)
                    REFERENCES storefronts(id)
                    ON DELETE CASCADE,
                CONSTRAINT unique_follow
                    UNIQUE (user_id, storefront_id)
            );
        """
        cur.execute(create_storefront_follows_table)

        # ________________________________________________________
        # NOTIFICATIONS TABLE (In-app notifications)
        # Added by Houston Morton - Iteration 4
        # ________________________________________________________
        create_notifications_table = """
            CREATE TABLE IF NOT EXISTS notifications (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL,
                type VARCHAR(30) NOT NULL,
                message TEXT NOT NULL,
                link TEXT,
                is_read BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                CONSTRAINT fk_notification_user
                    FOREIGN KEY(user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            );
        """
        cur.execute(create_notifications_table)

        conn.commit()

        print("DATABASE INITIALIZED: users, storefronts, listings, listing_images, listing_sizes, purchases, wishlist, orders, order_items, storefront_follows, and notifications tables are ready.")

        cur.close()

    except Exception:
        # undo any half-finished changes, then pass the error on to the caller
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass  # connection already broken; keep the original error
        raise

    finally:
        # Always close the connection, even after an error
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    create_vault_tables()
