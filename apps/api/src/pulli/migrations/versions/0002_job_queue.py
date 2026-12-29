from importlib.resources import files

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    schema = files("procrastinate").joinpath("sql", "schema.sql").read_text()
    op.get_bind().connection.cursor().execute(schema)


def downgrade() -> None:
    op.execute("""
        do $$ declare item record; begin
            for item in select tablename from pg_tables where tablename like 'procrastinate%' loop
                execute format('drop table %I cascade', item.tablename);
            end loop;
            for item in select oid::regprocedure as name from pg_proc where proname like 'procrastinate%' loop
                execute format('drop function %s cascade', item.name);
            end loop;
            for item in select typname from pg_type
                where typname like 'procrastinate%' and typtype in ('e', 'c')
            loop
                execute format('drop type if exists %I cascade', item.typname);
            end loop;
        end $$
    """)
