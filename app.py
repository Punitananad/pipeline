from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, date, timezone, timedelta
import requests
import pickle
import pandas as pd
import io

app = Flask(__name__)
app.config['SECRET_KEY'] = 'oi-tracker-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///oi_tracker.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

def utc_now():
    return datetime.now(timezone.utc)

class Stock(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    symbol = db.Column(db.String(20), nullable=False)
    stage = db.Column(db.String(20), default='fetch')
    status = db.Column(db.String(20), default='pending')
    created_at = db.Column(db.DateTime, default=utc_now)
    
    # Fetch stage
    fetch_date = db.Column(db.Date)
    fetch_oi_old = db.Column(db.Float)
    fetch_oi_old_date = db.Column(db.Date)
    fetch_oi_new = db.Column(db.Float)
    fetch_change_pct = db.Column(db.Float)
    fetch_result = db.Column(db.String(20))
    fetch_completed_at = db.Column(db.DateTime)
    
    # Decode stage
    decode_date = db.Column(db.Date)
    decode_oi_day1 = db.Column(db.Float)
    decode_oi_day1_date = db.Column(db.Date)
    decode_oi_day2 = db.Column(db.Float)
    decode_change_pct = db.Column(db.Float)
    decode_result = db.Column(db.String(20))
    decode_completed_at = db.Column(db.DateTime)
    
    # Execute stage
    execute_date = db.Column(db.Date)
    trade_executed = db.Column(db.Boolean)
    trade_outcome = db.Column(db.String(20))
    trade_reason = db.Column(db.Text)
    trade_notes = db.Column(db.Text)
    completed_at = db.Column(db.DateTime)

# Model to store daily OI snapshots for comparison
class OIBatch(db.Model):
    """Stores batch info with comment for each save"""
    id = db.Column(db.Integer, primary_key=True)
    snapshot_date = db.Column(db.Date, nullable=False)
    comment = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=utc_now)
    snapshots = db.relationship('OISnapshot', backref='batch', lazy=True, cascade='all, delete-orphan')

class OISnapshot(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey('oi_batch.id'), nullable=False)
    symbol = db.Column(db.String(20), nullable=False)
    snapshot_date = db.Column(db.Date, nullable=False)
    total_call_oi = db.Column(db.Float)
    total_put_oi = db.Column(db.Float)
    pcr = db.Column(db.Float)
    comment = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=utc_now)

with app.app_context():
    db.create_all()

@app.route('/')
def index():
    fetch_stocks = Stock.query.filter_by(stage='fetch').order_by(Stock.created_at.desc()).all()
    decode_stocks = Stock.query.filter_by(stage='decode').order_by(Stock.fetch_completed_at.desc()).all()
    execute_stocks = Stock.query.filter_by(stage='execute').order_by(Stock.decode_completed_at.desc()).all()
    return render_template('index.html', fetch_stocks=fetch_stocks, decode_stocks=decode_stocks, execute_stocks=execute_stocks)

@app.route('/new', methods=['GET', 'POST'])
def new_stock():
    if request.method == 'POST':
        symbol = request.form.get('symbol', '').upper().strip()
        if not symbol:
            flash('Stock symbol is required', 'error')
            return redirect(url_for('new_stock'))
        stock = Stock(symbol=symbol)
        db.session.add(stock)
        db.session.commit()
        flash(f'{symbol} added! Enter FETCH data when ready.', 'success')
        return redirect(url_for('index'))
    return render_template('new_stock.html')


@app.route('/fetch/<int:stock_id>', methods=['GET', 'POST'])
def fetch_stage(stock_id):
    stock = Stock.query.get_or_404(stock_id)
    if stock.stage != 'fetch':
        flash('This stock is not in FETCH stage', 'warning')
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        try:
            oi_old = float(request.form.get('oi_old', 0))
            oi_new = float(request.form.get('oi_new', 0))
            oi_old_date = request.form.get('oi_old_date')
            fetch_date = request.form.get('fetch_date')
            
            if oi_old <= 0:
                flash('Previous OI must be positive', 'error')
                return redirect(url_for('fetch_stage', stock_id=stock_id))
            
            change_pct = abs((oi_new - oi_old) / oi_old * 100)
            
            stock.fetch_oi_old = oi_old
            stock.fetch_oi_new = oi_new
            stock.fetch_oi_old_date = datetime.strptime(oi_old_date, '%Y-%m-%d').date() if oi_old_date else date.today()
            stock.fetch_date = datetime.strptime(fetch_date, '%Y-%m-%d').date() if fetch_date else date.today()
            stock.fetch_change_pct = round(change_pct, 2)
            stock.fetch_completed_at = utc_now()
            
            if change_pct >= 10:
                stock.fetch_result = 'accepted'
                stock.stage = 'decode'
                flash(f'✅ FETCH PASSED! {change_pct:.2f}% change. Stock moved to DECODE stage.', 'success')
            else:
                stock.fetch_result = 'rejected'
                stock.stage = 'terminated'
                stock.status = 'rejected'
                flash(f'❌ FETCH FAILED: {change_pct:.2f}% change (need ≥10%). Stock terminated.', 'warning')
            
            db.session.commit()
            return redirect(url_for('index'))
        except ValueError as e:
            flash(f'Invalid input: {e}', 'error')
    
    today = date.today()
    yesterday = (today - timedelta(days=1)).isoformat()
    return render_template('fetch.html', stock=stock, today=today.isoformat(), yesterday=yesterday)

@app.route('/decode/<int:stock_id>', methods=['GET', 'POST'])
def decode_stage(stock_id):
    stock = Stock.query.get_or_404(stock_id)
    if stock.stage != 'decode':
        flash('This stock is not in DECODE stage', 'warning')
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        try:
            oi_day1 = float(request.form.get('oi_day1', 0))
            oi_day2 = float(request.form.get('oi_day2', 0))
            oi_day1_date = request.form.get('oi_day1_date')
            decode_date = request.form.get('decode_date')
            
            if oi_day1 <= 0:
                flash('Day-1 OI must be positive', 'error')
                return redirect(url_for('decode_stage', stock_id=stock_id))
            
            change_pct = abs((oi_day2 - oi_day1) / oi_day1 * 100)
            
            stock.decode_oi_day1 = oi_day1
            stock.decode_oi_day2 = oi_day2
            stock.decode_oi_day1_date = datetime.strptime(oi_day1_date, '%Y-%m-%d').date() if oi_day1_date else date.today()
            stock.decode_date = datetime.strptime(decode_date, '%Y-%m-%d').date() if decode_date else date.today()
            stock.decode_change_pct = round(change_pct, 2)
            stock.decode_completed_at = utc_now()
            
            if change_pct <= 5:
                stock.decode_result = 'accepted'
                stock.stage = 'execute'
                flash(f'✅ DECODE PASSED! {change_pct:.2f}% change. Stock ready for EXECUTION.', 'success')
            else:
                stock.decode_result = 'rejected'
                stock.stage = 'terminated'
                stock.status = 'rejected'
                flash(f'❌ DECODE FAILED: {change_pct:.2f}% change (need ≤5%). Positions shifted.', 'warning')
            
            db.session.commit()
            return redirect(url_for('index'))
        except ValueError as e:
            flash(f'Invalid input: {e}', 'error')
    
    today = date.today()
    yesterday = (today - timedelta(days=1)).isoformat()
    return render_template('decode.html', stock=stock, today=today.isoformat(), yesterday=yesterday)

@app.route('/execute/<int:stock_id>', methods=['GET', 'POST'])
def execute_stage(stock_id):
    stock = Stock.query.get_or_404(stock_id)
    if stock.stage != 'execute':
        flash('This stock is not in EXECUTE stage', 'warning')
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        execute_date = request.form.get('execute_date')
        executed = request.form.get('executed') == 'yes'
        
        stock.execute_date = datetime.strptime(execute_date, '%Y-%m-%d').date() if execute_date else date.today()
        stock.trade_executed = executed
        
        if executed:
            outcome = request.form.get('outcome')
            stock.trade_outcome = outcome
            if outcome == 'unsuccessful':
                stock.trade_reason = request.form.get('reason', '')
            else:
                stock.trade_notes = request.form.get('notes', '')
        
        stock.stage = 'completed'
        stock.status = 'completed'
        stock.completed_at = utc_now()
        db.session.commit()
        
        flash(f'✅ {stock.symbol} pipeline completed!', 'success')
        return redirect(url_for('index'))
    
    return render_template('execute.html', stock=stock, today=date.today().isoformat())


@app.route('/history')
def history():
    from sqlalchemy import func
    
    # Get unique fetch dates with count (ALL stocks that have fetch_date)
    fetch_dates_query = db.session.query(
        Stock.fetch_date,
        func.count(Stock.id)
    ).filter(
        Stock.fetch_date.isnot(None)
    ).group_by(Stock.fetch_date).order_by(Stock.fetch_date.desc()).all()
    
    fetch_dates = [{'date': d[0], 'count': d[1]} for d in fetch_dates_query]
    
    # Get unique decode dates with count
    decode_dates_query = db.session.query(
        Stock.decode_date,
        func.count(Stock.id)
    ).filter(
        Stock.decode_date.isnot(None)
    ).group_by(Stock.decode_date).order_by(Stock.decode_date.desc()).all()
    
    decode_dates = [{'date': d[0], 'count': d[1]} for d in decode_dates_query]
    
    # Get unique execute dates with count
    execute_dates_query = db.session.query(
        Stock.execute_date,
        func.count(Stock.id)
    ).filter(
        Stock.execute_date.isnot(None)
    ).group_by(Stock.execute_date).order_by(Stock.execute_date.desc()).all()
    
    execute_dates = [{'date': d[0], 'count': d[1]} for d in execute_dates_query]
    
    # Handle selected date filter
    selected_stage = request.args.get('stage')
    selected_date_str = request.args.get('date')
    selected_stocks = []
    selected_date = None
    
    if selected_stage and selected_date_str:
        try:
            selected_date = datetime.strptime(selected_date_str, '%Y-%m-%d').date()
            
            if selected_stage == 'fetch':
                selected_stocks = Stock.query.filter(
                    Stock.fetch_date == selected_date
                ).all()
            elif selected_stage == 'decode':
                selected_stocks = Stock.query.filter(
                    Stock.decode_date == selected_date
                ).all()
            elif selected_stage == 'execute':
                selected_stocks = Stock.query.filter(
                    Stock.execute_date == selected_date
                ).all()
        except ValueError:
            pass
    
    return render_template('history.html', 
                         fetch_dates=fetch_dates,
                         decode_dates=decode_dates,
                         execute_dates=execute_dates,
                         selected_stage=selected_stage,
                         selected_date=selected_date,
                         selected_stocks=selected_stocks)

@app.route('/stock/<int:stock_id>')
def stock_detail(stock_id):
    stock = Stock.query.get_or_404(stock_id)
    return render_template('detail.html', stock=stock)

@app.route('/delete/<int:stock_id>', methods=['POST'])
def delete_stock(stock_id):
    stock = Stock.query.get_or_404(stock_id)
    symbol = stock.symbol
    db.session.delete(stock)
    db.session.commit()
    flash(f'{symbol} deleted', 'info')
    return redirect(request.referrer or url_for('index'))


@app.route('/history/delete-by-date', methods=['POST'])
def delete_by_date():
    """Delete all stocks for a specific stage and date"""
    data = request.get_json()
    stage = data.get('stage')
    date_str = data.get('date')
    
    if not stage or not date_str:
        return jsonify({'success': False, 'error': 'Missing stage or date'})
    
    try:
        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        
        if stage == 'fetch':
            deleted = Stock.query.filter(
                Stock.fetch_date == target_date
            ).delete(synchronize_session=False)
        elif stage == 'decode':
            deleted = Stock.query.filter(
                Stock.decode_date == target_date
            ).delete(synchronize_session=False)
        elif stage == 'execute':
            deleted = Stock.query.filter(
                Stock.execute_date == target_date
            ).delete(synchronize_session=False)
        else:
            return jsonify({'success': False, 'error': 'Invalid stage'})
        
        db.session.commit()
        return jsonify({'success': True, 'deleted': deleted})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})


@app.route('/history/delete-all', methods=['POST'])
def delete_all_history():
    """Delete all stocks"""
    try:
        deleted = Stock.query.delete(synchronize_session=False)
        db.session.commit()
        return jsonify({'success': True, 'deleted': deleted})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})

@app.template_filter('format_date')
def format_date(value):
    if value:
        return value.strftime('%d %b %Y')
    return '-'

@app.template_filter('format_number')
def format_number(value):
    if value:
        return f'{value:,.0f}'
    return '-'

# ==============================
# OI FETCHER (Sensibull API)
# ==============================

COOKIE_FILE = "sensibull_cookies.pkl"
API_URL = "https://oxide.sensibull.com/v1/compute/2/oi_graphs/oi_chart"
HEADERS = {
    "accept": "application/json",
    "content-type": "application/json",
    "user-agent": "Mozilla/5.0",
    "origin": "https://web.sensibull.com",
    "referer": "https://web.sensibull.com/"
}

def to_cr(value):
    return round(value / 1e7, 2)

def fetch_oi_for_symbol(symbol):
    """Fetch Total Call OI and Put OI for a single symbol"""
    try:
        session = requests.Session()
        session.headers.update(HEADERS)
        
        # Load cookies
        with open(COOKIE_FILE, "rb") as f:
            cookies = pickle.load(f)
        for c in cookies:
            session.cookies.set(
                name=c["name"],
                value=c["value"],
                domain=c.get("domain"),
                path=c.get("path", "/")
            )
        
        payload = {
            "underlying": symbol.upper(),
            "segment": "EQ",
            "strikes": 10,
            "expiry": None
        }
        
        resp = session.post(API_URL, json=payload, timeout=15)
        
        if resp.status_code != 200:
            return {"symbol": symbol, "error": f"HTTP {resp.status_code}"}
        
        data = resp.json()
        
        call_oi = None
        put_oi = None
        
        # Check for 'payload' key (Sensibull response format)
        if "payload" in data:
            p = data["payload"]
            if "total_call_oi" in p:
                call_oi = p["total_call_oi"]
                put_oi = p["total_put_oi"]
        
        # Try 'data' key
        if call_oi is None and "data" in data:
            d = data["data"]
            if "total_call_oi" in d:
                call_oi = d["total_call_oi"]
                put_oi = d["total_put_oi"]
        
        # Try 'result' key
        if call_oi is None and "result" in data:
            r = data["result"]
            if "summary" in r:
                call_oi = r["summary"].get("total_call_oi")
                put_oi = r["summary"].get("total_put_oi")
        
        if call_oi is None or put_oi is None:
            keys = list(data.keys())
            return {"symbol": symbol, "error": f"Keys: {keys}"}
        
        pcr = round(put_oi / call_oi, 2) if call_oi > 0 else 0
        
        return {
            "symbol": symbol.upper(),
            "total_call_oi": call_oi,
            "total_put_oi": put_oi,
            "call_oi_cr": to_cr(call_oi),
            "put_oi_cr": to_cr(put_oi),
            "pcr": pcr,
            "error": None
        }
    except Exception as e:
        return {"symbol": symbol, "error": str(e)}

@app.route('/oi-fetcher', methods=['GET', 'POST'])
def oi_fetcher():
    results = []
    symbols_input = ""
    
    if request.method == 'POST':
        symbols_list = []
        
        # Get symbols from text input
        raw_input = request.form.get('symbols', '').strip()
        if raw_input:
            # Remove "Instrument" word (case-insensitive)
            cleaned = raw_input.upper().replace('INSTRUMENT', '')
            
            # Split by comma, space, newline, or tab
            import re
            symbols = re.split(r'[,\s\n\t]+', cleaned)
            
            # Clean and filter
            for s in symbols:
                s = s.strip()
                if s and len(s) > 0:
                    symbols_list.append(s)
        
        # Remove duplicates while preserving order
        seen = set()
        unique_symbols = []
        for s in symbols_list:
            if s and s not in seen:
                seen.add(s)
                unique_symbols.append(s)
        
        # Update symbols_input for display (comma-separated)
        if unique_symbols:
            symbols_input = ', '.join(unique_symbols)
        
        # Fetch OI for each symbol
        if unique_symbols:
            for symbol in unique_symbols:
                result = fetch_oi_for_symbol(symbol)
                results.append(result)
        else:
            flash('No symbols provided. Enter stock symbols.', 'warning')
    
    today = date.today().isoformat()
    return render_template('oi_fetcher.html', results=results, symbols_input=symbols_input, today=today)

@app.route('/api/fetch-oi', methods=['POST'])
def api_fetch_oi():
    """API endpoint for AJAX requests"""
    data = request.get_json()
    symbols = data.get('symbols', [])
    
    results = []
    for symbol in symbols:
        result = fetch_oi_for_symbol(symbol.strip().upper())
        results.append(result)
    
    return jsonify(results)

# ==============================
# OI COMPARISON (Between Two Dates)
# ==============================

@app.route('/oi-compare', methods=['GET', 'POST'])
def oi_compare():
    results = []
    selected_batch = None
    error_msg = None
    live_date = date.today()  # Current date for live data
    
    # Get all batches
    batches = OIBatch.query.order_by(OIBatch.snapshot_date.desc(), OIBatch.created_at.desc()).all()
    
    if request.method == 'POST':
        batch_id = request.form.get('batch_id', '')
        
        if batch_id:
            try:
                selected_batch = OIBatch.query.get(int(batch_id))
                
                if not selected_batch:
                    error_msg = "Batch not found"
                else:
                    # Fetch live data for each symbol in batch
                    for snap in selected_batch.snapshots:
                        live_data = fetch_oi_for_symbol(snap.symbol)
                        
                        if live_data.get('error'):
                            results.append({
                                'symbol': snap.symbol,
                                'error': live_data['error']
                            })
                        else:
                            # Calculate percentage changes
                            call_change = ((live_data['total_call_oi'] - snap.total_call_oi) / snap.total_call_oi * 100) if snap.total_call_oi else 0
                            put_change = ((live_data['total_put_oi'] - snap.total_put_oi) / snap.total_put_oi * 100) if snap.total_put_oi else 0
                            total_oi_saved = (snap.total_call_oi or 0) + (snap.total_put_oi or 0)
                            total_oi_live = (live_data['total_call_oi'] or 0) + (live_data['total_put_oi'] or 0)
                            total_change = ((total_oi_live - total_oi_saved) / total_oi_saved * 100) if total_oi_saved else 0
                            
                            results.append({
                                'symbol': snap.symbol,
                                'saved_call_oi': to_cr(snap.total_call_oi or 0),
                                'saved_put_oi': to_cr(snap.total_put_oi or 0),
                                'saved_pcr': snap.pcr,
                                'live_call_oi': live_data['call_oi_cr'],
                                'live_put_oi': live_data['put_oi_cr'],
                                'live_pcr': live_data['pcr'],
                                'call_change_pct': round(call_change, 2),
                                'put_change_pct': round(put_change, 2),
                                'total_change_pct': round(total_change, 2)
                            })
            except ValueError:
                error_msg = "Invalid batch"
    
    return render_template('oi_compare.html', 
                         results=results, 
                         selected_batch=selected_batch,
                         live_date=live_date,
                         error_msg=error_msg,
                         batches=batches)


@app.route('/oi-fetcher/save', methods=['POST'])
def save_oi_snapshot():
    """Save current OI data as a new batch for a specific date"""
    data = request.get_json()
    snapshot_date_str = data.get('date')
    oi_data = data.get('data', [])
    comment = data.get('comment', '')
    
    if not snapshot_date_str or not oi_data:
        return jsonify({'success': False, 'error': 'Missing date or data'})
    
    try:
        snapshot_date = datetime.strptime(snapshot_date_str, '%Y-%m-%d').date()
        
        # Create new batch
        batch = OIBatch(
            snapshot_date=snapshot_date,
            comment=comment
        )
        db.session.add(batch)
        db.session.flush()  # Get batch ID
        
        saved_count = 0
        for item in oi_data:
            if item.get('error'):
                continue
            
            snapshot = OISnapshot(
                batch_id=batch.id,
                symbol=item['symbol'],
                snapshot_date=snapshot_date,
                total_call_oi=item['total_call_oi'],
                total_put_oi=item['total_put_oi'],
                pcr=item['pcr'],
                comment=comment
            )
            db.session.add(snapshot)
            saved_count += 1
        
        db.session.commit()
        return jsonify({'success': True, 'saved': saved_count})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})


@app.route('/oi-history')
def oi_history():
    """View all saved OI batches"""
    selected_batch_id = request.args.get('batch')
    selected_batch = None
    snapshots = []
    
    # Get all batches
    batches = OIBatch.query.order_by(OIBatch.snapshot_date.desc(), OIBatch.created_at.desc()).all()
    
    if selected_batch_id:
        try:
            selected_batch = OIBatch.query.get(int(selected_batch_id))
            if selected_batch:
                snapshots = selected_batch.snapshots
        except ValueError:
            pass
    elif batches:
        # Default to most recent batch
        selected_batch = batches[0]
        snapshots = selected_batch.snapshots
    
    return render_template('oi_history.html', 
                         batches=batches,
                         selected_batch=selected_batch,
                         snapshots=snapshots)


@app.route('/oi-history/delete', methods=['POST'])
def delete_oi_snapshot():
    """Delete a batch"""
    data = request.get_json()
    batch_id = data.get('batch_id')
    
    if not batch_id:
        return jsonify({'success': False, 'error': 'Missing batch_id'})
    
    try:
        batch = OIBatch.query.get(batch_id)
        if batch:
            db.session.delete(batch)
            db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/save-to-pipeline', methods=['POST'])
def save_to_pipeline():
    """Save filtered stocks to the pipeline (Fetch/Decode/Execute stage)"""
    data = request.get_json()
    stage = data.get('stage')  # 'fetch', 'decode', or 'execute'
    date_str = data.get('date')
    symbols = data.get('symbols', [])
    
    if not stage or not date_str or not symbols:
        return jsonify({'success': False, 'error': 'Missing stage, date, or symbols'})
    
    try:
        pipeline_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        saved_count = 0
        
        for symbol in symbols:
            # Create new stock entry (allow duplicates for different dates)
            stock = Stock(symbol=symbol.upper(), stage=stage)
            
            if stage == 'fetch':
                stock.fetch_date = pipeline_date
            elif stage == 'decode':
                stock.decode_date = pipeline_date
            elif stage == 'execute':
                stock.execute_date = pipeline_date
            
            db.session.add(stock)
            saved_count += 1
        
        db.session.commit()
        return jsonify({'success': True, 'saved': saved_count, 'total': len(symbols)})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})


if __name__ == '__main__':
    app.run(debug=True)
