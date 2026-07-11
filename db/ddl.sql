-- Schéma PostgreSQL pour l'extraction OCR de la CNI sénégalaise.
-- Reprend telle quelle la structure imposée par le cahier des charges (§4),
-- plus une colonne additive (date_creation) nécessaire au tableau de bord du
-- frontend (statistiques "cartes ajoutées aujourd'hui") — n'existait pas dans
-- l'énoncé, ajoutée sans toucher aux colonnes demandées.

CREATE TABLE IF NOT EXISTS cni_recto (
    id                     SERIAL PRIMARY KEY,
    numero_cni             VARCHAR(20) UNIQUE NOT NULL,
    prenom                 VARCHAR(100),
    nom                    VARCHAR(100),
    sexe                   CHAR(1) CHECK (sexe IN ('M', 'F')),
    taille                 NUMERIC(3,2),
    lieu_naissance         VARCHAR(150),
    date_delivrance        DATE,
    date_expiration        DATE,
    centre_enregistrement  VARCHAR(150),
    adresse_domicile       TEXT,
    date_creation          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS cni_verso (
    id                SERIAL PRIMARY KEY,
    numero_cni        VARCHAR(20) NOT NULL REFERENCES cni_recto(numero_cni),
    code_pays         CHAR(3),
    numero_electeur   VARCHAR(30),
    region            VARCHAR(100),
    departement       VARCHAR(100),
    arrondissement    VARCHAR(100),
    commune           VARCHAR(100),
    lieu_vote         VARCHAR(150),
    bureau            VARCHAR(150),
    nin               VARCHAR(20),
    mrz_ligne1        VARCHAR(44),
    mrz_ligne2        VARCHAR(44),
    mrz_ligne3        VARCHAR(44),
    UNIQUE (numero_cni)
);

-- Migration idempotente : `CREATE TABLE IF NOT EXISTS` ci-dessus n'ajoute
-- date_creation que sur une base neuve — sur une base déjà créée avant
-- l'ajout de cette colonne (ex. par un coéquipier ayant cloné le projet
-- plus tôt), la table existe déjà et CREATE TABLE ne fait rien. Sans cette
-- ligne, relancer `python db/init_db.py` chez lui/elle ne corrige rien, et
-- toute requête touchant date_creation (GET /cni, GET /stats) échoue avec
-- une erreur PostgreSQL "column does not exist" — remontée par le
-- navigateur comme une erreur CORS trompeuse (un 500 non géré n'a pas les
-- en-têtes CORS, que CORS soit correctement configuré ou non).
ALTER TABLE cni_recto ADD COLUMN IF NOT EXISTS date_creation TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP;
