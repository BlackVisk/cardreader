import os
import logging
import time
import json
from dotenv import load_dotenv
from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy.orm import sessionmaker
from database import engine, Inventory, Profile, ValuationSnapshot
from pricing import run_pricing_engine

# --- SETUP ---
load_dotenv()
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

Session = sessionmaker(bind=engine)

# --- JOB DEFINITIONS ---

def refresh_all_prices():
    """
    Job to iterate through all inventory items and update their prices.
    """
    logger.info("Starting nightly price refresh job.")
    db = Session()

    api_keys = {
        "tcgplayer_public": os.getenv("TCGPLAYER_PUBLIC_KEY"),
        "tcgplayer_private": os.getenv("TCGPLAYER_PRIVATE_KEY"),
        "ebay_app_id": os.getenv("EBAY_APP_ID"),
    }

    if not any(api_keys.values()):
        logger.warning("No API keys found in environment. Skipping price refresh job.")
        db.close()
        return

    inventory_items = db.query(Inventory).all()
    logger.info(f"Found {len(inventory_items)} items to refresh.")

    for i, item in enumerate(inventory_items):
        logger.info(f"Processing item {i+1}/{len(inventory_items)}: {item.name} (ID: {item.id})")

        # Reconstruct the card_data object needed for the pricing engine
        raw_payload = json.loads(item.raw_price_payload) if item.raw_price_payload else {}
        card_data = {
            "id": item.card_api_id,
            "name": item.name,
            "set": {"name": item.set_name},
            "tcgplayer": {
                "prices": raw_payload.get("ptcg_embedded")
            }
        }

        try:
            raw_results, aggregated = run_pricing_engine(card_data, api_keys)

            if aggregated:
                item.price_low = aggregated.get("low")
                item.price_mid = aggregated.get("mid")
                item.price_high = aggregated.get("high")
                item.price_last_checked = time.strftime("%Y-%m-%dT%H:%M:%SZ")
                item.raw_price_payload = json.dumps(raw_results)
                logger.info(f"Updated prices for {item.name}: Low=${item.price_low}, Mid=${item.price_mid}, High=${item.price_high}")
            else:
                logger.warning(f"No pricing data found for {item.name}.")

            # Commit after each item to save progress
            db.commit()
            time.sleep(2) # Be nice to the APIs

        except Exception as e:
            logger.error(f"Failed to process item {item.id} ({item.name}): {e}")
            db.rollback()

    db.close()
    logger.info("Finished nightly price refresh job.")


def take_all_snapshots():
    """
    Job to take a valuation snapshot for every profile.
    """
    logger.info("Starting daily valuation snapshot job.")
    db = Session()

    profiles = db.query(Profile).all()
    logger.info(f"Found {len(profiles)} profiles to snapshot.")

    for profile in profiles:
        try:
            inventory_items = db.query(Inventory).filter(Inventory.profile_id == profile.id).all()
            if not inventory_items:
                logger.info(f"Skipping profile '{profile.name}' (ID: {profile.id}) as it has no inventory.")
                continue

            total_low = sum(item.price_low * item.quantity for item in inventory_items if item.price_low)
            total_mid = sum(item.price_mid * item.quantity for item in inventory_items if item.price_mid)
            total_high = sum(item.price_high * item.quantity for item in inventory_items if item.price_high)

            new_snapshot = ValuationSnapshot(
                profile_id=profile.id,
                total_low=total_low,
                total_mid=total_mid,
                total_high=total_high,
                notes="Automatic daily snapshot"
            )
            db.add(new_snapshot)
            logger.info(f"Created snapshot for profile '{profile.name}': Mid value ${total_mid:,.2f}")
            db.commit()

        except Exception as e:
            logger.error(f"Failed to create snapshot for profile {profile.id} ({profile.name}): {e}")
            db.rollback()

    db.close()
    logger.info("Finished daily valuation snapshot job.")


# --- SCHEDULER SETUP ---

if __name__ == "__main__":
    scheduler = BlockingScheduler()

    logger.info("Scheduler worker started.")

    if os.getenv("ENABLE_NIGHTLY_REFRESH", "false").lower() == "true":
        # Schedule to run every day at 2 AM
        scheduler.add_job(refresh_all_prices, 'cron', hour=2, minute=0)
        logger.info("Nightly price refresh job is ENABLED and scheduled.")
    else:
        logger.info("Nightly price refresh job is DISABLED.")

    if os.getenv("ENABLE_DAILY_SNAPSHOT", "false").lower() == "true":
        # Schedule to run every day at 3 AM
        scheduler.add_job(take_all_snapshots, 'cron', hour=3, minute=0)
        logger.info("Daily valuation snapshot job is ENABLED and scheduled.")
    else:
        logger.info("Daily valuation snapshot job is DISABLED.")

    if not scheduler.get_jobs():
        logger.warning("No jobs are scheduled. The worker will exit.")
    else:
        try:
            scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            pass
