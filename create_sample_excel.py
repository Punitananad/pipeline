"""Create sample Excel file for OI Scraper"""
import pandas as pd

# Sample stocks
stocks = pd.DataFrame({
    'Symbol': [
        'NIFTY',
        'BANKNIFTY', 
        'RELIANCE',
        'TCS',
        'INFY',
        'HDFCBANK',
        'ICICIBANK',
        'SBIN',
        'TATAMOTORS',
        'ITC'
    ],
    'Notes': [
        'Index',
        'Index',
        'Stock',
        'Stock',
        'Stock',
        'Stock',
        'Stock',
        'Stock',
        'Stock',
        'Stock'
    ]
})

stocks.to_excel('stocks.xlsx', index=False)
print("✅ Created stocks.xlsx with sample stocks")
print("\nStocks in file:")
print(stocks)
