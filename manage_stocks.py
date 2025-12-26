"""
Simple script to manage stocks in stocks.xlsx
"""
import pandas as pd
import os

STOCKS_FILE = 'stocks.xlsx'

def load_stocks():
    """Load existing stocks"""
    if os.path.exists(STOCKS_FILE):
        df = pd.read_excel(STOCKS_FILE)
        return df['Symbol'].tolist()
    return []

def save_stocks(stocks):
    """Save stocks to Excel"""
    df = pd.DataFrame({'Symbol': stocks})
    df.to_excel(STOCKS_FILE, index=False)
    print(f"✅ Saved {len(stocks)} stocks to {STOCKS_FILE}")

def main():
    print("=" * 50)
    print("📊 STOCK LIST MANAGER")
    print("=" * 50)
    
    stocks = load_stocks()
    
    while True:
        print(f"\n📋 Current stocks ({len(stocks)}):")
        if stocks:
            for i, s in enumerate(stocks, 1):
                print(f"   {i}. {s}")
        else:
            print("   (empty)")
        
        print("\n🔧 Options:")
        print("   1. Add stock(s)")
        print("   2. Remove stock")
        print("   3. Clear all")
        print("   4. Save & Exit")
        print("   5. Exit without saving")
        
        choice = input("\nChoice: ").strip()
        
        if choice == '1':
            print("\n📝 Enter stock symbols (comma separated):")
            print("   Example: NIFTY, BANKNIFTY, RELIANCE, TCS")
            new_stocks = input("   Stocks: ").strip()
            
            if new_stocks:
                for s in new_stocks.split(','):
                    symbol = s.strip().upper()
                    if symbol and symbol not in stocks:
                        stocks.append(symbol)
                        print(f"   ✅ Added: {symbol}")
                    elif symbol in stocks:
                        print(f"   ⚠️ Already exists: {symbol}")
        
        elif choice == '2':
            if stocks:
                num = input("   Enter number to remove: ").strip()
                try:
                    idx = int(num) - 1
                    if 0 <= idx < len(stocks):
                        removed = stocks.pop(idx)
                        print(f"   ✅ Removed: {removed}")
                except:
                    print("   ❌ Invalid number")
        
        elif choice == '3':
            confirm = input("   Are you sure? (y/n): ").strip().lower()
            if confirm == 'y':
                stocks = []
                print("   ✅ Cleared all stocks")
        
        elif choice == '4':
            save_stocks(stocks)
            break
        
        elif choice == '5':
            print("👋 Exiting without saving")
            break

if __name__ == "__main__":
    main()
