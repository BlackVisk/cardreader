import requests
from PIL import Image
import imagehash
from io import BytesIO
import streamlit as st

def download_image(url):
    """Downloads an image from a URL and returns a PIL Image object."""
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return Image.open(BytesIO(response.content))
    except requests.exceptions.RequestException as e:
        st.warning(f"Could not download image from {url}: {e}")
        return None

def compute_hashes(image):
    """Computes dHash, aHash, and pHash for a given PIL Image."""
    if not image:
        return None

    try:
        return {
            "dhash": str(imagehash.dhash(image)),
            "ahash": str(imagehash.average_hash(image)),
            "phash": str(imagehash.phash(image)),
        }
    except Exception as e:
        st.warning(f"Could not compute hash for image: {e}")
        return None

def ocr_card_name(image: Image.Image):
    """
    Performs OCR on the top portion of a card image to extract the name.
    """
    if not image:
        return ""

    try:
        import pytesseract

        # Crop the top part of the image where the name is
        width, height = image.size
        # These are heuristics, may need tuning
        top_crop = image.crop((width * 0.08, height * 0.04, width * 0.7, height * 0.15))

        # Pre-process for better OCR
        gray_image = top_crop.convert('L')

        # Perform OCR
        custom_config = r'--oem 3 --psm 7'
        text = pytesseract.image_to_string(gray_image, config=custom_config)

        # Clean up text
        cleaned_text = text.strip().split('\n')[0]
        return cleaned_text
    except ImportError:
        st.error("pytesseract is not installed. OCR functionality is unavailable.")
        return ""
    except Exception as e:
        st.warning(f"OCR process failed: {e}")
        return ""

def get_grade_label(score):
    """Maps a 0-10 score to a grade label."""
    if score >= 9.5: return "Gem Mint"
    if score >= 9: return "Mint"
    if score >= 8: return "Near Mint"
    if score >= 7: return "Lightly Played"
    if score >= 6: return "Played"
    if score >= 4: return "Heavily Played"
    if score >= 2: return "Damaged"
    return "Poor"

def estimate_card_grade(image: Image.Image):
    """
    Estimates a card's grade based on centering, corners, and surface clarity.
    Returns a score (0-10) and a label. This is a rough heuristic.
    """
    if not image:
        return 0.0, "Unknown"

    try:
        import cv2
        import numpy as np

        cv_image = np.array(image.convert('RGB'))
        gray = cv2.cvtColor(cv_image, cv2.COLOR_RGB2GRAY)

        # 1. Photo Centering Score (as a proxy for capture quality)
        _, thresh = cv2.threshold(gray, 127, 255, cv2.THRESH_BINARY)
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours: return 1.0, "Poor"

        card_contour = max(contours, key=cv2.contourArea)
        x, y, w, h = cv2.boundingRect(card_contour)

        img_h, img_w = gray.shape
        card_center_x, card_center_y = x + w / 2, y + h / 2
        center_dev = max(abs(card_center_x - img_w / 2) / (img_w / 2), abs(card_center_y - img_h / 2) / (img_h / 2))
        centering_score = (1 - center_dev) * 10

        # 2. Surface Clarity (Laplacian variance)
        lap_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        clarity_score = min(10, (lap_var / 50))

        # 3. Corner Quality (heuristic)
        roi_size = int(min(w, h) * 0.1)
        corner_rois = [
            gray[y:y+roi_size, x:x+roi_size],
            gray[y:y+roi_size, x+w-roi_size:x+w],
            gray[y+h-roi_size:y+h, x:x+roi_size],
            gray[y+h-roi_size:y+h, x+w-roi_size:x+w]
        ]
        total_corners = 0
        for roi in corner_rois:
            if roi.size == 0: continue
            corners = cv2.goodFeaturesToTrack(roi, 10, 0.01, 10)
            if corners is not None:
                total_corners += len(corners)
        corner_score = min(10, (total_corners / 8) * 10)

        # Weighted average for final score
        final_score = (clarity_score * 0.6) + (corner_score * 0.3) + (centering_score * 0.1)
        final_score = max(0, min(10, final_score))

        return final_score, get_grade_label(final_score)

    except Exception as e:
        st.warning(f"Grade estimation failed: {e}")
        return 0.0, "Error"
