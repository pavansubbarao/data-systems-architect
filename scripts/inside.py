#!/usr/bin/env python3
"""Stops the database INSIDE one call: within a statement, a stored function or a trigger chain.

wire_test.py uses this for --mode inside. It puts temporary triggers on every table of a local,
throwaway database. Each one counts, and one of them waits: before a statement starts to change a
table, and before each single row it changes. Only worker A's connections are stopped. Everything
is removed again before `observe` runs.

Redis needs no such mode: it runs each command and each script alone, so there is no gap inside.
Not covered: reads with no write after them, and tables the database user does not own.
"""
import shutil, subprocess, threading, time
from urllib.parse import urlparse, unquote

class Session:
    """One open command-line client. ask() returns the rows as lists of text."""
    def __init__(self, cmd, env, done):
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, bufsize=1); self.done, self.lock = done, threading.Lock()
    def ask(self, sql, raw=False):
        with self.lock:
            try: self.p.stdin.write((sql if raw else sql.strip().rstrip(";") + ";") + "\n" + self.done + "\n"); self.p.stdin.flush()
            except (BrokenPipeError, ValueError): pass
            out = []
            for line in self.p.stdout:
                line = line.rstrip("\n")
                if line == "gap-done": break
                out.append(line)
            else: raise RuntimeError("The database client stopped: " + " ".join(out)[:400])
        bad = [x for x in out if "ERROR" in x or "FATAL" in x]
        if bad: raise RuntimeError(bad[0][:400])
        return [x.split("\t") for x in out if x]
    def close(self):
        try: self.p.stdin.close()
        except OSError: pass
        self.p.kill(); self.p.wait()

class Postgres:
    tool = "psql"
    def __init__(self, url, env): self.s = Session(["psql", "-XAtqn", "-F", "\t", "-v", "ON_ERROR_STOP=0", url], env, "\\echo gap-done")
    def install(self):
        self.s.ask("""set client_min_messages=error; drop schema if exists gap_test cascade; create schema gap_test; grant usage on schema gap_test to public;
create function gap_test.stop() returns trigger language plpgsql as $f$
declare n int; old_name text := current_setting('application_name');
begin
  if exists(select 1 from pg_locks where locktype='advisory' and classid=771001 and objid=inet_client_port() and granted) then
    n := coalesce(nullif(current_setting('gap_test.n', true), ''), '0')::int; perform set_config('gap_test.n', (n+1)::text, false);
    if exists(select 1 from pg_locks where locktype='advisory' and classid=771002 and objid=n and granted and mode='ExclusiveLock')
       and not exists(select 1 from pg_locks where locktype='advisory' and classid=771002 and not granted) then
      perform set_config('application_name', case tg_level when 'ROW' then 'one row of ' else '' end || tg_table_name || '/' || lower(tg_op), false);
      perform pg_advisory_lock_shared(771002, n); perform pg_advisory_unlock_shared(771002, n); perform set_config('application_name', old_name, false);
    end if;
  end if;
  if tg_level = 'STATEMENT' then return null; elsif tg_op = 'DELETE' then return old; else return new; end if;
end $f$;
do $d$ declare r record; begin
  for r in select c.oid::regclass as t from pg_class c join pg_namespace n on n.oid=c.relnamespace
           where c.relkind in ('r','p') and not c.relispartition and n.nspname not in ('pg_catalog','information_schema','gap_test') and n.nspname not like 'pg\\_%' loop
    begin
      execute format('create trigger "0gap_s" before insert or update or delete on %s for each statement execute function gap_test.stop()', r.t);
      execute format('create trigger "0gap_r" before insert or update or delete on %s for each row execute function gap_test.stop()', r.t);
    exception when others then null; end;
  end loop; end $d$""")
        return int(self.s.ask("select count(*) from pg_trigger where tgname='0gap_s'")[0][0])
    def remove(self): self.s.ask("select pg_advisory_unlock_all(); set client_min_messages=error; drop schema if exists gap_test cascade")
    def stop_at(self, k): self.s.ask(f"select pg_advisory_lock(771002,{k})")
    def go(self, k): self.s.ask(f"select pg_advisory_unlock(771002,{k})")
    def mark(self, port): self.s.ask(f"select pg_advisory_lock(771001,{port})")
    def waiting(self):
        r = self.s.ask("select a.application_name, regexp_replace(left(a.query,300),'\\s+',' ','g') from pg_locks l join pg_stat_activity a on a.pid=l.pid where l.locktype='advisory' and l.classid=771002 and not l.granted limit 1")
        return tuple(r[0]) if r else None

class MySQL:
    """MySQL and MariaDB. They have row triggers only, so each stop is before one row is changed."""
    tool = "mysql"
    def __init__(self, url, env):
        u = urlparse(url); self.db = u.path.strip("/"); exe = shutil.which("mariadb") or "mysql"
        self.s = Session([exe, *(["--skip-ssl"] if "mariadb" in exe else ["--ssl-mode=DISABLED"]), "--force", "-NBn", "-h", u.hostname, "-P", str(u.port or 3306), "-u", unquote(u.username or "root"), self.db], {**env, "MYSQL_PWD": unquote(u.password or "")}, "select 'gap-done';")
        self.t = []
    def install(self):
        self.t = [r[0] for r in self.s.ask(f"select table_name from information_schema.tables where table_schema='{self.db}' and table_type='BASE TABLE'")]; self.remove(False)
        for i, t in enumerate(self.t):
            for op in ("insert", "update", "delete"): self._trigger(i, t, op)
        return len(self.t)
    def _trigger(self, i, t, op):
        body = (f"create trigger gap_{i}_{op} before {op} on `{t}` for each row begin "
                "if is_used_lock(concat('gap_who_', (select substring_index(host,':',-1) from information_schema.processlist where id=connection_id()))) is not null then "
                "set @gap_n = coalesce(@gap_n, -1) + 1; if is_used_lock(concat('gap_at_', @gap_n)) is not null and is_free_lock('gap_busy') then "
                "do get_lock('gap_busy', 0); do get_lock(concat('gap_at_', @gap_n), 3600); do release_lock(concat('gap_at_', @gap_n)); do release_lock('gap_busy'); end if; end if; end")
        self.s.ask(f"delimiter //\n{body}//\ndelimiter ;", raw=True)
    def remove(self, unlock=True):
        if unlock: self.s.ask("do release_all_locks()")
        for r in self.s.ask(f"select trigger_name from information_schema.triggers where trigger_schema='{self.db}' and trigger_name like 'gap\\_%'"): self.s.ask(f"drop trigger `{r[0]}`")
    def stop_at(self, k): self.s.ask(f"do get_lock('gap_at_{k}', 0)")
    def go(self, k): self.s.ask(f"do release_lock('gap_at_{k}')")
    def mark(self, port): self.s.ask(f"do get_lock('gap_who_{port}', 0)")
    def waiting(self):
        r = self.s.ask("select state, replace(left(info,300),'\\n',' ') from information_schema.processlist where state='User lock' and info is not null limit 1")
        return ("one row", r[0][1]) if r else None

def connect(url, env):
    kind = Postgres if url.startswith(("postgres://", "postgresql://")) else MySQL if url.startswith(("mysql://", "mariadb://")) else None
    if not kind: raise RuntimeError("--db must start with postgres:// or mysql://")
    if not (shutil.which(kind.tool) or (kind is MySQL and shutil.which("mariadb"))): raise RuntimeError(f"--mode inside needs the {kind.tool} command")
    return kind(url, env)

if __name__ == "__main__": print(__doc__)
