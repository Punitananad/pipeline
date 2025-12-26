"""
OI Auto Import - Scrape from Sensibull and import directly to Flask app
"""

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import pandas as pd
import pickle
import os
import time
import requests
from datetime import datetime, timedelta

# Flask app URL
FLASK_APP_URL = "http://127.0.0.1:5000"

class SensibullAutoImport:
    def __init__(self):
        self.driver = None
        self.session_file = 'sensibull_session.pkl'
        
    def setup_driver(self):
        chrome_options = Options()
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--start-maximized")
        
        self.driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()), 
            options=chrome_options
        )
    
    def login(self):
        """Handle Sensibull login"""
        if os.path.exists(self.session_file):
            print("📂 Loading saved session...")
            self.driver.get("https://sensibull.com")
            time.sleep(2)
            
            with open(self.session_file, 'rb') as f:
                cookies = pickle.load(f)
            for cookie in cookies:
                try:
                    self.driver.add_cookie(cookie)
                except:
                    pass
            
            self.driver.refresh()
            time.sleep(3)
            print("✅ Session loaded!")
        else:
            print("🔐 Please log in to Sensibull...")
            self.driver.get("https://sensibull.com/login")
            print("⏳ You have 90 seconds to log in...")
            time.sleep(90)
            
            cookies = self.driver.get_cookies()
            with open(self.session_file, 'wb') as f:
                pickle.dump(cookies, f)
            print("💾 Session saved!")
    
    def get_oi_for_stock(self, symbol, target_date=None):
        """Get OI data for a stock"""
        url = f"https://web.sensibull.com/open-interest/oi-vs-strike?tradingsymbol={symbol}"
        self.driver.get(url)
        time.sleep(4)
        
        data = {
            'symbol': symbol,
            'call_oi': 0,
            'put_oi': 0,
            'total_oi': 0
        }
        
        try:
            # Find OI values
            oi_elements = self.driver.find_elements(By.XPATH, "//*[contains(text(), 'Cr') and not(contains(text(), 'PCR'))]")
            
            if len(oi_elements) >= 2:
                call_text = oi_elements[0].text.replace('Cr', '').replace(',', '').strip()
                put_text = oi_elements[1].text.replace('Cr', '').replace(',', '').strip()
                
                try:
                    data['call_oi'] = float(call_text) * 10000000
                    data['put_oi'] = float(put_text) * 10000000
                    data['total_oi'] = data['call_oi'] + data['put_oi']
                except:
                    pass
                    
        except Exception as e:
            print(f"   ❌ Error: {e}")
        
        return data
    
    def click_previous_day(self):
        """Click previous day button"""
        try:
            prev_btn = self.driver.find_element(
                By.CSS_SELECTOR, 
                '.trading-day-picker-wrapper button:nth-child(2), [class*="trading-day"] button:nth-child(2)'
            )
            self.driver.execute_script("arguments[0].click();", prev_btn)
            time.sleep(2)
            return True
        except:
            return False
    
    def close(self):
        if self.driver:
            self.driver.quit()


def main():
    print("=" * 60)
    print("📊 OI AUTO IMPORT - Sensibull to Flask App")
    print("=" * 60)
    
    # Read Excel
    excel_file = input("\n📁 Excel file path (Enter for 'stocks.xlsx'): ").strip() or 'stocks.xlsx'
    
    if not os.path.exists(excel_file):
        print(f"❌ File not found: {excel_file}")
        # Create sample
        pd.DataFrame({'Symbol': ['NIFTY', 'BANKNIFTY', 'RELIANCE']}).to_excel('stocks.xlsx', index=False)
        print("📝 Created sample stocks.xlsx")
        return
    
    df = pd.read_excel(excel_file)
    symbol_col = df.columns[0]
    stocks = df[symbol_col].dropna().astype(str).str.upper().str.strip().tolist()
    
    print(f"\n📋 Stocks: {', '.join(stocks)}")
    
    # Choose mode
    print("\n🔧 Select Mode:")
    print("1. FETCH Stage (Day 1) - Collect initial OI")
    print("2. DECODE Stage (Day 2) - Check stability")
    print("3. Full Pipeline (Both stages)")
    
    mode = input("\nEnter choice (1/2/3): ").strip()
    
    # Initialize scraper
    scraper = SensibullAutoImport()
    scraper.setup_driver()
    
    try:
        scraper.login()
        
        results = []
        
        if mode in ['1', '3']:
            print("\n" + "=" * 50)
            print("📥 FETCH STAGE")
            print("=" * 50)
            
            for i, symbol in enumerate(stocks, 1):
                print(f"\n[{i}/{len(stocks)}] {symbol}")
                
                # Get today's OI
                today_data = scraper.get_oi_for_stock(symbol)
                print(f"   Today OI: {today_data['total_oi']:,.0f}")
                
                # Click previous and get yesterday's OI
                if scraper.click_previous_day():
                    time.sleep(2)
                    yesterday_data = scraper.get_oi_for_stock(symbol)
                    print(f"   Yesterday OI: {yesterday_data['total_oi']:,.0f}")
                    
                    # Calculate change
                    if yesterday_data['total_oi'] > 0:
                        change = abs((today_data['total_oi'] - yesterday_data['total_oi']) / yesterday_data['total_oi'] * 100)
                        status = "✅ PASS" if change >= 10 else "❌ FAIL"
                        print(f"   Change: {change:.2f}% {status}")
                        
                        results.append({
                            'symbol': symbol,
                            'fetch_oi_old': yesterday_data['total_oi'],
                            'fetch_oi_new': today_data['total_oi'],
                            'fetch_change': round(change, 2),
                            'fetch_status': 'PASS' if change >= 10 else 'FAIL'
                        })
        
        if mode in ['2', '3']:
            print("\n" + "=" * 50)
            print("🔍 DECODE STAGE")
            print("=" * 50)
            
            # Filter passed stocks if coming from fetch
            if mode == '3':
                stocks_to_decode = [r['symbol'] for r in results if r.get('fetch_status') == 'PASS']
                if not stocks_to_decode:
                    print("⚠️ No stocks passed FETCH")
                    stocks_to_decode = stocks
            else:
                stocks_to_decode = stocks
            
            for i, symbol in enumerate(stocks_to_decode, 1):
                print(f"\n[{i}/{len(stocks_to_decode)}] {symbol}")
                
                today_data = scraper.get_oi_for_stock(symbol)
                print(f"   Today OI: {today_data['total_oi']:,.0f}")
                
                if scraper.click_previous_day():
                    time.sleep(2)
                    yesterday_data = scraper.get_oi_for_stock(symbol)
                    print(f"   Yesterday OI: {yesterday_data['total_oi']:,.0f}")
                    
                    if yesterday_data['total_oi'] > 0:
                        change = abs((today_data['total_oi'] - yesterday_data['total_oi']) / yesterday_data['total_oi'] * 100)
                        status = "✅ PASS" if change <= 5 else "❌ FAIL"
                        print(f"   Change: {change:.2f}% {status}")
                        
                        # Update or add result
                        existing = next((r for r in results if r['symbol'] == symbol), None)
                        if existing:
                            existing['decode_oi_day1'] = yesterday_data['total_oi']
                            existing['decode_oi_day2'] = today_data['total_oi']
                            existing['decode_change'] = round(change, 2)
                            existing['decode_status'] = 'PASS' if change <= 5 else 'FAIL'
                        else:
                            results.append({
                                'symbol': symbol,
                                'decode_oi_day1': yesterday_data['total_oi'],
                                'decode_oi_day2': today_data['total_oi'],
                                'decode_change': round(change, 2),
                                'decode_status': 'PASS' if change <= 5 else 'FAIL'
                            })
        
        # Save results
        if results:
            output_file = f"oi_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
            pd.DataFrame(results).to_excel(output_file, index=False)
            print(f"\n💾 Results saved: {output_file}")
            
            # Summary
            print("\n" + "=" * 50)
            print("📊 SUMMARY")
            print("=" * 50)
            
            for r in results:
                symbol = r['symbol']
                fetch_status = r.get('fetch_status', 'N/A')
                decode_status = r.get('decode_status', 'N/A')
                final = "🎯 EXECUTE" if fetch_status == 'PASS' and decode_status == 'PASS' else "⏭️ SKIP"
                print(f"{symbol}: Fetch={fetch_status}, Decode={decode_status} → {final}")
    
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        input("\n⏎ Press Enter to close...")
        scraper.close()


if __name__ == "__main__":
    main()
