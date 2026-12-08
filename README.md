# Quote Generator with History

A Flask + SQLite web application that fetches random quotes from an external API on the backend, displays the newest quote, and persists a deduplicated quote history across restarts.

## Features

- **Backend API Fetching**: Calls `https://dummyjson.com/quotes/random` from the Flask server using `requests` with a configurable timeout (never directly from the browser).
- **SQLite Persistence**: Stores each quote (`text`, `author`, `fetched_at`) in a local SQLite `history` table (`quotes.db`) so history survives server restarts.
- **Recent History View**: Displays the current quote and the last 10 quotes from the `history` table.
- **Duplicate Prevention**: Enforces uniqueness both in application logic and via a `UNIQUE` constraint on `text` so the same quote is never saved twice.
- **Graceful Error Handling**: Displays a friendly notice on API timeouts, HTTP errors, or invalid responses while keeping the page and saved history working.

## Screenshot

![Quote Generator with History](screenshot.png)

## Project Structure

```text
.
├── app.py                  # Flask application, API integration, and SQLite helpers
├── requirements.txt        # Python dependencies (Flask, requests)
├── screenshot.png          # Application screenshot
├── static/
│   └── style.css           # Page styling
├── templates/
│   └── index.html          # Main UI template
└── tests/
    └── test_app.py         # Unit tests
```

## Setup

1. Clone the repository and open the project directory:

   ```bash
   git clone <your-repo-url>
   cd "task 4"
   ```

2. Create and activate a virtual environment:

   **Windows (PowerShell):**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   **macOS / Linux:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

## Run Steps

1. Start the Flask server:

   ```bash
   python app.py
   ```

2. Open your browser and visit:

   `http://127.0.0.1:5000`

3. Click **Get New Quote** to fetch a random quote from the backend and save it to SQLite.

### Optional Environment Variables

- `QUOTES_API_URL` (default: `https://dummyjson.com/quotes/random`)
- `QUOTES_API_TIMEOUT` (default: `5.0` seconds)
- `QUOTES_DB_PATH` (default: `quotes.db` in the project root)

## Running Tests

```bash
python -m unittest discover -s tests -v
```
