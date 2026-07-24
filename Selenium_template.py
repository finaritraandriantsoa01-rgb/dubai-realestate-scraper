"""Selenium_template.py 
=========================
Production-ready generic Selenium scraper.


Supports : 
    -Infinite scroll
    -Pagination (Next buttons and URL-pattern modes)
    -Login automation
    -File downloads (CSV, EXCEL, PDF)
    -Schema-driven field extration at runtime
    -Auto-retry in netwok failure 

Target sites : Bayut.com |PropertyFinder.ae | Dubzille.com

Author : ANDRIANTSOA Finaritrarimanana (Finaritra)
"""
import time, random
import undetected_chromedriver as uc
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

from dataclasses import dataclass, field
from functools import wraps
from typing import Optional, Dict
import os
import json


import pandas as pd

def retry(max_attempts : int = 3, delay : float = 2.0, exceptions = (Exception,)):
    """A decorator that retries a function call if specific exceptions occur.
    
    Args :
        max_attempts: The total number of execution attempts allowed.
        delay: The time to wait in seconds between failed attempts.
        exceptions: A tupple of exception classes that trigger a retry.
    
    Returns :
        A decorator function that wraps the target function with retry logic.

    Raises:
        Exception: The last encountered exception if all attempts fail.
        """
    def decorator(func):
        @wraps(func)
        def wrapper(*arg, **kwarg):
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*arg, **kwarg)
                except exceptions as e:
                    print(f"[Retry] {func.__name__} attempt {attempt}/{max_attempts} failed: {e}")
                    if attempt == max_attempts:
                        print(f"[Retry] all {max_attempts} attempts exhausted")
                        raise
                    time.sleep(delay)
        return wrapper
    return decorator

@dataclass
class ScrapedItem:
    fields : Dict[str, str] = field(default_factory=dict)

    def __repr__(self) -> str:
        keys = list(self.fields.keys())
        return f"ScrapedItem(fields={keys})"
    def to_dict(self):
        return self.fields

class SeleniumScraper:
    version : str = "1.0"
    timeout : int = 10

    def __init__(self, url, headless, delay = 2, scroll = False,is_paginated = False):
        self.url : str = url
        self.headers : dict = {"User-Agent": "Mozilla/0.5"}
        self.delay : int = delay
        self.headless : bool = headless
        self.login_required : bool = False
        self._login_config : Optional[dict] = None
        self._logged_url : Optional[str] =  None
        self.scroll : bool = scroll
        self.is_paginated : bool = is_paginated
        self._pagination_mode : Optional[int] = None
        self._pagination_target : Optional[str] = None
        self.row_selector : str = ""
        self.schema : list = []
        self._driver  = None
        self._max_pages : Optional[int] = None
        self.download_required : bool = False
        self.download_dir : str = None
        self._cache : Optional[list] = None
    
    def _start_driver(self):
        if self._driver is None:
            options = Options()
            if self.headless:
                options.add_argument("--headless")
            if self.download_required:
                options.add_experimental_option("prefs", {
                    "download.default_directory": self.download_dir,
                    "download.prompt_for_download": False,      
                    "download.directory_upgrade": True,
                    "safebrowsing.enabled": True,               
                    "plugins.always_open_pdf_externally": True, 
                })
            self._driver = uc.Chrome(options=options)
            if self.download_dir and self.headless:
                self._driver.execute_cdp_cmd("Page.SetDownloadBehavior", {
                    "behavior": "allow",
                    "downloadPath": self.download_dir
                })
        return self._driver
    def _wait_for(self, css_selector : str , timeout :int = 10) -> bool:
        try:
            WebDriverWait(self._driver, timeout).until(
                EC.presence_of_all_elements_located((By.CSS_SELECTOR, css_selector))
            )
            return True   
        except TimeoutException:
            print(f"[Wait] Timeout: '{css_selector}' not found within {timeout}s")
            return False

    def _wait_for_clickable(self, css_selector : str, timeout : int = 10) -> bool:
        try:
            WebDriverWait(self._driver, timeout).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, css_selector))
            )
            return True   
        except TimeoutException:
            print(f"[Wait] Timeout: '{css_selector}' not clickable within {timeout}s")
            return False 

    def _smooth_scroll(self, step: int = 600, pause: float = 0.3):
        self._driver.execute_script("window.scrollTo(0, 0);")
        current = 0
        while True:
            total = self._driver.execute_script("return document.body.scrollHeight")
            if current >= total:
                break
            self._driver.execute_script(f"window.scrollBy(0, {step});")
            time.sleep(pause)
            current += step

    def _scroll_to_load_all(self, row_selector: str):
        last_count = 0
        while True:
            elements = self._driver.find_elements(By.CSS_SELECTOR, row_selector)
            current_count = len(elements)
            if current_count <= last_count:
                print(f"[Scroll] Stopped at {current_count}")
                break
            last_count = current_count
            self._driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(1.5)
        self._smooth_scroll()

    def _human_type(self, element, text: str):
        for char in text:
            element.send_keys(char)
            time.sleep(random.uniform(0.08, 0.15))

    def _send_keys(self, text: str, selector: str):
        try:
            el = self._driver.find_element(By.CSS_SELECTOR, selector)
            el.clear()
            self._human_type(el, text)   # ← pass element, not selector
        except (NoSuchElementException, ValueError) as e:
            print(f"[SendKeys] Could not find '{selector}': {e}")

    def _get_login_info(self) -> dict:
        login_url = input("Login URL: ").strip()
        email_selector = input("Email field CSS selector: ").strip()
        user_info = input("Username or env var key: ").strip()
        password_selector = input("Password field CSS selector: ").strip()
        user_password = input("Password or env var key: ").strip()
        submit_selector = input("Submit button CSS selector: ").strip()
        return {
            "LOGIN_URL": login_url,
            "EMAIL_SELECTOR": email_selector,
            "USER_NAME": os.environ.get(user_info, user_info),       
            "PASSWORD_SELECTOR": password_selector,
            "PASSWORD": os.environ.get(user_password, user_password),
            "SUBMIT_SELECTOR": submit_selector,
        }

    def is_logged_in(self, success_selector: str = None, logged_url: str = None) -> bool:
        try:
            if success_selector:
                WebDriverWait(self._driver, 5).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, success_selector))
                )
            elif logged_url:
                WebDriverWait(self._driver, 10).until(
                    EC.url_changes(logged_url)
                )
            print("[Login] Verified logged-in state")
            return True
        except TimeoutException:
            print("[Login] Still on login page — check credentials")
            return False

    def _login(self, login_url: str, email_selector: str, password_selector: str,
               submit_selector: str, email: str, password: str, logged_url: str = "") -> bool:
        print(f"[Login] Navigating to {login_url}")
        self._driver.get(login_url)
        self._wait_for_clickable(email_selector)
        self._send_keys(email, email_selector)
        self._wait_for_clickable(password_selector)
        self._send_keys(password, password_selector)
        print("[Login] Submitting...")
        self._wait_for_clickable(submit_selector)
        self._driver.find_element(By.CSS_SELECTOR, submit_selector).click()
        success = self.is_logged_in(logged_url=logged_url)
        if success:
            self._save_cookies()
        return success

    def _save_cookies(self, filename="session.json"):
        cookies = self._driver.get_cookies()
        with open(filename, "w") as f:
            json.dump(cookies, f)
        print(f"[Cookies] Saved to {filename}")

    def _load_cookies(self, logged_url: str, filename="session.json") -> bool:
        try:
            self._driver.get(logged_url)
            with open(filename) as f:
                for cookie in json.load(f):
                    self._driver.add_cookie(cookie)
            self._driver.refresh()
            print("[Cookies] Session loaded.")
            return True
        except FileNotFoundError:
            return False

    def _wait_for_download(self, snapshot_before: set, timeout: int = 30) -> Optional[str]:
        end_time = time.time() + timeout
        while time.time() < end_time:
            current = set(os.listdir(self.download_dir))
            new_files = [f for f in (current - snapshot_before)
                         if not f.endswith(".crdownload")]
            if new_files:
                return max(
                    [os.path.join(self.download_dir, f) for f in new_files],
                    key=os.path.getmtime
                )
            time.sleep(0.5)
        print("[Download] Timeout — file never appeared")
        return None   
    def _download_file(self, url_or_selector : str , by_click : bool = False):
        snapshot_before = set(os.listdir(self.download_dir) if os.path.exists(self.download_dir) else set())
        try:
            if by_click:
                self._wait_for_clickable(url_or_selector)
                self._driver.find_element(By.CSS_SELECTOR, url_or_selector).click()
            else:
                self._driver.get(url_or_selector)
            return self._wait_for_download(snapshot_before)
        except (ValueError, NoSuchElementException) as e:
            print(f"[Download] Failed: {e}")
            return None
    
    def _read_download(self, filepath: Optional[str]) -> Optional[pd.DataFrame]:
        if not filepath or not os.path.exists(filepath):
            print("[Read] Invalid filepath")
            return None
        if filepath.endswith(".csv"):
            return pd.read_csv(filepath)
        elif filepath.endswith((".xlsx", ".xls")):
            return pd.read_excel(filepath)
        else:
            raise ValueError(f"[Read] Unsupported format: {filepath}")

    def _get_selector_type(self):
        sel_type = input("Selector type (CSS_SELECTOR/XPATH/ID/CLASS_NAME): ").upper().strip()
        mapping = {
            "CSS_SELECTOR": By.CSS_SELECTOR, "XPATH": By.XPATH,
            "ID": By.ID, "CLASS_NAME": By.CLASS_NAME,
            "NAME": By.NAME, "TAG_NAME": By.TAG_NAME,
            "LINK_TEXT": By.LINK_TEXT, "PARTIAL_LINK_TEXT": By.PARTIAL_LINK_TEXT,
        }
        return mapping.get(sel_type, By.CSS_SELECTOR)

    def _get_schema(self) -> list:
        schema = []
        while True:
            name = input("Field name (or 'q' to finish): ").strip()
            if name.lower() == "q":
                break
            selector_type = self._get_selector_type()
            selector = input("Selector value: ").strip()
            el_type = input("Extract 'text' or 'attr': ").strip().lower()
            attr_name = None
            if el_type == "attr":
                attr_name = input("Attribute name (href/title/src): ").strip()
            schema.append({
                "name": name, "selector": selector,
                "By_TYPE": selector_type, "el_type": el_type,
                "attr_name": attr_name,
            })
        return schema

    def _get_pagination_config(self):
        print("\n1 - Next button  |  2 - URL pattern")
        mode = int(input("Pagination mode: "))
        target = input(
            "Next button CSS selector: " if mode == 1
            else "URL pattern (use {page}): "
        ).strip()
        max_pages = int(input("Max pages: "))
        return mode, target, max_pages

    def _el_act(self, el_type: str, element, attr_name: str = None) -> str:
        if el_type == "attr":
            return element.get_attribute(attr_name) if attr_name else element.text.strip()
        return element.text.strip()

    def _extract_row(self, item) -> Optional[dict]:
        row = {}
        try:
            for f in self.schema:
                el = item.find_element(f["By_TYPE"], f["selector"])
                row[f["name"]] = self._el_act(f["el_type"], el, f.get("attr_name"))
            return row
        except (ValueError, NoSuchElementException) as e:
            print(f"[Parse] Skipping row — {e}")
            return None

    @retry(max_attempts=3, delay=2.0, exceptions=(TimeoutException,))
    def fetch(self, row_selector: str) -> str:
        """Navigate to self.url and wait for content to load.
        Args:
            row_selector : CSS selector for the main listing elements.
                           Used to detect when the page has fully loaded
        Returns: 
            The full page HTML as a string
        
        Raises:
            TimeoutException: If content doesn't load within self.timeout seconds.
            """
        self._start_driver()
        print(f"[Fetch] Navigating to {self.url}...")
        self._driver.get(self.url)
        if self.headless and self.download_required and self.download_dir:
            self._driver.execute_cdp_cmd("Page.setDownloadBehavior", {   
                "behavior": "allow",
                "downloadPath": self.download_dir
            })
        self._wait_for(row_selector)
        if self.scroll:
            self._scroll_to_load_all(row_selector)
        time.sleep(0.5)
        return self._driver.page_source

    def _parse(self) -> list[ScrapedItem]:
        elements = self._driver.find_elements(By.CSS_SELECTOR, self.row_selector)
        print(f"[Parse] {len(elements)} elements found")
        return [ScrapedItem(row) for item in elements
                if (row := self._extract_row(item)) is not None]

    def _paginate(self) -> list[ScrapedItem]:
        results = []
        page = 1
        while page <= self._max_pages:
            print(f"[Paginate] Page {page} — {len(results)} collected")
            self._wait_for(self.row_selector)
            for item in self._driver.find_elements(By.CSS_SELECTOR, self.row_selector):
                row = self._extract_row(item)
                if row is not None:
                    results.append(ScrapedItem(row))
            page += 1
            if page > self._max_pages:
                break
            if self._pagination_mode == 1:
                btns = self._driver.find_elements(By.CSS_SELECTOR, self._pagination_target)
                if not btns:
                    print("[Paginate] No next button — stopping")
                    break
                href = btns[0].get_attribute("href")
                self._driver.get(href) if href else btns[0].click()
                time.sleep(self.delay)
            elif self._pagination_mode == 2:
                self._driver.get(self._pagination_target.format(page=page))
                time.sleep(self.delay)
        print(f"[Paginate] Done — {len(results)} rows")
        return results

    def summary(self) -> str:
        """Return a human-readable configuration summary."""
        lines = [
            f"SeleniumScraper v{self.version}",
            f"  URL         : {self.url}",
            f"  Headless    : {self.headless}",
            f"  Scroll      : {self.scroll}",
            f"  Paginated   : {self.is_paginated}",
            f"  Login       : {self.login_required}",
            f"  Downloads   : {self.download_required}",
            f"  Schema      : {len(self.schema)} fields",
        ]
        return "\n".join(lines)
    def get_listings(self) -> list[ScrapedItem]:
        """
        Collects all arguments required for the script,
        Downloads files if needed and 
        Fetches the page once after collection
        
        Returns:
            data extracted  into a list / empty list if no scraping occured or only downloading actions """
        if self._cache is not None:
            return self._cache

        # ── collect all input before touching the browser ──
        self.row_selector = self._get_row_selector() if not self.download_required else ""
        self.schema = self._get_schema() if not self.download_required else []

        if self.login_required:
            self._login_config = self._get_login_info()
            self._logged_url = input("Expected post-login URL: ").strip()

        self.download_required = input("Does this involve a file download? (y/n): ").lower() == "y"

        if self.download_required:
            dl_path = input("Download folder path: ").strip()
            by_click = input("Click a button to download? (y/n): ").lower() == "y"
            url_or_sel = input("Download URL or button CSS selector: ").strip()
            self.download_dir = os.path.abspath(dl_path)
            os.makedirs(self.download_dir, exist_ok=True)   
            self._start_driver()
            filepath = self._download_file(url_or_sel, by_click)
            df = self._read_download(filepath)
            if df is not None:
                print(df.head())
                self._cache = [ScrapedItem(row) for row in df.to_dict("records")]
            return self._cache or []

        if self.is_paginated:
            self._pagination_mode, self._pagination_target, self._max_pages = \
                self._get_pagination_config()
        print(self.summary())
        # ── now touch the browser ──
        self.fetch(self.row_selector)

        if self.is_paginated:
            self._cache = self._paginate()
        elif not self.scroll:
            self._cache = self._parse()

        return self._cache or []

    def _get_row_selector(self) -> str:
        return input("CSS selector for row containers: ").strip()

    def _quit(self):
        if self._driver:
            self._driver.quit()
            self._driver = None

    def __enter__(self):
        self._start_driver()
        return self

    def __exit__(self, exc_type, exc_val, tb):
        if exc_type is not None:
            print(f"[SeleniumScraper] Error: {exc_type.__name__}: {exc_val}")
        self._cache = None
        self._quit()
        return False


def get_inputs() -> list[dict]:
    inputs = []
    while True:
        url = input("Paste a URL (or 'q' to start): ").strip()
        if url.lower() == "q":
            break
        print("1 - Infinite scroll  |  2 - Pagination  |  3 - Single page")
        mode = int(input("Loading mode: "))
        inputs.append({"url": url, "mode": mode})
    return inputs

if __name__ == "__main__":
    for item in get_inputs():
        try:
            scroll = item["mode"] == 1
            paginate = item["mode"] == 2
            with SeleniumScraper(item["url"], scroll=scroll, is_paginated=paginate) as sel:
                listings = sel.get_listings()
            if listings:
                df = pd.DataFrame([l.to_dict() for l in listings])
                print(f"\n--- Output from: {item['url']} ---")
                print(df.head())
                print(f"Total: {len(df)} rows")
            else:
                print("No items scraped.")
        except Exception as e:
            print(f"Caught outside | {type(e).__name__}: {e}")