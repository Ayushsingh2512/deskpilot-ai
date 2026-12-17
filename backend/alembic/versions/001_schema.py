from alembic import op

revision = "001_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    statements = [
        "CREATE EXTENSION IF NOT EXISTS vector",
        """CREATE TABLE departments (
            id text PRIMARY KEY, name text UNIQUE NOT NULL
        )""",
        """CREATE TABLE employees (
            id text PRIMARY KEY CHECK (id ~ '^E[0-9]{3}$'),
            full_name text NOT NULL, department_id text NOT NULL REFERENCES departments(id),
            designation text NOT NULL, manager_id text REFERENCES employees(id),
            email text UNIQUE NOT NULL, phone text UNIQUE NOT NULL, joining_date date NOT NULL,
            location text NOT NULL, status text NOT NULL CHECK (status IN ('active', 'inactive')),
            CHECK (id <> manager_id)
        )""",
        "CREATE INDEX employees_department_idx ON employees(department_id)",
        "CREATE INDEX employees_manager_idx ON employees(manager_id)",
        """CREATE TABLE leave_balances (
            employee_id text NOT NULL REFERENCES employees(id), leave_type text NOT NULL,
            entitlement integer NOT NULL CHECK (entitlement >= 0),
            used integer NOT NULL CHECK (used BETWEEN 0 AND entitlement),
            remaining integer GENERATED ALWAYS AS (entitlement - used) STORED,
            PRIMARY KEY (employee_id, leave_type)
        )""",
        """CREATE TABLE leave_requests (
            id text PRIMARY KEY, employee_id text NOT NULL, leave_type text NOT NULL,
            start_date date NOT NULL, end_date date NOT NULL CHECK (end_date >= start_date),
            status text NOT NULL CHECK (status IN ('approved', 'pending', 'declined')),
            FOREIGN KEY (employee_id, leave_type) REFERENCES leave_balances(employee_id, leave_type)
        )""",
        "CREATE INDEX leave_requests_employee_idx ON leave_requests(employee_id, start_date DESC)",
        """CREATE TABLE assigned_assets (
            asset_tag text PRIMARY KEY, employee_id text NOT NULL REFERENCES employees(id),
            kind text NOT NULL, model text NOT NULL, assigned_on date NOT NULL
        )""",
        "CREATE INDEX assigned_assets_employee_idx ON assigned_assets(employee_id)",
        """CREATE TABLE tickets (
            number bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            employee_id text NOT NULL REFERENCES employees(id),
            request_id uuid NOT NULL, category text NOT NULL
                CHECK (category IN ('VPN', 'Hardware', 'Account', 'General')),
            title varchar(120) NOT NULL, description varchar(600) NOT NULL,
            priority text NOT NULL DEFAULT 'normal' CHECK (priority IN ('normal', 'high')),
            status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'in progress', 'closed')),
            created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (employee_id, request_id)
        )""",
        "CREATE INDEX tickets_employee_idx ON tickets(employee_id, created_at DESC)",
        """CREATE TABLE policy_documents (
            id text PRIMARY KEY, title text NOT NULL, version text NOT NULL,
            department text NOT NULL CHECK (department IN ('HR', 'IT')),
            effective_date date NOT NULL, content_hash text NOT NULL, index_signature text NOT NULL,
            body text NOT NULL
        )""",
        """CREATE TABLE policy_chunks (
            id text PRIMARY KEY, document_id text NOT NULL REFERENCES policy_documents(id)
                ON DELETE CASCADE, ordinal integer NOT NULL CHECK (ordinal >= 0),
            section text NOT NULL, content text NOT NULL, embedding vector(768) NOT NULL,
            UNIQUE (document_id, ordinal)
        )""",
        "CREATE INDEX policy_chunks_embedding_idx ON policy_chunks USING hnsw (embedding vector_cosine_ops)",
    ]
    for statement in statements:
        op.execute(statement)


def downgrade() -> None:
    for table in (
        "policy_chunks",
        "policy_documents",
        "tickets",
        "assigned_assets",
        "leave_requests",
        "leave_balances",
        "employees",
        "departments",
    ):
        op.drop_table(table)
