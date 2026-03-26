-- =============================================================================
-- ACL Vector Database -- Schema Initialization
-- =============================================================================
-- Two-role architecture:
--   acl_admin : table owner, full privileges, bypasses RLS
--   app_user  : application role, subject to Row-Level Security on vectors
--
-- Defense-in-depth: FastAPI middleware enforces access at the API layer;
-- PostgreSQL RLS enforces access at the database layer via the session
-- variable `app.current_user_facets`.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 1. Extensions
-- ---------------------------------------------------------------------------
-- pgvector provides the `vector` type for high-dimensional embeddings.
CREATE EXTENSION IF NOT EXISTS vector;

-- ---------------------------------------------------------------------------
-- 2. Core Tables
-- ---------------------------------------------------------------------------

-- Users: application-level accounts (NOT database roles).
-- Passwords are stored as bcrypt/argon2 hashes -- never plaintext.
CREATE TABLE users (
    id            SERIAL        PRIMARY KEY,
    username      VARCHAR(255)  UNIQUE NOT NULL,
    password_hash VARCHAR(255)  NOT NULL,
    is_active     BOOLEAN       DEFAULT true,
    created_at    TIMESTAMPTZ   DEFAULT now()
);

-- Roles: logical groupings that control which facets a user can access.
CREATE TABLE roles (
    id          SERIAL        PRIMARY KEY,
    name        VARCHAR(100)  UNIQUE NOT NULL,
    description TEXT,
    created_at  TIMESTAMPTZ   DEFAULT now()
);

-- User-Role mapping: many-to-many join table.
-- Cascade on delete so removing a user or role cleans up memberships.
CREATE TABLE user_roles (
    user_id  INT NOT NULL REFERENCES users(id)  ON DELETE CASCADE,
    role_id  INT NOT NULL REFERENCES roles(id)   ON DELETE CASCADE,
    PRIMARY KEY (user_id, role_id)
);

-- Facets: fine-grained access labels attached to vectors.
-- Each vector belongs to exactly one facet; users reach vectors through
-- the chain: user -> user_roles -> role_facets -> facet -> vectors.
CREATE TABLE facets (
    id          SERIAL        PRIMARY KEY,
    name        VARCHAR(100)  UNIQUE NOT NULL,
    description TEXT,
    created_at  TIMESTAMPTZ   DEFAULT now()
);

-- Role-Facet mapping: many-to-many join table.
-- RESTRICT on facet delete prevents orphaning vectors that reference
-- a facet still linked to roles.
CREATE TABLE role_facets (
    role_id   INT NOT NULL REFERENCES roles(id)  ON DELETE CASCADE,
    facet_id  INT NOT NULL REFERENCES facets(id)  ON DELETE RESTRICT,
    PRIMARY KEY (role_id, facet_id)
);

-- Vectors: the core embedding store.
-- embedding  : 1536-dimensional vector (OpenAI ada-002 / text-embedding-3-small).
-- facet_id   : determines who can see this row via RLS.
-- RESTRICT on facet delete so we never lose the ACL anchor for existing vectors.
CREATE TABLE vectors (
    id            SERIAL          PRIMARY KEY,
    facet_id      INT             NOT NULL REFERENCES facets(id) ON DELETE RESTRICT,
    embedding     vector(1536)    NOT NULL,
    content_text  TEXT            NOT NULL,
    source_label  VARCHAR(255),
    created_at    TIMESTAMPTZ     DEFAULT now()
);

-- Audit log: immutable record of user actions for compliance and debugging.
-- user_id is nullable to capture system-level events (e.g., migrations).
CREATE TABLE audit_log (
    id             SERIAL        PRIMARY KEY,
    user_id        INT           REFERENCES users(id),
    action         VARCHAR(50)   NOT NULL,
    resource_type  VARCHAR(50),
    resource_id    INT,
    ip_address     INET,
    details        JSONB,
    timestamp      TIMESTAMPTZ   DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- 3. Indexes
-- ---------------------------------------------------------------------------
-- B-tree on vectors.facet_id: speeds up the RLS policy check and facet-based
-- filtering during similarity search.
CREATE INDEX idx_vectors_facet_id ON vectors (facet_id);

-- B-tree on audit_log.timestamp: supports time-range queries on the log.
CREATE INDEX idx_audit_log_timestamp ON audit_log (timestamp);

-- B-tree on audit_log.user_id: supports per-user audit lookups.
CREATE INDEX idx_audit_log_user_id ON audit_log (user_id);

-- NOTE: Partial HNSW indexes (one per facet) are created by the data generation
-- script after bulk insert.  Building HNSW indexes after loading is significantly
-- faster than indexing during row-by-row inserts.

-- ---------------------------------------------------------------------------
-- 4. Row-Level Security on vectors
-- ---------------------------------------------------------------------------
-- RLS ensures that even if a SQL injection or application bug bypasses the
-- API layer, the database itself will not return unauthorized rows.
--
-- The policy reads `app.current_user_facets`, a comma-separated list of
-- facet IDs set per-session by the API before executing queries:
--     SET LOCAL app.current_user_facets = '1,3,7';
--
-- FORCE ensures RLS applies even to the table owner (acl_admin) when
-- connected through the application path -- belt-and-suspenders.
ALTER TABLE vectors ENABLE ROW LEVEL SECURITY;
ALTER TABLE vectors FORCE ROW LEVEL SECURITY;

CREATE POLICY vectors_acl ON vectors
    FOR ALL
    USING (
        facet_id = ANY(
            string_to_array(
                current_setting('app.current_user_facets', true),
                ','
            )::int[]
        )
    );

-- ---------------------------------------------------------------------------
-- 5. Application Database Role (app_user)
-- ---------------------------------------------------------------------------
-- app_user is the role the FastAPI backend connects as.  It has the minimum
-- privileges needed to serve the API.  The acl_admin role owns the tables
-- and can perform DDL, migrations, and administrative queries.

-- The app_user role is created by the 00-roles.sh entrypoint script using
-- an environment variable for the password (see db/00-roles.sh).

-- DML grants -- full CRUD on admin-managed tables, no DDL at all.
GRANT SELECT, INSERT, DELETE ON users TO app_user;
GRANT UPDATE (password_hash, is_active) ON users TO app_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON roles, user_roles, facets, role_facets TO app_user;
GRANT SELECT, INSERT ON vectors TO app_user;
GRANT INSERT, SELECT ON audit_log TO app_user;

-- Sequence grants so app_user can use SERIAL / GENERATED columns.
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO app_user;

-- ---------------------------------------------------------------------------
-- 6. Seed Data
-- ---------------------------------------------------------------------------

-- 6a. Roles
INSERT INTO roles (name, description) VALUES
    ('admin',    'Full access to all facets and administrative functions'),
    ('sales',    'Access to customer-facing data and feedback'),
    ('engineer', 'Access to codebase documentation and technical resources'),
    ('analyst',  'Access to financial reports and analytical datasets');

-- 6b. Facets
INSERT INTO facets (name, description) VALUES
    ('customer_feedback',  'Customer surveys, support tickets, and NPS data'),
    ('codebase_docs',      'Internal code documentation, architecture diagrams, and READMEs'),
    ('financial_reports',  'Quarterly earnings, budgets, and financial forecasts'),
    ('hr_records',         'Employee records, performance reviews, and HR policies');

-- 6c. Role-Facet mappings
-- admin gets access to every facet.
INSERT INTO role_facets (role_id, facet_id)
SELECT r.id, f.id
FROM roles r, facets f
WHERE r.name = 'admin';

-- sales -> customer_feedback
INSERT INTO role_facets (role_id, facet_id)
SELECT r.id, f.id
FROM roles r, facets f
WHERE r.name = 'sales' AND f.name = 'customer_feedback';

-- engineer -> codebase_docs
INSERT INTO role_facets (role_id, facet_id)
SELECT r.id, f.id
FROM roles r, facets f
WHERE r.name = 'engineer' AND f.name = 'codebase_docs';

-- analyst -> financial_reports
INSERT INTO role_facets (role_id, facet_id)
SELECT r.id, f.id
FROM roles r, facets f
WHERE r.name = 'analyst' AND f.name = 'financial_reports';
