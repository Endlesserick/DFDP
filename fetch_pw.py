import json
import re
import time
from datetime import datetime, timezone, timedelta
import requests
from bs4 import BeautifulSoup

# 香港時間 (UTC+8)
tz_hk = timezone(timedelta(hours=8))

TARGET_URL = "https://orzice.com/v/index"
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Cache-Control": "no-cache"
}

def parse_orzice_text(text, data, expected_date):
    clean_text = re.sub(r'\s+', ' ', text)
    
    # 檢查網站上的「更新日期」是否已是今天（UTC+8）
    date_m = re.search(r"更新日期\s*(\d{4}-\d{2}-\d{2})", clean_text)
    if date_m:
        site_date = date_m.group(1)
        if site_date != expected_date:
            print(f"網站尚未更新（目前顯示: {site_date}，目標日期: {expected_date}）")
            return False
        data["date"] = site_date
    else:
        return False

    section_m = re.search(r"今日密码门(.*?)更新日期", clean_text)
    target_text = section_m.group(1) if section_m else clean_text

    patterns = {
        "dam": r"零号大坝\s*(\d{4})",
        "grove": r"长弓溪谷\s*(\d{4})",
        "bakkesh": r"巴克什\s*(\d{4})",
        "space": r"航天基地\s*(\d{4})",
        "prison": r"潮汐监狱\s*(\d{4})",
        "az3": r"AZ3\s*(\d{4})"
    }
    found = 0
    for key, pat in patterns.items():
        m = re.search(pat, target_text)
        if m:
            data[key] = m.group(1)
            found += 1
            
    return found >= 3

def run_scraper():
    now_hk = datetime.now(tz_hk)
    now_str = now_hk.strftime("%m-%d %H:%M")
    today_date = now_hk.strftime("%Y-%m-%d")

    data = {
        "date": today_date,
        "update_time": now_str,
        "dam": "----",
        "grove": "----",
        "bakkesh": "----",
        "space": "----",
        "prison": "----",
        "az3": "----"
    }

    # 1. 快速 HTTP 請求
    try:
        resp = requests.get(TARGET_URL, headers=headers, timeout=15)
        resp.encoding = "utf-8"
        page_text = BeautifulSoup(resp.text, "html.parser").get_text(" ", strip=True)
        if parse_orzice_text(page_text, data, today_date):
            print("Fast HTTP scrape succeeded!")
            return True, data
    except Exception as e:
        print("Fast HTTP scrape error:", e)

    # 2. Playwright 無頭瀏覽器備援
    print("Trying Playwright headless browser rendering...")
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(user_agent=headers["User-Agent"])
            page.goto(TARGET_URL, wait_until="networkidle", timeout=30000)
            page.wait_for_timeout(2000)
            rendered_text = page.inner_text("body")
            browser.close()
            if parse_orzice_text(rendered_text, data, today_date):
                print("Playwright scrape succeeded!")
                return True, data
    except Exception as e:
        print("Playwright error:", e)

    return False, data

# 00:00 啟動後，若網站尚未更新，每 30 秒重試一次（最多等 10 分鐘）
MAX_RETRIES = 20
RETRY_INTERVAL = 30
final_data = {}

for attempt in range(1, MAX_RETRIES + 1):
    print(f"--- 第 {attempt}/{MAX_RETRIES} 次嘗試抓取 ---")
    success, final_data = run_scraper()
    if success:
        break
    if attempt < MAX_RETRIES:
        time.sleep(RETRY_INTERVAL)

# 只有在成功抓到新日期密碼時才寫入檔案，避免用空資料覆蓋
if final_data.get("dam") != "----":
    with open("password.json", "w", encoding="utf-8") as f:
        json.dump(final_data, f, ensure_ascii=False, indent=2)
    print("Final JSON saved:", final_data)
else:
    print("未能取得今日最新密碼，保留舊檔。")
