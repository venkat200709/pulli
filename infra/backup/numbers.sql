select format('select %L, count(*), coalesce(sum(hashtextextended(t::text, 0)), 0) from %I t', tablename, tablename)
from pg_tables where schemaname = 'public' order by tablename \gexec
