from flask import Flask, jsonify, render_template
import os

# Veritabanı modülünü import etmek için yol ayarı
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from PAIRS_TRADE.database import get_all_pairs, initialize_db

app = Flask(__name__, template_folder='templates')

@app.route('/')
def index():
    """Ana sayfayı (dashboard) render eder."""
    return render_template('index.html')

@app.route('/api/pairs')
def api_pairs():
    """Veritabanından tüm çift verilerini JSON olarak döndürür."""
    try:
        pairs = get_all_pairs()
        return jsonify(pairs)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

def run_app():
    # Uygulama başlamadan önce veritabanının var olduğundan emin ol
    db_path = os.path.join(os.path.dirname(__file__), '..', 'PAIRS_TRADE', 'pairs_data.db')
    if not os.path.exists(db_path):
        print("Veritabanı bulunamadı, ilk kez oluşturuluyor...")
        initialize_db()
        print("Veritabanı oluşturuldu.")
        
    app.run(debug=True, use_reloader=False, port=5000)

if __name__ == '__main__':
    run_app()
