# Pokémon Card Scanner & Inventory

This application is a webcam-based Pokémon card scanner with profiles, multi-source pricing, recognition via image hashing, CSV/Excel export, and Docker Compose support.

## Features

- Fast capture of card details via webcam or image upload.
- Lightweight grade estimate (heuristic only).
- Multi-source pricing: Pokémon TCG API, TCGplayer API, and eBay sold prices.
- Recognition that improves over time using a local image-hash index (dHash) built from official images.
- Profiles so multiple people can track separate inventories in one app.
- One-click CSV/Excel export of the active profile’s inventory.
- Easy local run and deployment via Docker Compose.

## Tech Stack

- Python 3.11
- Streamlit
- OpenCV + Pillow + pytesseract
- SQLite
- Requests
- pandas + xlsxwriter
- Docker / Docker Compose

## Getting Started

### Prerequisites

- Docker Engine
- A modern web browser with webcam access

### Running the Application

1.  **Create a `.env` file** from the example:
    ```bash
    cp .env.example .env
    ```

2.  **Add your API keys** to the `.env` file (optional but recommended for full functionality):
    ```
    TCGPLAYER_PUBLIC_KEY=your_tcgplayer_public_key
    TCGPLAYER_PRIVATE_KEY=your_tcgplayer_private_key
    EBAY_APP_ID=your_ebay_app_id
    ```

3.  **Build and run the application** using Docker Compose:
    ```bash
    docker compose up --build
    ```

4.  **Access the application** by opening your web browser to `http://localhost:8501`.

### Building the Reference Index

For the card recognition feature to work, you need to build a reference index of card images and their hashes.

1.  Open the application in your browser.
2.  In the sidebar, you will find a "Build Reference Index" section.
3.  Click the "Build reference index" button. This process may take a while.

## Development

To run the application locally without Docker:

1.  **Install system dependencies**:
    - Tesseract OCR

2.  **Create a virtual environment**:
    ```bash
    python3 -m venv env
    source env/bin/activate
    ```

3.  **Install Python packages**:
    ```bash
    pip install -r requirements.txt
    ```

4.  **Run the Streamlit app**:
    ```bash
    streamlit run app.py
    ```

## Notes on Remote Hosting

If you host this application on a remote server, you must serve it over **HTTPS** for the browser to grant camera permissions. A reverse proxy like Nginx or Caddy with Let's Encrypt is recommended.
