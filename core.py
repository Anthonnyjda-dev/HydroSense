"""Regras de medicao e armazenamento. Sem dependencias externas."""
import json
import math
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

LOCAL = timezone(timedelta(hours=-3))  # Aracaju
DEFAULT = {'capacity': 1000.0, 'full': 25.0, 'empty': 125.0, 'low_threshold': 30.0, 'revision': 1}


def validate_config(c):
    for key in ('capacity', 'full', 'empty'):
        if isinstance(c[key], bool) or not math.isfinite(float(c[key])):
            raise ValueError('Valores devem ser numeros finitos.')
    if not 1 <= float(c['capacity']) <= 1000000:
        raise ValueError('Capacidade deve estar entre 1 e 1.000.000 litros.')
    if not 2 <= float(c['full']) < float(c['empty']) <= 400:
        raise ValueError('Use 2 <= distancia cheia < distancia vazia <= 400 cm.')
    threshold = c.get('low_threshold', 30.0)
    if isinstance(threshold, bool) or not math.isfinite(float(threshold)) or not 1 <= float(threshold) <= 99:
        raise ValueError('Limite de alerta deve estar entre 1% e 99%.')


def level(distance, config):
    if distance is None:
        return None, None, 'SEM_ECO'
    if not isinstance(distance, (float, int)) or isinstance(distance, bool) or not math.isfinite(distance):
        raise ValueError('Distancia invalida.')
    if distance > config['empty']:
        return None, None, 'ACIMA_LIMITE_DISTANCIA'
    if distance < config['full']:
        return None, None, 'ABAIXO_LIMITE_DISTANCIA'
    percent = 100 * (config['empty'] - distance) / (config['empty'] - config['full'])
    liters = percent * config['capacity'] / 100
    status = 'CRITICO' if percent <= min(15, config.get('low_threshold', 30.0)) else 'BAIXO' if percent <= config.get('low_threshold', 30.0) else 'NORMAL'
    return percent, liters, status


def period_bounds(kind, anchor):
    if kind == 'Dia':
        start, end = anchor, anchor + timedelta(days=1)
    elif kind == 'Semana':
        start = anchor - timedelta(days=anchor.weekday())
        end = start + timedelta(days=7)
    elif kind == 'Mes':
        start = anchor.replace(day=1)
        end = date(start.year + 1, 1, 1) if start.month == 12 else date(start.year, start.month + 1, 1)
    elif kind == 'Ano':
        start, end = date(anchor.year, 1, 1), date(anchor.year + 1, 1, 1)
    else:
        raise ValueError('Periodo desconhecido.')
    return datetime.combine(start, time.min, LOCAL), datetime.combine(end, time.min, LOCAL)


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript('''
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS readings(
                  id INTEGER PRIMARY KEY, timestamp REAL NOT NULL,
                  boot TEXT NOT NULL, seq INTEGER NOT NULL, distance REAL,
                  percent REAL, liters REAL, status TEXT NOT NULL,
                  consumption REAL NOT NULL, revision INTEGER NOT NULL,
                  UNIQUE(boot,seq));
                CREATE INDEX IF NOT EXISTS readings_time ON readings(timestamp);
            ''')
            db.execute('INSERT OR IGNORE INTO settings VALUES (?,?)', ('config', json.dumps(DEFAULT)))

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def config(self):
        with self.connect() as db:
            return {**DEFAULT, **json.loads(db.execute("SELECT value FROM settings WHERE key='config'").fetchone()[0])}

    def set_config(self, capacity, full, empty, low_threshold=None):
        if low_threshold is None:
            low_threshold = self.config()['low_threshold']
        c = dict(capacity=float(capacity), full=float(full), empty=float(empty), low_threshold=float(low_threshold))
        validate_config(c)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            old = {**DEFAULT, **json.loads(db.execute("SELECT value FROM settings WHERE key='config'").fetchone()[0])}
            if all(c[k] == old[k] for k in c):
                return old
            c['revision'] = old['revision'] + 1
            db.execute("UPDATE settings SET value=? WHERE key='config'", (json.dumps(c),))
            db.execute("DELETE FROM settings WHERE key='baseline'")
        return c

    def ingest(self, msg, now=None):
        now = datetime.now(timezone.utc).timestamp() if now is None else float(now)
        boot, seq = msg.get('boot'), msg.get('seq')
        if not isinstance(boot, str) or not 1 <= len(boot) <= 80 or type(seq) is not int or seq < 0:
            raise ValueError('Identificacao da leitura invalida.')
        distance = msg.get('distance')
        if distance is not None:
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or not math.isfinite(distance):
                raise ValueError('Distancia invalida.')
            distance = round(distance, 1)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            last_seq = db.execute('SELECT MAX(seq) FROM readings WHERE boot=?', (boot,)).fetchone()[0]
            if last_seq is not None and seq <= last_seq:
                return False
            c = {**DEFAULT, **json.loads(db.execute("SELECT value FROM settings WHERE key='config'").fetchone()[0])}
            percent, liters, status = level(distance, c)
            if msg.get('revision') != c['revision']:
                percent, liters, status = None, None, 'CONFIG_PENDENTE'
            row = db.execute("SELECT value FROM settings WHERE key='baseline'").fetchone()
            baseline = json.loads(row[0]) if row else None
            consumption = 0.0
            valid = liters is not None
            # Um intervalo sem cobertura, reinicio, troca de calibracao ou falha reinicia a referencia.
            same = (valid and baseline and baseline['boot'] == boot
                    and baseline['revision'] == c['revision']
                    and 0 <= now - baseline['last_seen'] <= 25)
            if not valid:
                baseline = None
            elif not same:
                baseline = dict(distance=distance, boot=boot, revision=c['revision'], last_seen=now)
            else:
                delta = distance - baseline['distance']
                if abs(delta) >= 1.0:  # 1 cm: banda de ruido, ajustavel apos calibracao fisica
                    if delta > 0:
                        consumption = delta / (c['empty'] - c['full']) * c['capacity']
                    baseline['distance'] = distance
                baseline['last_seen'] = now
            db.execute('''INSERT INTO readings(timestamp,boot,seq,distance,percent,liters,status,consumption,revision)
                VALUES (?,?,?,?,?,?,?,?,?)''', (now, boot, seq, distance, percent, liters, status, consumption, c['revision']))
            if baseline:
                db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)', ('baseline', json.dumps(baseline)))
            else:
                db.execute("DELETE FROM settings WHERE key='baseline'")
        return True

    def latest(self):
        with self.connect() as db:
            row = db.execute('SELECT * FROM readings ORDER BY timestamp DESC,id DESC LIMIT 1').fetchone()
            return dict(row) if row else None

    def rows(self, start, end):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM readings WHERE timestamp>=? AND timestamp<? ORDER BY timestamp,id',
                                               (start.timestamp(), end.timestamp()))]


def demo_rows(start, end, config):
    """Historico ficticio separado: nunca escreve no banco de leituras."""
    rows = []
    day = start
    while day < end:
        fraction = 0.12 + (day.date().toordinal() % 9) * 0.015
        rows.append(dict(timestamp=(day + timedelta(hours=12)).timestamp(),
                         consumption=round(config['capacity'] * fraction, 2), status='DEMONSTRACAO'))
        day += timedelta(days=1)
    return rows
