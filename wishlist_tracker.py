import asyncio
import json
import os
import sys
import re
import yaml
import urllib.request
import urllib.parse
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

from playwright.async_api import async_playwright
from playwright_stealth import Stealth
from bs4 import BeautifulSoup
from dateutil import parser
from jinja2 import Template

# Constants
DATA_DIR = os.environ.get("WISHLIST_DATA_DIR", ".")
WISHLIST_JSON = os.path.join(DATA_DIR, "wishlist.json")
WISHLIST_HTML = os.path.join(DATA_DIR, "index.html")
CONFIG_YAML = os.path.join(DATA_DIR, "config.yaml")

# CSS for the HTML template
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Amazon Wishlist Tracker</title>
    <style>
        :root {
            --bg-color: #f3f3f3;
            --container-bg: #ffffff;
            --text-color: #333;
            --header-bg: #232f3e;
            --header-text: #ffffff;
            --card-bg: #ffffff;
            --card-shadow: rgba(0,0,0,0.1);
            --title-color: #0066c0;
            --price-color: #B12704;
            --release-color: #555;
            --border-color: #eee;
            --released-color: #067D62;
            --btn-bg: #e47911;
            --btn-hover: #d46901;
        }

        [data-theme="dark"] {
            --bg-color: #1a1a1a;
            --container-bg: #2d2d2d;
            --text-color: #e0e0e0;
            --header-bg: #111;
            --header-text: #f3f3f3;
            --card-bg: #333;
            --card-shadow: rgba(0,0,0,0.3);
            --title-color: #6fb3ff;
            --price-color: #ff8c69;
            --release-color: #bbb;
            --border-color: #444;
            --released-color: #4ade80;
        }

        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; background-color: var(--bg-color); color: var(--text-color); margin: 0; padding: 20px; transition: background-color 0.3s, color 0.3s; }
        .container { max-width: 1200px; margin: 0 auto; }
        header { background: var(--header-bg); color: var(--header-text); padding: 20px; border-radius: 8px; margin-bottom: 20px; text-align: center; position: relative; }
        
        .header-btns { position: absolute; top: 20px; right: 20px; display: flex; gap: 10px; }
        .btn { background: var(--btn-bg); border: none; color: white; padding: 8px 12px; border-radius: 4px; cursor: pointer; font-size: 14px; transition: all 0.2s; }
        .btn:hover { background: var(--btn-hover); }
        .btn:disabled { background: #ccc; cursor: not-allowed; }
        .btn-outline { background: transparent; border: 1px solid var(--header-text); color: var(--header-text); border-radius: 20px; }
        .btn-outline:hover { background: rgba(255,255,255,0.1); }

        .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 20px; }
        .card { background: var(--card-bg); border-radius: 8px; box-shadow: 0 2px 5px var(--card-shadow); padding: 15px; display: flex; flex-direction: column; position: relative; transition: transform 0.2s, background-color 0.3s; }
        .card:hover { transform: translateY(-5px); }
        .badge-new { position: absolute; top: 10px; right: 10px; background: #e47911; color: white; padding: 5px 10px; border-radius: 20px; font-size: 12px; font-weight: bold; z-index: 10; }
        .item-image { width: 100%; height: 200px; object-fit: contain; margin-bottom: 10px; background: white; border-radius: 4px; }
        .item-title { font-size: 16px; font-weight: bold; margin-bottom: 10px; color: var(--title-color); text-decoration: none; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; height: 40px; }
        .item-price { font-size: 18px; color: var(--price-color); font-weight: bold; margin-bottom: 5px; }
        .release-date { font-size: 14px; color: var(--release-color); font-style: italic; margin-top: auto; padding-top: 10px; border-top: 1px solid var(--border-color); }
        .released { color: var(--released-color); font-weight: bold; }
        .summary { background: var(--container-bg); padding: 15px; border-radius: 8px; margin-bottom: 20px; box-shadow: 0 2px 5px var(--card-shadow); display: flex; justify-content: space-between; align-items: flex-start; }
        .summary h3 { margin-top: 0; }
        .additions { color: var(--released-color); }
        .removals { color: var(--price-color); }
        .action-btns { display: flex; gap: 10px; }

        /* Modal Styles */
        .modal { display: none; position: fixed; z-index: 100; left: 0; top: 0; width: 100%; height: 100%; background: rgba(0,0,0,0.5); }
        .modal-content { background: var(--container-bg); margin: 5% auto; padding: 20px; border-radius: 8px; width: 500px; box-shadow: 0 4px 10px rgba(0,0,0,0.3); }
        .modal-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px; }
        .modal-header h2 { margin: 0; }
        .close { cursor: pointer; font-size: 24px; }
        .form-group { margin-bottom: 15px; }
        .form-group label { display: block; margin-bottom: 5px; font-weight: bold; }
        .form-group input { width: 100%; padding: 8px; border: 1px solid var(--border-color); border-radius: 4px; background: var(--bg-color); color: var(--text-color); box-sizing: border-box; }
        .modal-footer { text-align: right; }
        .section-title { border-bottom: 1px solid var(--border-color); margin: 20px 0 10px; padding-bottom: 5px; color: var(--title-color); }

        #toast { visibility: hidden; min-width: 250px; background-color: #333; color: #fff; text-align: center; border-radius: 2px; padding: 16px; position: fixed; z-index: 200; left: 50%; bottom: 30px; transform: translateX(-50%); }
        #toast.show { visibility: visible; animation: fadein 0.5s, fadeout 0.5s 2.5s; }
        @keyframes fadein { from {bottom: 0; opacity: 0;} to {bottom: 30px; opacity: 1;} }
        @keyframes fadeout { from {bottom: 30px; opacity: 1;} to {bottom: 0; opacity: 0;} }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div class="header-btns">
                <button class="btn btn-outline" id="theme-toggle">🌓 Theme</button>
                <button class="btn btn-outline" id="config-btn">⚙️ Config</button>
            </div>
            <h1>Amazon Wishlist Tracker</h1>
            <p>Last Updated: {{ last_updated }}</p>
        </header>

        <div class="summary">
            <div>
                <h3>Status Summary</h3>
                {% if changes.added or changes.removed %}
                    {% if changes.added %}
                    <p class="additions"><strong>+ New Additions:</strong> {{ changes.added|length }} items</p>
                    {% endif %}
                    {% if changes.removed %}
                    <p class="removals"><strong>- Removed:</strong> {{ changes.removed|length }} items</p>
                    {% endif %}
                {% else %}
                    <p>No changes since last run.</p>
                {% endif %}
            </div>
            <div class="action-btns">
                <button class="btn" id="update-btn">🔄 Update Now</button>
                <button class="btn" id="pushover-btn">📱 Notify Released Books</button>
            </div>
        </div>

        <div class="grid">
            {% for item in items %}
            <div class="card">
                {% if item.id in changes.added_ids %}
                <div class="badge-new">NEW</div>
                {% endif %}
                <img src="{{ item.image_url }}" alt="{{ item.title }}" class="item-image">
                <a href="{{ item.product_url }}" target="_blank" class="item-title">{{ item.title }}</a>
                <div class="item-price">{{ item.price }}</div>
                <div class="release-date">
                    {% if item.is_released %}
                    <span class="released">Released</span>
                    {% else %}
                    Releases: {{ item.release_date }}
                    {% endif %}
                </div>
            </div>
            {% endfor %}
        </div>
    </div>

    <!-- Config Modal -->
    <div id="config-modal" class="modal">
        <div class="modal-content">
            <div class="modal-header">
                <h2>Settings</h2>
                <span class="close" id="close-modal">&times;</span>
            </div>
            <div class="section-title">Main Settings</div>
            <div class="form-group">
                <label for="wishlist-url">Amazon Wishlist URL</label>
                <input type="text" id="wishlist-url" placeholder="Paste your Amazon Wishlist URL here">
            </div>

            <div class="section-title">Pushover Settings</div>
            <div class="form-group">
                <label for="pushover-user-key">User Key</label>
                <input type="password" id="pushover-user-key" placeholder="Enter User Key">
            </div>
            <div class="form-group">
                <label for="pushover-token">API Token</label>
                <input type="password" id="pushover-token" placeholder="Enter API Token">
            </div>
            <div class="modal-footer">
                <button class="btn" id="save-config">Save Configuration</button>
            </div>
        </div>
    </div>

    <div id="toast"></div>

    <script>
        const toggle = document.getElementById('theme-toggle');
        const modal = document.getElementById('config-modal');
        const configBtn = document.getElementById('config-btn');
        const closeModal = document.getElementById('close-modal');
        const saveConfigBtn = document.getElementById('save-config');
        const pushoverBtn = document.getElementById('pushover-btn');
        const updateBtn = document.getElementById('update-btn');
        const toast = document.getElementById('toast');

        function showToast(msg) {
            toast.textContent = msg;
            toast.className = "show";
            setTimeout(() => { toast.className = toast.className.replace("show", ""); }, 3000);
        }

        async function initTheme() {
            try {
                const resp = await fetch('/api/config');
                if (resp.ok) {
                    const config = await resp.json();
                    const theme = (config.main && config.main.theme) || localStorage.getItem('theme') || 'light';
                    if (theme === 'dark') {
                        document.documentElement.setAttribute('data-theme', 'dark');
                    }
                }
            } catch (e) {
                if (localStorage.getItem('theme') === 'dark') {
                    document.documentElement.setAttribute('data-theme', 'dark');
                }
            }
        }
        initTheme();

        toggle.addEventListener('click', async () => {
            let theme = document.documentElement.getAttribute('data-theme');
            let newTheme = (theme === 'dark') ? 'light' : 'dark';
            
            document.documentElement.setAttribute('data-theme', newTheme);
            localStorage.setItem('theme', newTheme);
            
            // Persist theme to config.yaml
            try {
                await fetch('/api/config', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ main: { theme: newTheme } })
                });
            } catch (e) {}
        });

        configBtn.onclick = async () => {
            modal.style.display = "block";
            try {
                const resp = await fetch('/api/config');
                if (resp.ok) {
                    const config = await resp.json();
                    if (config.main) {
                        document.getElementById('wishlist-url').value = config.main.wishlist_url || '';
                    }
                    if (config.pushover) {
                        document.getElementById('pushover-user-key').value = config.pushover.user_key || '';
                        document.getElementById('pushover-token').value = config.pushover.token || '';
                    }
                }
            } catch (e) {
                console.error("Failed to fetch config", e);
            }
        }

        closeModal.onclick = () => { modal.style.display = "none"; }
        window.onclick = (event) => { if (event.target == modal) modal.style.display = "none"; }

        saveConfigBtn.onclick = async () => {
            const wishlistUrl = document.getElementById('wishlist-url').value;
            const userKey = document.getElementById('pushover-user-key').value;
            const token = document.getElementById('pushover-token').value;
            
            try {
                const resp = await fetch('/api/config', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        main: { wishlist_url: wishlistUrl },
                        pushover: { user_key: userKey, token: token }
                    })
                });
                if (resp.ok) {
                    showToast("Configuration saved!");
                    modal.style.display = "none";
                } else {
                    showToast("Error saving configuration.");
                }
            } catch (e) {
                showToast("Server not reachable.");
            }
        };

        pushoverBtn.onclick = async () => {
            pushoverBtn.disabled = true;
            pushoverBtn.textContent = "Sending...";
            try {
                const resp = await fetch('/api/notify-released', { method: 'POST' });
                if (resp.ok) {
                    showToast("Notification sent!");
                } else {
                    const data = await resp.json();
                    showToast("Error: " + (data.error || "Unknown error"));
                }
            } catch (e) {
                showToast("Server not reachable.");
            } finally {
                pushoverBtn.disabled = false;
                pushoverBtn.textContent = "📱 Notify Released Books";
            }
        };

        updateBtn.onclick = async () => {
            updateBtn.disabled = true;
            updateBtn.textContent = "🔄 Updating...";
            try {
                const resp = await fetch('/api/update', { method: 'POST' });
                if (resp.ok) {
                    showToast("Update complete! Reloading...");
                    setTimeout(() => location.reload(), 1500);
                } else {
                    const data = await resp.json();
                    showToast("Update Error: " + (data.error || "Unknown error"));
                    updateBtn.disabled = false;
                    updateBtn.textContent = "🔄 Update Now";
                }
            } catch (e) {
                showToast("Server error during update.");
                updateBtn.disabled = false;
                updateBtn.textContent = "🔄 Update Now";
            }
        };
    </script>
</body>
</html>
"""

# Config management
def load_config() -> Dict:
    if os.path.exists(CONFIG_YAML):
        with open(CONFIG_YAML, 'r') as f:
            return yaml.safe_load(f) or {}
    return {}

def save_config(config: Dict):
    existing = load_config()
    for section, values in config.items():
        if section not in existing:
            existing[section] = {}
        existing[section].update(values)
    with open(CONFIG_YAML, 'w') as f:
        yaml.safe_dump(existing, f)

# Pushover Logic
def send_pushover_notification(message: str, title: str = "Wishlist Update"):
    config = load_config()
    pushover = config.get("pushover", {})
    user_key = pushover.get("user_key")
    token = pushover.get("token")

    if not user_key or not token:
        raise ValueError("Pushover User Key or Token not configured.")

    url = "https://api.pushover.net/1/messages.json"
    data = urllib.parse.urlencode({
        "token": token,
        "user": user_key,
        "message": message,
        "title": title
    }).encode("utf-8")

    req = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(req) as response:
        return response.read()

# Server for handling UI requests
class WishlistHTTPHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            if os.path.exists(WISHLIST_HTML):
                with open(WISHLIST_HTML, 'rb') as f:
                    self.wfile.write(f.read())
            else:
                self.wfile.write(b"index.html not found. Run the tracker first.")
        elif self.path == '/api/config':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            config = load_config()
            self.wfile.write(json.dumps(config).encode())
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        content_length = int(self.headers.get('Content-Length', 0))
        post_data = self.rfile.read(content_length) if content_length > 0 else b''
        
        if self.path == '/api/config':
            try:
                config_data = json.loads(post_data)
                save_config(config_data)
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"status": "success"}).encode())
            except Exception as e:
                self.send_response(500)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode())
        
        elif self.path == '/api/notify-released':
            try:
                state = load_state()
                released_items = [i for i in state.get('items', []) if i.get('is_released')]
                if not released_items:
                    self.send_response(400)
                    self.send_header('Content-type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": "No released items found."}).encode())
                    return

                msg = "Released Books:\n" + "\n".join([f"- {i['title']} ({i['price']})" for i in released_items])
                send_pushover_notification(msg)
                
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"status": "success"}).encode())
            except Exception as e:
                self.send_response(500)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode())
        
        elif self.path == '/api/update':
            try:
                config = load_config()
                url = config.get('main', {}).get('wishlist_url')
                if not url:
                    self.send_response(400)
                    self.send_header('Content-type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": "Wishlist URL not configured in settings."}).encode())
                    return
                
                # Run update run
                asyncio.run(perform_update(url))
                
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"status": "success"}).encode())
            except Exception as e:
                import traceback
                traceback.print_exc() # Print full error to pod logs
                self.send_response(500)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode())
        else:
            self.send_response(404)
            self.end_headers()

def run_server(port=8000):
    server_address = ('', port)
    httpd = ThreadingHTTPServer(server_address, WishlistHTTPHandler)
    print(f"[*] Server running at http://localhost:{port}")
    httpd.serve_forever()

async def scrape_product_page(page, url: str) -> Tuple[Optional[str], bool]:
    """Visit the product page to find a release date."""
    print(f"  [>] Deep scraping product: {url}")
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        content = await page.content()
        soup = BeautifulSoup(content, "html.parser")
        
        release_date = None
        is_released = True
        now = datetime.now()
        
        # 1. Look for #availability (very common for pre-orders)
        avail = soup.select_one("#availability")
        if avail:
            txt = avail.text.strip().lower()
            if "released on" in txt or "available on" in txt:
                try:
                    date_obj = parser.parse(txt, fuzzy=True)
                    release_date = date_obj.strftime("%Y-%m-%d")
                    is_released = date_obj <= now
                    return release_date, is_released
                except:
                    pass
            if "pre-order" in txt or "preorder" in txt:
                is_released = False

        # 2. Look in product details (list items)
        details = soup.select("#detailBullets_feature_div li")
        for li in details:
            txt = li.text.strip().lower()
            if "release date" in txt or "available on" in txt or "publication date" in txt:
                try:
                    date_part = txt.split(":")[-1].strip()
                    date_obj = parser.parse(date_part, fuzzy=True)
                    release_date = date_obj.strftime("%Y-%m-%d")
                    is_released = date_obj <= now
                    return release_date, is_released
                except:
                    continue

        # 3. Final fallback: search entire text for pre-order indicators
        page_text = soup.get_text().lower()
        if "pre-order" in page_text or "preorder" in page_text:
            is_released = False
            
        return release_date, is_released
    except Exception as e:
        print(f"  [!] Error deep scraping {url}: {e}")
        return None, True

async def scrape_wishlist(url: str) -> List[Dict]:
    print(f"[*] Scraping wishlist: {url}")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        await Stealth().apply_stealth_async(page)
        
        await page.goto(url, wait_until="networkidle")
        
        last_height = await page.evaluate("document.body.scrollHeight")
        while True:
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await asyncio.sleep(2)
            new_height = await page.evaluate("document.body.scrollHeight")
            if new_height == last_height:
                break
            last_height = new_height
            
        content = await page.content()
        soup = BeautifulSoup(content, "html.parser")
        item_nodes = soup.select('li[data-id]')
        print(f"[*] Found {len(item_nodes)} item nodes on wishlist.")
        
        items_to_process = []
        for node in item_nodes:
            title_node = node.select_one('a[id^="itemName"]')
            if not title_node:
                continue
                
            title = title_node.text.strip()
            # Robust extraction of the DP/ASIN from the URL
            raw_href = title_node.get('href', '').split('?')[0]
            asin_match = re.search(r'/dp/([A-Z0-9]{10})', raw_href)
            if asin_match:
                product_url = f"https://www.amazon.com/dp/{asin_match.group(1)}/"
            else:
                product_url = "https://www.amazon.com" + raw_href
            
            item_id = product_url
            
            image_node = node.select_one('img')
            image_url = image_node.get('src') if image_node else ""
            if image_url and "._SS" in image_url:
                image_url = re.sub(r"\._SS\d+_", "", image_url)
            
            price_node = node.select_one('.a-price .a-offscreen')
            if not price_node:
                price_node = node.select_one('span[id^="itemPrice"]')
            price = price_node.text.strip() if price_node else "N/A"
            
            release_text = ""
            avail_node = node.select_one('span[id^="availability"]')
            if avail_node:
                release_text = avail_node.text.strip()
            
            if not release_text:
                spans = node.find_all('span')
                for span in spans:
                    txt = span.text.lower()
                    if "released on" in txt or "pre-order" in txt:
                        release_text = span.text.strip()
                        break
            
            release_date = None
            is_released = True
            
            if "released on" in release_text.lower():
                date_str = release_text.lower().split("released on")[-1].strip().replace(".", "")
                try:
                    release_date_obj = parser.parse(date_str, fuzzy=True)
                    release_date = release_date_obj.strftime("%Y-%m-%d")
                    is_released = release_date_obj <= datetime.now()
                except:
                    release_date = date_str
            elif "pre-order" in release_text.lower():
                is_released = False
                try:
                    release_date_obj = parser.parse(release_text, fuzzy=True)
                    release_date = release_date_obj.strftime("%Y-%m-%d")
                except:
                    release_date = "Upcoming"
            
            items_to_process.append({
                "id": item_id,
                "title": title,
                "price": price,
                "image_url": image_url,
                "product_url": product_url,
                "release_date": release_date,
                "is_released": is_released
            })

        # Deep Scrape missing dates in parallel
        semaphore = asyncio.Semaphore(10)  # Limit concurrency to 10 pages at a time
        
        async def deep_scrape_task(item):
            if not item["release_date"] or item["release_date"] == "Upcoming":
                async with semaphore:
                    # Create a new page for each deep scrape to avoid conflicts
                    page_new = await context.new_page()
                    await Stealth().apply_stealth_async(page_new)
                    deep_date, deep_released = await scrape_product_page(page_new, item["product_url"])
                    await page_new.close()
                    
                    if deep_date:
                        item["release_date"] = deep_date
                        item["is_released"] = deep_released
                    elif not item["is_released"] and not item["release_date"]:
                        item["release_date"] = "Upcoming"
            return item

        print(f"[*] Deep scraping missing details in parallel (max 10 concurrent)...")
        items = await asyncio.gather(*(deep_scrape_task(item) for item in items_to_process))
        
        await browser.close()
        return items

def load_state() -> Dict:
    if os.path.exists(WISHLIST_JSON):
        with open(WISHLIST_JSON, 'r') as f:
            return json.load(f)
    return {"last_updated": None, "items": []}

def save_state(state: Dict):
    with open(WISHLIST_JSON, 'w') as f:
        json.dump(state, f, indent=2)

def compare_items(old_items: List[Dict], new_items: List[Dict]) -> Dict:
    old_map = {item['id']: item for item in old_items}
    # Fallback map by title for cases where IDs (URLs) changed format
    old_title_map = {item['title']: item for item in old_items}
    
    added = []
    added_ids = []
    
    for item in new_items:
        # If ID is not found, try title as fallback
        if item['id'] not in old_map and item['title'] not in old_title_map:
            added.append(item)
            added_ids.append(item['id'])
            
    new_ids = {item['id'] for item in new_items}
    new_titles = {item['title'] for item in new_items}
    
    removed = [item for item in old_items if item['id'] not in new_ids and item['title'] not in new_titles]
    
    return {
        "added": added,
        "removed": removed,
        "added_ids": added_ids
    }

def sort_items(items: List[Dict]) -> List[Dict]:
    released = [i for i in items if i['is_released']]
    preorders = [i for i in items if not i['is_released']]
    
    def date_key(item):
        if item.get('release_date') and item['release_date'] != "Upcoming":
            try:
                return datetime.strptime(item['release_date'], "%Y-%m-%d")
            except:
                return datetime.min
        return datetime.min

    released.sort(key=date_key, reverse=True)
    preorders.sort(key=date_key)
    
    return released + preorders

async def perform_update(url: str):
    """The core logic for scraping and updating the state/HTML."""
    print(f"[*] Starting update run for: {url}")
    new_items = await scrape_wishlist(url)
    
    if not new_items:
        print("[!] No items found. Update aborted.")
        return False
        
    old_state = load_state()
    old_items = old_state.get('items', [])
    print(f"[*] Comparing {len(new_items)} new items with {len(old_items)} old items...")
    
    changes = compare_items(old_items, new_items)
    print(f"[*] Detected changes: {len(changes['added'])} added, {len(changes['removed'])} removed.")
    
    sorted_items = sort_items(new_items)
    
    state = {
        "last_updated": datetime.now().isoformat(),
        "items": new_items
    }
    save_state(state)
    
    template = Template(HTML_TEMPLATE)
    html_content = template.render(
        items=sorted_items,
        changes=changes,
        last_updated=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    )
    
    with open(WISHLIST_HTML, 'w') as f:
        f.write(html_content)
    
    return True

async def main():
    import argparse
    parser_arg = argparse.ArgumentParser(description="Amazon Wishlist Tracker")
    parser_arg.add_argument("url", nargs="?", help="Amazon Wishlist URL")
    parser_arg.add_argument("--serve", action="store_true", help="Start the web server")
    parser_arg.add_argument("--port", type=int, default=8000, help="Port for the web server")
    args = parser_arg.parse_args()

    if args.serve:
        run_server(args.port)
        return

    config = load_config()
    url = args.url or config.get('main', {}).get('wishlist_url')

    if not url:
        # If no URL, try to regenerate HTML from existing state
        old_state = load_state()
        if old_state['items']:
            print("[*] Regenerating index.html from existing state...")
            sorted_items = sort_items(old_state['items'])
            template = Template(HTML_TEMPLATE)
            html_content = template.render(
                items=sorted_items,
                changes={"added": [], "removed": [], "added_ids": []},
                last_updated=old_state.get("last_updated", "Unknown")
            )
            with open(WISHLIST_HTML, 'w') as f:
                f.write(html_content)
            print(f"[*] Generated {WISHLIST_HTML}")
            return
        else:
            print("Usage: python wishlist_tracker.py [AMAZON_WISHLIST_URL] [--serve]")
            print("Or configure a URL in the settings via the --serve interface.")
            return

    success = await perform_update(url)
    if success:
        print("[*] Tracker updated successfully.")
    else:
        print("[!] Tracker update failed.")

if __name__ == "__main__":
    asyncio.run(main())
