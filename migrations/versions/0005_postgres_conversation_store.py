"""Move Agent history into the Harness 0.77 PostgreSQL schema.

Revision ID: 0005
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        LOCK TABLE conversations, agent_conversations, conversation_entries
        IN SHARE ROW EXCLUSIVE MODE
    """)
    # Provision the official tables in Alembic so the application needs no DDL privileges.
    op.execute("""
        CREATE TABLE agent_history_conv_messages (sha256 TEXT PRIMARY KEY, message TEXT NOT NULL)
    """)
    op.execute("""
        CREATE TABLE agent_history_conv_entries (
            id TEXT PRIMARY KEY,
            parent_id TEXT REFERENCES agent_history_conv_entries (id),
            kind TEXT NOT NULL,
            sha256 TEXT NOT NULL REFERENCES agent_history_conv_messages (sha256),
            root_id TEXT NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE agent_history_conv_records (
            conversation_id TEXT PRIMARY KEY,
            revision TEXT NOT NULL,
            head_id TEXT REFERENCES agent_history_conv_entries (id),
            scope TEXT,
            updated_at TIMESTAMPTZ NOT NULL,
            record TEXT NOT NULL,
            title TEXT,
            metadata TEXT
        )
    """)
    op.execute("""
        CREATE TABLE agent_history_conv_branches (
            conversation_id TEXT NOT NULL,
            entry_id TEXT NOT NULL REFERENCES agent_history_conv_entries (id),
            PRIMARY KEY (conversation_id, entry_id)
        )
    """)
    for table, name, columns in (
        ("entries", "parent", "parent_id"),
        ("entries", "sha256", "sha256"),
        ("records", "head", "head_id"),
        ("records", "scope", "scope, updated_at DESC"),
        ("records", "updated_at", "updated_at DESC"),
        ("branches", "entry", "entry_id"),
    ):
        op.execute(
            f"CREATE INDEX agent_history_conv_{table}_{name} ON agent_history_conv_{table} ({columns})"
        )

    # Reachable history only. The old store could retain entries after all of their records were deleted.
    op.execute("""
        CREATE TEMP TABLE afield_migrated_history ON COMMIT DROP AS
        WITH RECURSIVE tips AS (
            SELECT record_data->>'head_id' AS id FROM agent_conversations
            UNION
            SELECT jsonb_array_elements_text(record_data->'branches') FROM agent_conversations
        ), reachable(id) AS (
            SELECT id FROM tips WHERE id IS NOT NULL
            UNION
            SELECT entry.parent_id
            FROM conversation_entries AS entry JOIN reachable USING (id)
            WHERE entry.parent_id IS NOT NULL
        ), history(id, parent_id, root_id) AS (
            SELECT entry.id, entry.parent_id, entry.id
            FROM conversation_entries AS entry JOIN reachable USING (id)
            WHERE entry.parent_id IS NULL
            UNION ALL
            SELECT entry.id, entry.parent_id, history.root_id
            FROM conversation_entries AS entry JOIN reachable USING (id)
            JOIN history ON entry.parent_id = history.id
        )
        SELECT history.*, entry.message_data::text AS message,
               encode(sha256(convert_to(entry.message_data::text, 'UTF8')), 'hex') AS sha256
        FROM history JOIN conversation_entries AS entry USING (id)
    """)
    op.execute("""
        INSERT INTO agent_history_conv_messages (sha256, message)
        SELECT DISTINCT sha256, message FROM afield_migrated_history
    """)
    op.execute("""
        INSERT INTO agent_history_conv_entries (id, parent_id, kind, sha256, root_id)
        SELECT id, parent_id, 'message', sha256, root_id FROM afield_migrated_history
    """)
    op.execute("""
        INSERT INTO agent_history_conv_records (conversation_id, revision, head_id, scope, updated_at, record, title, metadata)
        SELECT id, revision, record_data->>'head_id', conversation_id, updated_at,
            ((record_data - 'title' - 'metadata') || jsonb_build_object('scope', conversation_id))::text,
            record_data->>'title', (NULLIF(record_data->'metadata', 'null'::jsonb))::text
        FROM agent_conversations
    """)
    op.execute("""
        INSERT INTO agent_history_conv_branches (conversation_id, entry_id)
        SELECT id, jsonb_array_elements_text(record_data->'branches') FROM agent_conversations
    """)
    # Older business databases can contain trips created before Agent histories were provisioned.
    op.execute("""
        WITH added AS (
            INSERT INTO agent_conversations (id, conversation_id, agent_key, scope, revision, updated_at, record_data)
            SELECT gen_random_uuid()::text, id, 'travel', id, gen_random_uuid()::text, updated_at, '{}'::jsonb
            FROM conversations ON CONFLICT (conversation_id, agent_key) DO NOTHING
            RETURNING id, conversation_id, revision, updated_at
        )
        INSERT INTO agent_history_conv_records (conversation_id, revision, scope, updated_at, record)
        SELECT id, revision, conversation_id, updated_at, jsonb_build_object(
            'conversation_id', id, 'head_id', NULL, 'scope', conversation_id,
            'revision', revision, 'updated_at', updated_at
        )::text FROM added
    """)
    op.execute("DROP TABLE afield_migrated_history")
    # A preceding migration in the same transaction may have queued deferred FK checks.
    op.execute("SET CONSTRAINTS fk_conversation_entries_parent IMMEDIATE")
    op.drop_table("conversation_entries")
    op.drop_index(
        "ix_agent_conversations_scope_recent", table_name="agent_conversations"
    )
    for column in ("scope", "revision", "record_data", "updated_at"):
        op.drop_column("agent_conversations", column)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE agent_conversations
            ADD COLUMN scope VARCHAR,
            ADD COLUMN revision VARCHAR,
            ADD COLUMN record_data JSONB,
            ADD COLUMN updated_at TIMESTAMPTZ
    """)
    op.execute("""
        CREATE INDEX ix_agent_conversations_scope_recent
        ON agent_conversations (scope, updated_at DESC, id)
    """)
    op.execute("""
        INSERT INTO agent_conversations (id, conversation_id, scope, revision, record_data, updated_at)
        SELECT conversation_id, scope, scope, revision,
            record::jsonb || jsonb_build_object('title', title, 'metadata', metadata::jsonb), updated_at
        FROM agent_history_conv_records
        ON CONFLICT (id) DO UPDATE SET
            scope = excluded.scope, revision = excluded.revision,
            record_data = excluded.record_data, updated_at = excluded.updated_at
    """)
    op.execute("""
        DELETE FROM agent_conversations WHERE record_data IS NULL
    """)
    for column in ("revision", "record_data", "updated_at"):
        op.alter_column("agent_conversations", column, nullable=False)
    op.execute("""
        CREATE TABLE conversation_entries (
            id VARCHAR PRIMARY KEY,
            parent_id VARCHAR,
            message_data JSONB NOT NULL,
            conversation_id VARCHAR NOT NULL,
            CONSTRAINT uq_conversation_entries_conversation_id_id UNIQUE (conversation_id, id),
            CONSTRAINT fk_conversation_entries_parent FOREIGN KEY (conversation_id, parent_id)
                REFERENCES conversation_entries (conversation_id, id) DEFERRABLE INITIALLY DEFERRED,
            CONSTRAINT fk_conversation_entries_conversation FOREIGN KEY (conversation_id)
                REFERENCES conversations (id) ON DELETE CASCADE
        )
    """)
    op.create_index(
        "ix_conversation_entries_parent_id", "conversation_entries", ["parent_id"]
    )
    op.execute("""
        WITH RECURSIVE tips AS (
            SELECT scope, head_id AS id FROM agent_history_conv_records
            UNION
            SELECT record.scope, branch.entry_id
            FROM agent_history_conv_branches AS branch JOIN agent_history_conv_records AS record USING (conversation_id)
        ), reachable(scope, id) AS (
            SELECT scope, id FROM tips WHERE id IS NOT NULL
            UNION
            SELECT reachable.scope, entry.parent_id
            FROM agent_history_conv_entries AS entry JOIN reachable USING (id)
            WHERE entry.parent_id IS NOT NULL
        )
        INSERT INTO conversation_entries (id, parent_id, message_data, conversation_id)
        SELECT entry.id, entry.parent_id, message.message::jsonb, reachable.scope
        FROM reachable JOIN agent_history_conv_entries AS entry USING (id)
        JOIN agent_history_conv_messages AS message USING (sha256)
    """)
    for table in ("branches", "records", "entries", "messages"):
        op.drop_table(f"agent_history_conv_{table}")
