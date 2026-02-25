# Instagram Tagging Extraction Tool Documentation

## Goal
- Input an Instagram post URL
- Extract tagged user information from the post
- Output structured results for storage or analysis

## Input and Output

### Input
- Post URL (Example)
  - https://www.instagram.com/p/DVLMUJGk5sx/?igsh=bXFiZzhiMXdycTZq

### Output
- JSON Structure (Example)
  - post_url
  - post_id (Shortcode or internal ID)
  - tagged_users (Array)
    - username
    - user_id
    - full_name
    - profile_pic_url

## Processing Flow
1. Normalize input URL, remove irrelevant query parameters, keep shortcode or unique identifier
2. Request post page HTML
3. Extract structured data embedded in HTML
4. Parse tagged users list
5. Output JSON

## Data Source and Parsing Strategy

### Primary Strategy (HTML Embedded Data)
- Instagram post pages usually contain structured JSON (like shared data or hydration data)
- Locate JSON segments containing media information from HTML
- Extract account information from the tagged users field in media

### Fallback Strategy (Optional)
- If page structure changes, switch to calling public GraphQL endpoints
- Must reuse query parameters and necessary fields from the page

## Network and Permission Requirements
- Public posts can be accessed directly
- Private posts require login Cookie
- Requests need to set common browser User-Agent

## Error Handling
- Invalid or non-existent URL: Return explicit error code and message
- Post deleted or invisible: Return access error
- Parsing failure: Return parsing failure and original fragment information (for debugging)

## Rate Limiting and Stability
- Limit single IP access frequency
- Exponential backoff retry for failed requests
- Alert and quick rollback mechanism for structure changes

## Compliance and Risk Control
- Respect platform terms of use
- Do not collect non-public data
- Do not store or output sensitive information

## Tool Form Suggestions

### CLI Form
- Input: URL
- Output: stdout JSON or write to file

### Web Interface
- Input: URL, Cookie
- Output: Visualized table and JSON display
- Start command: `streamlit run app.py`

### Optional Parameters (CLI)
- --cookie: Login state
- --timeout: Request timeout
- --output: Output file path

## Usage Instructions (Web Interface)

### Start Web Interface
```bash
streamlit run app.py
```
After starting, the browser will open automatically. Enter the post URL and click "Extract".

## Usage Instructions (CLI)

### Basic Usage
```bash
python3 ig_tagging.py 'https://www.instagram.com/p/DVLMUJGk5sx/' --pretty
```

### Output Example
```json
{
  "post_url": "https://www.instagram.com/p/DVLMUJGk5sx/",
  "shortcode": "DVLMUJGk5sx",
  "media_id": "3840217267985161009_1015071306",
  "media_pk": "3840217267985161009",
  "tagged_users": [
    {
      "user_id": "79007853849",
      "username": "shenhuafc_official",
      "full_name": "Shanghai Shenhua FC",
      "profile_pic_url": "..."
    }
  ],
  "tagged_user_count": 1,
  "elapsed_ms": 3181
}
```

## Verification Method
- Manually verify using public post URLs
- Compare tags displayed on the page UI with the output content
