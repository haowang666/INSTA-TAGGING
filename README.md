# Instagram Tagging Extractor

A simple web tool to extract tagged user information from Instagram posts.

## Features
- **Single URL Extraction**: Extract tags from a single Instagram post.
- **Batch Processing**: Process multiple URLs at once (text input or file upload).
- **Export**: Download results as CSV.
- **Privacy Support**: Optional cookie input for accessing private/restricted content.

## Setup & Run

### Prerequisites
- Python 3.8+
- pip

### Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/YOUR_USERNAME/instagram-tagging.git
   cd instagram-tagging
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

### Running the App

Start the Streamlit server:
```bash
streamlit run app.py
```

The application will open in your default browser (usually at `http://localhost:8501`).

## Usage

1. **Single URL**: 
   - Paste an Instagram post URL (e.g., `https://www.instagram.com/p/SHORTCODE/`).
   - Click "Extract".
   - View tagged users and JSON data.

2. **Batch Processing**:
   - Go to the "Batch Processing" tab.
   - Enter multiple URLs (one per line) or upload a TXT/CSV file.
   - Click "Start Batch Extraction".
   - Download the results CSV.

## Deployment (Streamlit Cloud)

1. Push this repository to GitHub.
2. Log in to [Streamlit Cloud](https://streamlit.io/cloud).
3. Connect your GitHub account and select this repository.
4. Set the main file path to `app.py`.
5. Click **Deploy**!

## License
MIT
