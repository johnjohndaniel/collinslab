-- Home page data written by tools/status.py: one JSON row per key ('status', 'artifacts').
CREATE TABLE IF NOT EXISTS kv (
  key        TEXT PRIMARY KEY,
  data       TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
