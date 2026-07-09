-- Migration 001 — Ajout d'une colonne created_at aux tables cni_recto/cni_verso.
--
-- Idempotente : réexécutable sans erreur ni perte de données grâce à
-- ADD COLUMN IF NOT EXISTS. DEFAULT now() renseigne automatiquement les
-- lignes existantes (elles prennent l'instant de la migration comme date de
-- création par défaut, faute d'information historique réelle).
--
-- Nécessaire à l'endpoint GET /stats (comptage des cartes créées aujourd'hui).
--
-- Application :
--   psql "$DATABASE_URL" -f db/migrations/001_add_created_at.sql

ALTER TABLE cni_recto ADD COLUMN IF NOT EXISTS created_at TIMESTAMP NOT NULL DEFAULT now();
ALTER TABLE cni_verso ADD COLUMN IF NOT EXISTS created_at TIMESTAMP NOT NULL DEFAULT now();
