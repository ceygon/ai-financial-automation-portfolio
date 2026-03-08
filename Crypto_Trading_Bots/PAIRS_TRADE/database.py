import sqlite3
import json
import os

DATABASE_FILE = 'PAIRS_TRADE/pairs_data.db'
if not os.path.exists('PAIRS_TRADE'):
    DATABASE_FILE = 'pairs_data.db'


def initialize_db():
    """Veritabanını ve tabloyu oluşturur."""
    os.makedirs(os.path.dirname(DATABASE_FILE), exist_ok=True)
    conn = sqlite3.connect(DATABASE_FILE)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS pairs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pair TEXT NOT NULL,
            profile TEXT NOT NULL,
            quality_score REAL,
            zscore REAL,
            signal TEXT,
            leverage REAL,
            backtest_return REAL,
            correlation REAL,
            p_value REAL,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT,
            reason TEXT,
            UNIQUE(pair, profile)
        )
    ''')
    conn.commit()
    conn.close()

def save_analysis_results(results, profile_name):
    """Analiz sonuçlarını veritabanına kaydeder."""
    conn = sqlite3.connect(DATABASE_FILE)
    c = conn.cursor()
    
    # Mevcut profile ait eski kayıtları sil
    c.execute("DELETE FROM pairs WHERE profile = ?", (profile_name,))

    for result in results:
        backtest_return = result.get('backtest', {}).get('total_return_pct', 0)
        
        c.execute('''
            INSERT INTO pairs (
                pair, profile, quality_score, zscore, signal, leverage, 
                backtest_return, correlation, p_value, status, reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            '/'.join(result['pair']),
            profile_name,
            result.get('quality_score'),
            result.get('zscore'),
            result.get('signal'),
            result.get('leverage'),
            backtest_return,
            result.get('correlation'),
            result.get('p_value'),
            result.get('status'),
            result.get('reason')
        ))
    conn.commit()
    conn.close()

def get_all_pairs():
    """Tüm çiftleri veritabanından çeker."""
    conn = sqlite3.connect(DATABASE_FILE)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM pairs ORDER BY quality_score DESC")
    pairs = [dict(row) for row in c.fetchall()]
    conn.close()
    return pairs
