-- 2026-12-01 cleanup: board, projects, chats and pulse were removed from the site.
-- A full export taken before this migration is in backups/collinslab-20261201-151541.sql.
DROP TABLE IF EXISTS cards;
DROP TABLE IF EXISTS columns;
DROP TABLE IF EXISTS projects;
DROP TABLE IF EXISTS chats;
DROP INDEX IF EXISTS pulse_kind;
DROP TABLE IF EXISTS pulse;
