"""
Database schema migrations.
Handles backward-compatible incremental schema evolution without data loss.
"""
import logging

logger = logging.getLogger('clinic.db')


def run_migrations(db) -> None:
    """Safely runs incremental migrations without data loss."""
    try:
        # 1. users table: must_change_password
        user_cols = [col['name'] for col in db.execute("PRAGMA table_info(users)").fetchall()]
        if 'must_change_password' not in user_cols:
            db.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER DEFAULT 0")
            logger.info("Migrated users table: Added must_change_password column.")

        # 2. peme_encounters table: payment_status
        enc_cols = [col['name'] for col in db.execute("PRAGMA table_info(peme_encounters)").fetchall()]
        if 'payment_status' not in enc_cols:
            db.execute("ALTER TABLE peme_encounters ADD COLUMN payment_status TEXT DEFAULT 'Pending'")
            logger.info("Migrated peme_encounters table: Added payment_status column.")

        # 3. station_results table: result_data, overall_status, recorded_by, recorded_at, is_locked
        sr_cols = [col['name'] for col in db.execute("PRAGMA table_info(station_results)").fetchall()]
        if sr_cols:
            if 'result_data' not in sr_cols:
                db.execute("ALTER TABLE station_results ADD COLUMN result_data TEXT DEFAULT ''")
                logger.info("Migrated station_results: Added result_data.")
            if 'overall_status' not in sr_cols:
                db.execute("ALTER TABLE station_results ADD COLUMN overall_status TEXT DEFAULT 'Within Range'")
                logger.info("Migrated station_results: Added overall_status.")
            if 'recorded_by' not in sr_cols:
                db.execute("ALTER TABLE station_results ADD COLUMN recorded_by INTEGER DEFAULT 1")
                logger.info("Migrated station_results: Added recorded_by.")
            if 'recorded_at' not in sr_cols:
                db.execute("ALTER TABLE station_results ADD COLUMN recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
                logger.info("Migrated station_results: Added recorded_at.")
            if 'is_locked' not in sr_cols:
                db.execute("ALTER TABLE station_results ADD COLUMN is_locked INTEGER DEFAULT 0")
                logger.info("Migrated station_results: Added is_locked.")

        # 4. billing_payments table: official_receipt_number, cashier_id, payment_status, remarks
        bp_cols = [col['name'] for col in db.execute("PRAGMA table_info(billing_payments)").fetchall()]
        if bp_cols:
            if 'official_receipt_number' not in bp_cols:
                db.execute("ALTER TABLE billing_payments ADD COLUMN official_receipt_number TEXT")
                logger.info("Migrated billing_payments: Added official_receipt_number.")
            if 'cashier_id' not in bp_cols:
                db.execute("ALTER TABLE billing_payments ADD COLUMN cashier_id INTEGER")
                logger.info("Migrated billing_payments: Added cashier_id.")
            if 'payment_status' not in bp_cols:
                db.execute("ALTER TABLE billing_payments ADD COLUMN payment_status TEXT DEFAULT 'Paid'")
                logger.info("Migrated billing_payments: Added payment_status.")
            if 'remarks' not in bp_cols:
                db.execute("ALTER TABLE billing_payments ADD COLUMN remarks TEXT")
                logger.info("Migrated billing_payments: Added remarks.")
    except Exception as e:
        logger.warning("Migration skipped or table not ready: %s", e)
