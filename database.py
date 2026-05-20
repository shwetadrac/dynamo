"""Database operations for DynaMo MVP"""
import sqlite3
import csv
from datetime import datetime
from typing import List, Dict, Optional


DB_PATH = "dynamo.db"


def get_connection():
    """Get a database connection"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize database with 3 tables"""
    conn = get_connection()
    cursor = conn.cursor()

    # Table 1: line_items
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS line_items (
            id INTEGER PRIMARY KEY,
            creative_id TEXT NOT NULL,
            creative_name TEXT NOT NULL,
            city TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('active', 'paused')),
            bid REAL NOT NULL,
            daily_budget REAL NOT NULL,
            manual_override TEXT CHECK(manual_override IN ('active', 'paused') OR manual_override IS NULL),
            override_until TEXT,
            override_reason TEXT
        )
    ''')

    # Table 2: transition_log
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS transition_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            line_item_id INTEGER NOT NULL,
            city TEXT NOT NULL,
            creative_name TEXT NOT NULL,
            old_state TEXT NOT NULL,
            new_state TEXT NOT NULL,
            reason TEXT NOT NULL,
            weather_temp REAL,
            weather_precip REAL,
            triggered_at TEXT NOT NULL,
            FOREIGN KEY (line_item_id) REFERENCES line_items (id)
        )
    ''')

    # Table 3: weather_cache
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS weather_cache (
            city TEXT PRIMARY KEY,
            temp_c REAL NOT NULL,
            precip_mm REAL NOT NULL,
            condition TEXT NOT NULL CHECK(condition IN ('hot', 'rainy', 'normal')),
            fetched_at TEXT NOT NULL
        )
    ''')

    conn.commit()
    conn.close()


def load_seed_data():
    """Load line items from CSV if database is empty"""
    conn = get_connection()
    cursor = conn.cursor()

    # Check if data already exists
    cursor.execute('SELECT COUNT(*) FROM line_items')
    count = cursor.fetchone()[0]

    if count == 0:
        # Load from CSV
        with open('line_items.csv', 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                cursor.execute('''
                    INSERT INTO line_items (id, creative_id, creative_name, city, state, bid, daily_budget)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (
                    int(row['id']),
                    row['creative_id'],
                    row['creative_name'],
                    row['city'],
                    row['state'],
                    float(row['bid']),
                    float(row['daily_budget'])
                ))

        conn.commit()
        print("✓ Loaded 12 line items from CSV")

    conn.close()


def get_all_line_items() -> List[Dict]:
    """Get all line items"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM line_items ORDER BY city, id')
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_line_item(item_id: int) -> Optional[Dict]:
    """Get a single line item by ID"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM line_items WHERE id = ?', (item_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def update_line_item_state(item_id: int, new_state: str, reason: str, weather_temp: float, weather_precip: float) -> bool:
    """Update line item state and log transition"""
    conn = get_connection()
    cursor = conn.cursor()

    # Get current item
    cursor.execute('SELECT * FROM line_items WHERE id = ?', (item_id,))
    item = dict(cursor.fetchone())
    old_state = item['state']

    # Only update if state actually changed
    if old_state == new_state:
        conn.close()
        return False

    # Update state
    cursor.execute('UPDATE line_items SET state = ? WHERE id = ?', (new_state, item_id))

    # Log transition
    cursor.execute('''
        INSERT INTO transition_log (line_item_id, city, creative_name, old_state, new_state, reason, weather_temp, weather_precip, triggered_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        item_id,
        item['city'],
        item['creative_name'],
        old_state,
        new_state,
        reason,
        weather_temp,
        weather_precip,
        datetime.utcnow().isoformat()
    ))

    conn.commit()
    conn.close()
    return True


def set_manual_override(item_id: int, override_state: Optional[str], reason: str = "Manual override by CMO"):
    """Set or clear manual override for a line item"""
    conn = get_connection()
    cursor = conn.cursor()

    if override_state in ['active', 'paused']:
        # Set override (24 hours from now)
        from datetime import timedelta
        override_until = (datetime.utcnow() + timedelta(hours=24)).isoformat()

        # Get the current item to know its city
        cursor.execute('SELECT * FROM line_items WHERE id = ?', (item_id,))
        current_item = dict(cursor.fetchone())
        old_state = current_item['state']

        # If forcing active, pause all other line items in the same city
        if override_state == 'active':
            cursor.execute('SELECT * FROM line_items WHERE city = ? AND id != ?', (current_item['city'], item_id))
            other_items = [dict(row) for row in cursor.fetchall()]

            for other in other_items:
                if other['state'] == 'active':
                    # Pause this item and clear any manual override
                    cursor.execute('''
                        UPDATE line_items
                        SET state = 'paused', manual_override = NULL, override_until = NULL, override_reason = NULL
                        WHERE id = ?
                    ''', (other['id'],))

                    # Build reason with override info if applicable
                    reason = f"Auto-paused due to manual activation of '{current_item['creative_name']}' in {current_item['city']}"
                    if other.get('manual_override'):
                        reason += f" (previous manual override cleared)"

                    # Log the auto-pause
                    cursor.execute('''
                        INSERT INTO transition_log (line_item_id, city, creative_name, old_state, new_state, reason, weather_temp, weather_precip, triggered_at)
                        VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, ?)
                    ''', (
                        other['id'],
                        other['city'],
                        other['creative_name'],
                        'active',
                        'paused',
                        reason,
                        datetime.utcnow().isoformat()
                    ))

        # Update the target item
        cursor.execute('''
            UPDATE line_items
            SET manual_override = ?, override_until = ?, override_reason = ?, state = ?
            WHERE id = ?
        ''', (override_state, override_until, reason, override_state, item_id))

        # Log the override
        cursor.execute('''
            INSERT INTO transition_log (line_item_id, city, creative_name, old_state, new_state, reason, weather_temp, weather_precip, triggered_at)
            VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, ?)
        ''', (
            item_id,
            current_item['city'],
            current_item['creative_name'],
            old_state,
            override_state,
            reason,
            datetime.utcnow().isoformat()
        ))

    else:
        # Clear override (auto mode)
        cursor.execute('''
            UPDATE line_items
            SET manual_override = NULL, override_until = NULL, override_reason = NULL
            WHERE id = ?
        ''', (item_id,))

        # Log the clearing
        cursor.execute('SELECT * FROM line_items WHERE id = ?', (item_id,))
        item = dict(cursor.fetchone())

        cursor.execute('''
            INSERT INTO transition_log (line_item_id, city, creative_name, old_state, new_state, reason, weather_temp, weather_precip, triggered_at)
            VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, ?)
        ''', (
            item_id,
            item['city'],
            item['creative_name'],
            item['state'],
            item['state'],
            reason,
            datetime.utcnow().isoformat()
        ))

    conn.commit()
    conn.close()


def get_recent_logs(limit: int = 50, city: str = None, creative: str = None, date_from: str = None, date_to: str = None, offset: int = 0) -> List[Dict]:
    """Get recent transition logs with optional filters"""
    conn = get_connection()
    cursor = conn.cursor()

    query = 'SELECT * FROM transition_log WHERE 1=1'
    params = []

    if city:
        query += ' AND city = ?'
        params.append(city)

    if creative:
        query += ' AND creative_name = ?'
        params.append(creative)

    if date_from:
        query += ' AND triggered_at >= ?'
        params.append(date_from)

    if date_to:
        query += ' AND triggered_at <= ?'
        params.append(date_to)

    query += ' ORDER BY triggered_at DESC LIMIT ? OFFSET ?'
    params.append(limit)
    params.append(offset)

    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def count_logs(city: str = None, creative: str = None, date_from: str = None, date_to: str = None) -> int:
    """Count total transition logs matching filters"""
    conn = get_connection()
    cursor = conn.cursor()

    query = 'SELECT COUNT(*) as total FROM transition_log WHERE 1=1'
    params = []

    if city:
        query += ' AND city = ?'
        params.append(city)

    if creative:
        query += ' AND creative_name = ?'
        params.append(creative)

    if date_from:
        query += ' AND triggered_at >= ?'
        params.append(date_from)

    if date_to:
        query += ' AND triggered_at <= ?'
        params.append(date_to)

    cursor.execute(query, params)
    total = cursor.fetchone()['total']
    conn.close()
    return total


def get_analytics_summary() -> Dict:
    """Get analytics summary for dashboard"""
    conn = get_connection()
    cursor = conn.cursor()

    # Total transitions
    cursor.execute('SELECT COUNT(*) as total FROM transition_log')
    total_transitions = cursor.fetchone()['total']

    # Transitions by city
    cursor.execute('''
        SELECT city, COUNT(*) as count
        FROM transition_log
        GROUP BY city
        ORDER BY count DESC
    ''')
    by_city = [dict(row) for row in cursor.fetchall()]

    # Transitions by creative
    cursor.execute('''
        SELECT creative_name, COUNT(*) as count
        FROM transition_log
        GROUP BY creative_name
        ORDER BY count DESC
    ''')
    by_creative = [dict(row) for row in cursor.fetchall()]

    # Current state distribution
    cursor.execute('''
        SELECT state, COUNT(*) as count
        FROM line_items
        GROUP BY state
    ''')
    state_dist = {row['state']: row['count'] for row in cursor.fetchall()}

    # Transitions over time (last 24 hours, grouped by hour)
    cursor.execute('''
        SELECT
            strftime('%Y-%m-%d %H:00:00', triggered_at) as hour,
            COUNT(*) as count
        FROM transition_log
        WHERE triggered_at >= datetime('now', '-24 hours')
        GROUP BY hour
        ORDER BY hour
    ''')
    by_hour = [dict(row) for row in cursor.fetchall()]

    # Weather condition distribution
    cursor.execute('''
        SELECT condition, COUNT(*) as count
        FROM weather_cache
        GROUP BY condition
    ''')
    weather_dist = {row['condition']: row['count'] for row in cursor.fetchall()}

    conn.close()

    return {
        'total_transitions': total_transitions,
        'by_city': by_city,
        'by_creative': by_creative,
        'state_distribution': state_dist,
        'transitions_by_hour': by_hour,
        'weather_distribution': weather_dist
    }


def update_weather_cache(city: str, temp_c: float, precip_mm: float, condition: str):
    """Update weather cache for a city"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT OR REPLACE INTO weather_cache (city, temp_c, precip_mm, condition, fetched_at)
        VALUES (?, ?, ?, ?, ?)
    ''', (city, temp_c, precip_mm, condition, datetime.utcnow().isoformat()))
    conn.commit()
    conn.close()


def get_weather_cache() -> Dict[str, Dict]:
    """Get all cached weather"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM weather_cache')
    rows = cursor.fetchall()
    conn.close()
    return {row['city']: dict(row) for row in rows}


def clear_all_overrides():
    """Clear all manual overrides (utility function)"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('UPDATE line_items SET manual_override = NULL, override_until = NULL, override_reason = NULL')
    conn.commit()
    conn.close()
