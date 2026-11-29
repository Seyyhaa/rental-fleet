from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
CREATE TABLE places (
    code text PRIMARY KEY, name_km text NOT NULL, name_en text NOT NULL,
    province_code text, district_code text, source text NOT NULL, source_date date NOT NULL,
    refreshed_at timestamptz NOT NULL DEFAULT now(), fixture boolean NOT NULL
);
CREATE TABLE branches (
    id text PRIMARY KEY, tenant_id text NOT NULL, name text NOT NULL,
    place_code text NOT NULL REFERENCES places(code), address text NOT NULL
);
CREATE INDEX branches_tenant ON branches (tenant_id);
CREATE TABLE bikes (
    id text PRIMARY KEY, tenant_id text NOT NULL, branch_id text NOT NULL REFERENCES branches(id),
    name text NOT NULL, registration text NOT NULL, kind text NOT NULL CHECK (kind IN ('scooter','motorbike','bicycle')),
    daily_minor integer NOT NULL CHECK (daily_minor>0), deposit_minor integer NOT NULL CHECK (deposit_minor>=0),
    currency text NOT NULL CHECK (currency IN ('USD','KHR')), terms text NOT NULL,
    published boolean NOT NULL DEFAULT false, images jsonb NOT NULL DEFAULT '[]',
    UNIQUE (tenant_id, registration)
);
CREATE INDEX bikes_tenant ON bikes (tenant_id);
CREATE INDEX bikes_search ON bikes (kind, currency, daily_minor) WHERE published;
    """)


def downgrade():
    op.execute("DROP TABLE bikes, branches, places")
