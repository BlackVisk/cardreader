import streamlit as st
import os
import json
import datetime
import pandas as pd
from io import BytesIO
import imagehash
from PIL import Image

from database import init_db, SessionLocal, Profile, CardIndex, Inventory, ValuationSnapshot

# Initialize the database
init_db()

st.set_page_config(layout="wide")

st.title("Pokémon Card Scanner & Inventory")

# --- DATABASE SESSION ---
db = SessionLocal()

# --- SIDEBAR ---
st.sidebar.title("Controls & Settings")

# Profile Management
st.sidebar.header("Profiles")

def get_profile_names():
    return [profile.name for profile in db.query(Profile).all()]

profile_names = get_profile_names()
if not profile_names:
    st.sidebar.warning("No profiles found. Please create one.")

# Initialize active_profile in session state if it's not there
if 'active_profile' not in st.session_state:
    st.session_state.active_profile = None

def set_active_profile(profile_name):
    profile = db.query(Profile).filter(Profile.name == profile_name).first()
    st.session_state.active_profile = profile

# Find index of current profile to set default for selectbox
try:
    current_profile_name = st.session_state.active_profile.name if st.session_state.active_profile else profile_names[0]
    profile_index = profile_names.index(current_profile_name)
except (ValueError, IndexError):
    profile_index = 0


selected_profile_name = st.sidebar.selectbox(
    "Active Profile",
    profile_names,
    index=profile_index,
    on_change=lambda: set_active_profile(st.session_state.profile_select),
    key="profile_select"
)

# Set initial active profile
if selected_profile_name and not st.session_state.active_profile:
    set_active_profile(selected_profile_name)


with st.sidebar.expander("New Profile"):
    with st.form("new_profile_form"):
        new_profile_name = st.text_input("Profile Name")
        submitted = st.form_submit_button("Create Profile")
        if submitted and new_profile_name:
            if new_profile_name not in profile_names:
                new_profile = Profile(name=new_profile_name)
                db.add(new_profile)
                db.commit()
                st.success(f"Profile '{new_profile_name}' created!")
                # Manually update profile_names and set the new profile as active
                profile_names.append(new_profile_name)
                set_active_profile(new_profile_name)
                st.experimental_rerun() # Rerun to update the selectbox
            else:
                st.error("Profile name already exists.")

if st.session_state.active_profile:
    st.sidebar.success(f"Active Profile: **{st.session_state.active_profile.name}**")
else:
    st.sidebar.error("No active profile selected.")

st.sidebar.divider()

# --- API KEY MANAGEMENT ---
st.sidebar.header("API Keys")
with st.sidebar.expander("Enter API Keys", expanded=False):
    st.session_state.pokemon_tcg_api_key = st.text_input("Pokémon TCG API Key", value=st.session_state.get("pokemon_tcg_api_key", ""), type="password", key="ptcg_api_key_input")
    st.session_state.tcgplayer_public_key = st.text_input("TCGplayer Public Key", value=st.session_state.get("tcgplayer_public_key", ""), type="password", key="tcg_pk_input")
    st.session_state.tcgplayer_private_key = st.text_input("TCGplayer Private Key", value=st.session_state.get("tcgplayer_private_key", ""), type="password", key="tcg_sk_input")
    st.session_state.ebay_app_id = st.text_input("eBay App ID", value=st.session_state.get("ebay_app_id", ""), type="password", key="ebay_app_id_input")

st.sidebar.divider()

# --- PRICING CONTROLS ---
st.sidebar.header("Pricing Settings")
st.session_state.valuation_mode = st.sidebar.selectbox(
    "Valuation Mode",
    ("Low", "Mid", "High"),
    index=1 # Default to Mid
)


# --- CARD INDEX BUILDER ---
st.sidebar.header("Reference Data")

def upsert_card_to_index(card_data):
    """Upserts a single card's data into the card_index table."""
    from database import CardIndex # Import here to avoid circular import issues

    card_id = card_data.get("card_id")
    if not card_id:
        return

    existing_card = db.query(CardIndex).filter(CardIndex.card_id == card_id).first()

    if existing_card:
        # Update existing card
        existing_card.name = card_data.get("name")
        existing_card.number = card_data.get("number")
        existing_card.set_id = card_data.get("set_id")
        existing_card.set_name = card_data.get("set_name")
        existing_card.image_url = card_data.get("image_url")
        existing_card.image_hash = card_data.get("image_hash")
        existing_card.ahash = card_data.get("ahash")
        existing_card.phash = card_data.get("phash")
    else:
        # Insert new card
        new_card = CardIndex(**card_data)
        db.add(new_card)

with st.sidebar.expander("Build Card Index"):
    st.info("Build a local reference index of cards for faster recognition. This can take a long time.")

    build_query = st.text_input("Filter query (e.g., 'set.id:sv1')", help="Uses Pokémon TCG API query syntax.")

    if st.button("Build Reference Index"):
        from pokemon_tcg_api import get_cards
        from image_processing import download_image, compute_hashes
        import time

        st.toast("Starting card index build...")
        progress_bar = st.progress(0, text="Starting...")

        page = 1
        total_cards_processed = 0

        while True:
            api_key = st.session_state.get("pokemon_tcg_api_key")
            response = get_cards(page=page, query=build_query if build_query else None, api_key=api_key)

            if not response or not response.get("data"):
                break

            cards = response.get("data", [])
            total_pages = response.get("totalCount", 0) / response.get("pageSize", 250)

            for i, card in enumerate(cards):
                card_id = card.get("id")
                card_name = card.get("name")

                status_text = f"Page {page}/{int(total_pages) + 1} | Processing: {card_name} ({card_id})"
                progress_bar.progress((i + 1) / len(cards), text=status_text)

                image_url = card.get("images", {}).get("small")
                if not image_url:
                    continue

                img = download_image(image_url)
                if not img:
                    continue

                hashes = compute_hashes(img)
                if not hashes:
                    continue

                card_to_upsert = {
                    "card_id": card_id,
                    "name": card_name,
                    "number": card.get("number"),
                    "set_id": card.get("set", {}).get("id"),
                    "set_name": card.get("set", {}).get("name"),
                    "image_url": image_url,
                    "image_hash": hashes["dhash"],
                    "ahash": hashes["ahash"],
                    "phash": hashes["phash"],
                }
                upsert_card_to_index(card_to_upsert)

            db.commit()
            total_cards_processed += len(cards)
            page += 1
            time.sleep(0.5) # Throttle requests

        progress_bar.progress(1.0, text=f"Index build complete! Processed {total_cards_processed} cards.")
        st.toast("Card index build finished successfully!", icon="🎉")


# --- SESSION STATE INITIALIZATION ---
if 'captured_image' not in st.session_state:
    st.session_state.captured_image = None
if 'recognized_card' not in st.session_state:
    st.session_state.recognized_card = None
if 'lookup_result' not in st.session_state:
    st.session_state.lookup_result = None

# --- RECOGNITION HELPERS ---
from image_processing import compute_hashes

def hamming_distance(hash1_str, hash2_str):
    """Calculates the Hamming distance between two hash strings."""
    return imagehash.hex_to_hash(hash1_str) - imagehash.hex_to_hash(hash2_str)

def find_best_match_by_hash(captured_hashes, threshold=10):
    """Finds the best match in the card_index by hash similarity."""
    all_cards = db.query(CardIndex).filter(CardIndex.image_hash != None).all()
    if not all_cards:
        st.warning("Card index is empty. Please build it from the sidebar.", icon="⚠️")
        return None, float('inf')

    best_match = None
    min_dist = float('inf')

    for card in all_cards:
        # Compare dhash first, as it's generally robust
        dist = hamming_distance(captured_hashes['dhash'], card.image_hash)
        if dist < min_dist:
            min_dist = dist
            best_match = card

    if min_dist <= threshold:
        return best_match, min_dist
    return None, min_dist


# --- MAIN LAYOUT ---
col1, col2 = st.columns(2)

with col1:
    st.header("1. Capture or Upload Card")

    # Image input
    img_file_buffer = st.camera_input("Capture with Webcam", key="camera")
    if not img_file_buffer:
        img_file_buffer = st.file_uploader("Or Upload an Image", type=["jpg", "png", "jpeg"])

    if img_file_buffer:
        st.session_state.captured_image = Image.open(img_file_buffer)
        st.image(st.session_state.captured_image, caption="Captured Image", use_column_width=True)

        st.header("2. Recognize & Lookup")
        if st.button("Recognize Card", use_container_width=True):
            with st.spinner("Recognizing card..."):
                hashes = compute_hashes(st.session_state.captured_image)
                if hashes:
                    st.write("Computed Hashes:", hashes)
                    match, dist = find_best_match_by_hash(hashes)
                    if match:
                        st.success(f"Found potential match: **{match.name}** (Set: {match.set_name})")
                        st.info(f"Hash distance: {dist} (lower is better)")
                        st.session_state.recognized_card = match
                    else:
                        st.warning("No confident match found via image hash. Trying OCR as a fallback...", icon="🤖")
                        from image_processing import ocr_card_name

                        ocr_name = ocr_card_name(st.session_state.captured_image)
                        if ocr_name:
                            st.info(f"OCR suggests card name: **{ocr_name}**")
                            # Create a temporary 'recognized_card' object to pre-fill the form
                            # This is a mock object, not a real DB record
                            st.session_state.recognized_card = {"name": ocr_name, "number": "", "set_name": ""}
                        else:
                            st.error("OCR failed to detect a card name.")
                            st.session_state.recognized_card = None
                else:
                    st.error("Could not compute hashes for the image.")

        # Display recognized card info and lookup form
        if st.session_state.recognized_card:
            card = st.session_state.recognized_card
            name = card.name if hasattr(card, 'name') else card.get('name', '')
            number = card.number if hasattr(card, 'number') else card.get('number', '')
            set_name = card.set_name if hasattr(card, 'set_name') else card.get('set_name', '')

            st.text_input("Card Name", value=name, key="lookup_name")
            st.text_input("Card Number", value=number, key="lookup_number")
            st.text_input("Set Name", value=set_name, key="lookup_set")
        else:
            st.text_input("Card Name", key="lookup_name")
            st.text_input("Card Number", key="lookup_number")
            st.text_input("Set Name", key="lookup_set")

        if st.button("Lookup Card Details", use_container_width=True):
            from pokemon_tcg_api import get_cards # Local import for clarity

            query_parts = []
            if st.session_state.lookup_name:
                query_parts.append(f'name:"{st.session_state.lookup_name}"')
            if st.session_state.lookup_number:
                query_parts.append(f'number:"{st.session_state.lookup_number}"')
            if st.session_state.lookup_set:
                query_parts.append(f'set.name:"{st.session_state.lookup_set}"')

            if query_parts:
                query = " ".join(query_parts)
                with st.spinner(f"Searching for card with query: `{query}`"):
                    api_key = st.session_state.get("pokemon_tcg_api_key")
                    response = get_cards(page=1, query=query, api_key=api_key)
                    if response and response.get("data"):
                        st.session_state.lookup_result = response["data"][0]
                        st.success("Found card!")
                    else:
                        st.session_state.lookup_result = None
                        st.error("Could not find a card matching the criteria.")
            else:
                st.warning("Please provide some search criteria.")

        # Display lookup result
        if st.session_state.lookup_result:
            st.divider()
            card_data = st.session_state.lookup_result
            st.subheader(card_data.get("name"))
            st.write(f"**Set:** {card_data.get('set', {}).get('name')}")
            st.write(f"**Number:** {card_data.get('number')} / {card_data.get('set', {}).get('printedTotal')}")
            st.write(f"**Rarity:** {card_data.get('rarity')}")

            if card_data.get("images", {}).get("large"):
                st.image(card_data["images"]["large"], caption="Reference Image")

            st.divider()
            # --- HEURISTIC GRADING ---
            st.header("3. Estimate Grade (Heuristic)")

# --- SESSION STATE INITIALIZATION (continued) ---
            if 'estimated_grade' not in st.session_state:
                st.session_state.estimated_grade = {"score": 0.0, "label": "Unknown"}
if 'pricing_results' not in st.session_state:
    st.session_state.pricing_results = {}
if 'aggregated_prices' not in st.session_state:
    st.session_state.aggregated_prices = {}

            if st.button("Estimate Grade", use_container_width=True):
                if st.session_state.captured_image:
                    from image_processing import estimate_card_grade
                    with st.spinner("Analyzing image for grading..."):
                        score, label = estimate_card_grade(st.session_state.captured_image)
                        st.session_state.estimated_grade = {"score": score, "label": label}
                else:
                    st.warning("Please capture an image first.")

            # Display and allow manual adjustment
            if st.session_state.estimated_grade["label"] != "Unknown":
                col_grade1, col_grade2 = st.columns(2)
                with col_grade1:
                    st.metric("Heuristic Grade", st.session_state.estimated_grade["label"])
                with col_grade2:
                    st.metric("Score", f"{st.session_state.estimated_grade['score']:.2f} / 10")

                # Manual override slider
                manual_score = st.slider(
                    "Manually Adjust Score",
                    min_value=0.0, max_value=10.0,
                    value=float(st.session_state.estimated_grade['score']),
                    step=0.25,
                    key="grade_slider"
                )

                from image_processing import get_grade_label

                # Update state if slider is moved
                if manual_score != st.session_state.estimated_grade["score"]:
                    st.session_state.estimated_grade["score"] = manual_score
                    st.session_state.estimated_grade["label"] = get_grade_label(manual_score)
                    st.experimental_rerun()

            st.divider()
            # --- PRICING ENGINE ---
            st.header("4. Get Pricing")

            from pricing import run_pricing_engine

            if st.button("Get Live Prices", use_container_width=True):
                with st.spinner("Fetching prices from all sources..."):
                    api_keys = {
                        "tcgplayer_public": st.session_state.get("tcgplayer_public_key"),
                        "tcgplayer_private": st.session_state.get("tcgplayer_private_key"),
                        "ebay_app_id": st.session_state.get("ebay_app_id"),
                    }
                    raw_results, aggregated = run_pricing_engine(st.session_state.lookup_result, api_keys)
                    st.session_state.pricing_results = raw_results
                    st.session_state.aggregated_prices = aggregated

            if st.session_state.aggregated_prices:
                prices = st.session_state.aggregated_prices
                price_col1, price_col2, price_col3 = st.columns(3)
                price_col1.metric("Low Price", f"${prices.get('low', 0):.2f}")
                price_col2.metric("Mid Price", f"${prices.get('mid', 0):.2f}")
                price_col3.metric("High Price", f"${prices.get('high', 0):.2f}")
                st.caption(f"Based on {prices.get('count', 0)} price points.")

            if st.session_state.pricing_results:
                with st.expander("Show Price Source Breakdown"):
                    st.json(st.session_state.pricing_results)


            # --- SAVE TO INVENTORY ---
            st.divider()
            st.header("5. Save to Inventory")

            def save_inventory_item():
                """Gathers all data from session state and saves it as an inventory item."""
                if not st.session_state.active_profile:
                    st.error("Cannot save: No active profile selected.")
                    return
                if not st.session_state.lookup_result:
                    st.error("Cannot save: No card has been looked up.")
                    return

                card_data = st.session_state.lookup_result
                grade_data = st.session_state.estimated_grade
                price_data = st.session_state.aggregated_prices

                # Check for existing card to update quantity
                existing_item = db.query(Inventory).filter(
                    Inventory.profile_id == st.session_state.active_profile.id,
                    Inventory.card_api_id == card_data.get("id")
                ).first()

                if existing_item:
                    existing_item.quantity += st.session_state.quantity
                    st.toast(f"Updated quantity for '{existing_item.name}' to {existing_item.quantity}", icon="🔄")
                else:
                    new_item = Inventory(
                        profile_id=st.session_state.active_profile.id,
                        name=card_data.get("name"),
                        number=card_data.get("number"),
                        set_name=card_data.get("set", {}).get("name"),
                        rarity=card_data.get("rarity"),
                        quantity=st.session_state.quantity,
                        estimated_grade=grade_data.get("label"),
                        grade_score=grade_data.get("score"),
                        price_low=price_data.get("low"),
                        price_mid=price_data.get("mid"),
                        price_high=price_data.get("high"),
                        price_last_checked=datetime.datetime.utcnow().isoformat() if price_data else None,
                        card_api_id=card_data.get("id"),
                        ref_image_url=card_data.get("images", {}).get("small"),
                        raw_price_payload=json.dumps(st.session_state.pricing_results)
                    )
                    db.add(new_item)
                    st.toast(f"Added '{new_item.name}' to inventory!", icon="✅")

                # Save image if it exists
                if st.session_state.captured_image:
                    # We need to commit to get the ID for new items
                    if not existing_item:
                        db.commit()
                        db.refresh(new_item)
                        item_for_image = new_item
                    else:
                        item_for_image = existing_item

                    timestamp = datetime.datetime.utcnow().strftime("%Y%m%d%H%M%S")
                    filename = f"capture_{item_for_image.id}_{timestamp}.png"
                    filepath = os.path.join("captures", filename)
                    st.session_state.captured_image.save(filepath)
                    item_for_image.image_path = filepath

                db.commit()

            st.number_input("Quantity to Add", min_value=1, value=1, key="quantity")

            if st.button("Save to Active Profile", use_container_width=True, type="primary"):
                save_inventory_item()


with col2:
    st.header("Inventory")
    if st.session_state.active_profile:
        st.write(f"Displaying inventory for profile: **{st.session_state.active_profile.name}**")

        inventory_data = db.query(Inventory).filter(Inventory.profile_id == st.session_state.active_profile.id).all()

        if inventory_data:
            df = pd.DataFrame([item.__dict__ for item in inventory_data])
            # Drop SQLAlchemy internal state column
            df = df.drop(columns=['_sa_instance_state'])

            # Select and reorder columns for display
            display_cols = [
                "name", "set_name", "number", "quantity", "estimated_grade",
                f"price_{st.session_state.valuation_mode.lower()}"
            ]
            # Make sure price column exists
            if f"price_{st.session_state.valuation_mode.lower()}" not in df.columns:
                 df[f"price_{st.session_state.valuation_mode.lower()}"] = 0.0

            df_display = df[display_cols].rename(columns={
                "name": "Name", "set_name": "Set", "number": "Number",
                "quantity": "Qty", "estimated_grade": "Grade",
                f"price_{st.session_state.valuation_mode.lower()}": f"{st.session_state.valuation_mode} Price"
            })

            st.dataframe(df_display, use_container_width=True)

            # --- Export Buttons ---
            @st.cache_data
            def convert_df_to_csv(df_to_convert):
                return df_to_convert.to_csv(index=False).encode('utf-8')

            @st.cache_data
            def convert_df_to_excel(df_to_convert):
                from io import BytesIO
                output = BytesIO()
                with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                    df_to_convert.to_excel(writer, index=False, sheet_name='Inventory')
                return output.getvalue()

            csv_data = convert_df_to_csv(df)
            excel_data = convert_df_to_excel(df)

            exp_col1, exp_col2 = st.columns(2)
            with exp_col1:
                st.download_button(
                    label="📥 Export to CSV",
                    data=csv_data,
                    file_name=f"inventory_{st.session_state.active_profile.name}.csv",
                    mime="text/csv",
                    use_container_width=True
                )
            with exp_col2:
                st.download_button(
                    label="📥 Export to Excel",
                    data=excel_data,
                    file_name=f"inventory_{st.session_state.active_profile.name}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True
                )

            st.divider()
            # --- VALUATION TOTALS AND SNAPSHOTS ---
            st.header("Valuation")

            # Calculate and display total value
            price_col_name = f"price_{st.session_state.valuation_mode.lower()}"
            if price_col_name in df.columns:
                df['total_value'] = df[price_col_name].fillna(0) * df['quantity']
                total_inventory_value = df['total_value'].sum()
            else:
                total_inventory_value = 0.0

            st.metric(
                f"Total Inventory Value ({st.session_state.valuation_mode})",
                f"${total_inventory_value:,.2f}"
            )

            with st.expander("Create & View Valuation Snapshots"):
                def create_valuation_snapshot(notes=""):
                    inventory_items = db.query(Inventory).filter(Inventory.profile_id == st.session_state.active_profile.id).all()
                    if not inventory_items:
                        st.warning("Cannot create snapshot of empty inventory.")
                        return

                    total_low = sum(item.price_low * item.quantity for item in inventory_items if item.price_low)
                    total_mid = sum(item.price_mid * item.quantity for item in inventory_items if item.price_mid)
                    total_high = sum(item.price_high * item.quantity for item in inventory_items if item.price_high)

                    new_snapshot = ValuationSnapshot(
                        profile_id=st.session_state.active_profile.id,
                        total_low=total_low, total_mid=total_mid, total_high=total_high,
                        notes=notes
                    )
                    db.add(new_snapshot)
                    db.commit()
                    st.success("Valuation snapshot created!")

                snapshot_notes = st.text_input("Notes for this snapshot (optional)")
                if st.button("Snapshot Now", use_container_width=True):
                    create_valuation_snapshot(snapshot_notes)

                # Display snapshot history
                snapshots = db.query(ValuationSnapshot).filter(ValuationSnapshot.profile_id == st.session_state.active_profile.id).order_by(ValuationSnapshot.taken_at.asc()).all()
                if snapshots:
                    snapshot_df = pd.DataFrame([s.__dict__ for s in snapshots])
                    snapshot_df['taken_at'] = pd.to_datetime(snapshot_df['taken_at'])
                    snapshot_df = snapshot_df.set_index('taken_at')
                    chart_data = snapshot_df[['total_low', 'total_mid', 'total_high']]
                    st.line_chart(chart_data)
                else:
                    st.info("No valuation snapshots have been created yet.")

        else:
            st.info("This profile's inventory is empty. Add a card to get started!")

    else:
        st.warning("Select a profile to view inventory.")
