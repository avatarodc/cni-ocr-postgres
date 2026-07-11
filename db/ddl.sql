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
