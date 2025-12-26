"""
Sensibull Login Script
Run this ONCE to login and save your session.
After this, oi_scraper.py will use the saved session automatically.
"""

import os
import time
import pickle
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager

COOKIE_FILE = "sensibull_cookies.pkl"
PROFILE_DIR = "./chrome_profile"


def kill_chrome():
    os.system('taskkill /f /im chrome.exe >nul 2>&1')
    os.system('taskkill /f /im chromedriver.exe >nul 2>&1')
    time.sleep(1)


def setup_driver():
    kill_chrome()
    
    # Clean old profile if exists
    profile_path = os.path.abspath(PROFILE_DIR)
    lockfile = os.path.join(profile_path, "lockfile")
    if os.path.exists(lockfile):
        try:
            os.remove(lockfile)
        except:
            pass

    options = Options()
    options.add_argument(f"--user-data-dir={profile_path}")
    options.add_argument("--profile-directory=Default")
    options.add_argument("--start-maximized")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-notifications")
    options.add_experimental_option("excludeSwitches", ["enable-automation", "enable-logging"])

    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=options
    )
    return driver


def save_cookies(driver):
    with open(COOKIE_FILE, "wb") as f:
        pickle.dump(driver.get_cookies(), f)
    print(f"✅ Cookies saved to {COOKIE_FILE}")


def main():
    print("=" * 55)
    print("🔐 SENSIBULL LOGIN - ONE TIME SETUP")
    print("=" * 55)
    print()
    print("This will open Chrome. Please:")
    print("1. Login to Sensibull manually")
    print("2. Once logged in, come back here and press Enter")
    print()
    
    driver = setup_driver()
    
    try:
        # Go to Sensibull
        driver.get("https://web.sensibull.com/")
        time.sleep(2)
        
        print("🌐 Chrome opened. Please login to Sensibull now...")
        print()
        input(">>> Press ENTER after you have logged in successfully <<<")
        
        # Verify login by checking URL
        driver.get("https://web.sensibull.com/open-interest")
        time.sleep(3)
        
        if "login" in driver.current_url.lower():
            print("❌ Still not logged in. Please try again.")
        else:
            # Save cookies
            save_cookies(driver)
            print()
            print("=" * 55)
            print("✅ LOGIN SAVED SUCCESSFULLY!")
            print("=" * 55)
            print()
            print("Your session is now saved. You can run oi_scraper.py")
            print("and it will use this saved session automatically.")
            print()
            print("Session saved in:")
            print(f"  - Cookies: {COOKIE_FILE}")
            print(f"  - Profile: {os.path.abspath(PROFILE_DIR)}")
        
    finally:
        input("\nPress Enter to close browser...")
        driver.quit()
        print("✅ Done!")


if __name__ == "__main__":
    main()
