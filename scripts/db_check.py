#!/usr/bin/env python3
"""Ask a database which known traps it is standing in. It reads settings and catalogs, changes nothing.

    python db_check.py postgres://user@host:5432/db
    python db_check.py mysql://user:pw@host:3306/db        (also MariaDB)
    python db_check.py redis://host:6379
    python db_check.py kafka:server.properties             (or producer / consumer files)

Every rule comes from the vendor's documentation or a public failure report; see
references/platforms/. DANGER can lose data or stop writes. LOOK is a default that surprises
people: decide, do not just switch it. Exit code 0: no danger. 1: danger found. 2: could not check.

  --json     for programs        --all     also show the rules that passed
It needs psql, mariadb/mysql or redis-cli. Your data rows are never read, only names, sizes and
settings. Postgres and MySQL run in a read-only session with a 10-second limit per question.
"""
import argparse, json, os, shutil, subprocess, sys, urllib.parse as U

class Stop(Exception): pass
def sh(cmd, env=None):
    try: p = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env={**os.environ, **(env or {})})
    except FileNotFoundError: raise Stop(f"{cmd[0]} is not installed.")
    except subprocess.TimeoutExpired: raise Stop("The server did not answer in 60 seconds.")
    if p.returncode: raise Stop((p.stderr or p.stdout).strip()[:400])
    return p.stdout
MB = 1 << 20
# level, name, what it means, what to do
class Report:
    def __init__(self): self.rows = []
    def add(self, bad, level, name, found, why, do): self.rows.append(dict(level=level if bad else "ok", name=name, found=str(found), why=why, do=do))
    def skip(self, name, why): self.rows.append(dict(level="not checked", name=name, found="", why=why, do=""))

def postgres(url, r):
    env = {"PGOPTIONS": "-c default_transaction_read_only=on -c statement_timeout=10000 -c lock_timeout=1000", "PGCONNECT_TIMEOUT": "10"}
    def q(sql): return [l.split("\x1f") for l in sh(["psql", url, "-XqAt", "-F", "\x1f", "-v", "ON_ERROR_STOP=1", "-c", sql], env).splitlines() if l]
    s = dict(q("select name, setting from pg_settings"))
    def rule(name, sql, level, why, do, show=lambda x: ", ".join(" ".join(y) for y in x[:5]) + (f" and {len(x)-5} more" if len(x) > 5 else "")):
        try: x = q(sql)
        except Stop as e: return r.skip(name, str(e).splitlines()[0][:160])
        r.add(bool(x), level, name, show(x), why, do)
    r.add(s["fsync"] == "off", "DANGER", "fsync", s["fsync"], "A power cut can corrupt the whole database.", "Turn it on.")
    r.add(s["full_page_writes"] == "off", "DANGER", "full_page_writes", s["full_page_writes"], "A crash in the middle of a page write cannot be repaired.", "Turn it on.")
    r.add(s["synchronous_commit"] == "off", "LOOK", "synchronous_commit", s["synchronous_commit"], "COMMIT answers before the data is on disk. A crash loses the last moments.", "Keep it off only for data you can lose; it can be set per transaction.")
    r.add(s.get("data_checksums") == "off", "LOOK", "data_checksums", s.get("data_checksums"), "Silent disk damage is not noticed.", "Enable with pg_checksums during a stop, or at the next upgrade.")
    r.add(s["idle_in_transaction_session_timeout"] == "0", "LOOK", "idle_in_transaction_session_timeout", "0 (never)", "One forgotten open transaction keeps its locks and stops cleanup for everyone.", "Set about 60 seconds for application roles.")
    r.add(s["default_transaction_isolation"] == "read committed", "LOOK", "isolation level", s["default_transaction_isolation"], "Read, decide, write in the app can lose updates at this level.", "Use a condition in the write, FOR UPDATE, or serializable with retries. Test it with wire_test.py.")
    r.add(s.get("max_slot_wal_keep_size") == "-1", "LOOK", "max_slot_wal_keep_size", "-1 (no limit)", "A replication slot nobody reads keeps WAL until the disk is full.", "Set a limit, and alert on slot lag.")
    rule("slots nobody reads", "select slot_name, pg_size_pretty(pg_wal_lsn_diff(case when pg_is_in_recovery() then pg_last_wal_replay_lsn() else pg_current_wal_lsn() end, restart_lsn)) from pg_replication_slots where not active", "DANGER", "WAL is piling up for a reader that is gone.", "Restart the reader, or drop the slot once you know that nobody needs it.")
    rule("transaction IDs running out", "select datname, age(datfrozenxid)||' of 2000000000' from pg_database where age(datfrozenxid) > 500000000", "DANGER", "At about 2 billion the database stops taking writes.", "Find what blocks vacuum: long transactions, slots, prepared transactions.")
    rule("integer keys running out", "select schemaname||'.'||sequencename, round(100.0*last_value/ceil_v)||'% used' from (select ps.*, coalesce((select min(case a.atttypid when 'int2'::regtype then 32767 when 'int4'::regtype then 2147483647 else null end) from pg_depend d join pg_attribute a on a.attrelid=d.refobjid and a.attnum=d.refobjsubid where d.objid=format('%I.%I',ps.schemaname,ps.sequencename)::regclass and d.deptype in ('a','i') and d.classid='pg_class'::regclass), max_value) as ceil_v from pg_sequences ps) z where last_value > 0.6*ceil_v", "DANGER", "When the type is full, every insert fails. GitHub and Heroku have both been hit.", "Move to bigint now, including every column that points to this key.")
    rule("foreign key narrower than its key", "select c.conrelid::regclass||'.'||a.attname, format_type(a.atttypid,null)||' -> '||format_type(b.atttypid,null) from pg_constraint c join pg_attribute a on a.attrelid=c.conrelid and a.attnum=c.conkey[1] join pg_attribute b on b.attrelid=c.confrelid and b.attnum=c.confkey[1] join pg_type ta on ta.oid=a.atttypid join pg_type tb on tb.oid=b.atttypid where c.contype='f' and ta.typname in ('int2','int4') and tb.typname in ('int4','int8') and ta.typlen<tb.typlen", "DANGER", "The key can grow past what this column can hold; then writes fail.", "Widen the column before the key passes the limit.")
    rule("broken indexes", "select indexrelid::regclass from pg_index where not indisvalid", "DANGER", "A failed CREATE INDEX CONCURRENTLY left an index that costs writes, helps no query, and may not enforce UNIQUE for old rows.", "Drop it and build it again.")
    rule("tables without a primary key", "select c.oid::regclass from pg_class c join pg_namespace n on n.oid=c.relnamespace where c.relkind in ('r','p') and not c.relispartition and n.nspname not in ('pg_catalog','information_schema') and n.nspname not like 'pg_%' and not exists(select 1 from pg_index i where i.indrelid=c.oid and i.indisprimary)", "LOOK", "Duplicates cannot be refused, and logical replication cannot send updates or deletes without another identity.", "Add a key, or a unique rule that says what one row means.")
    rule("foreign keys without an index", "select c.conrelid::regclass, c.conname from pg_constraint c where c.contype='f' and not exists(select 1 from pg_index i where i.indrelid=c.conrelid and (i.indkey::int2[])[0:cardinality(c.conkey)-1] @> c.conkey)", "LOOK", "Each delete of a parent row scans the whole child table.", "Index the column, unless parents are never deleted.")
    rule("transactions open too long", "select pid, usename, state, date_trunc('second', now()-xact_start) from pg_stat_activity where xact_start < now()-interval '5 minutes' and backend_type='client backend'", "DANGER", "It holds locks and stops cleanup.", "Find who opened it. End it only when you know what it does.")
    rule("prepared transactions left behind", "select gid, date_trunc('second', now()-prepared) from pg_prepared_xacts where prepared < now()-interval '5 minutes'", "DANGER", "They keep their locks for ever, even after a restart.", "Ask the coordinator, then commit or roll back by hand.")
    rule("tables the planner knows nothing about", "select relid::regclass, pg_size_pretty(pg_relation_size(relid)) from pg_stat_user_tables where last_analyze is null and last_autoanalyze is null and pg_relation_size(relid) > 8*1024*1024", "LOOK", "Without statistics, plans can read far too much. This follows major upgrades.", "Run ANALYZE.")
    rule("replicas behind", "select application_name, state, replay_lag from pg_stat_replication where replay_lag > interval '10 seconds'", "LOOK", "Reads there are old, and a failover now loses writes unless replication is synchronous.", "Find the slow step. Do not send all of its reads to the primary at once.")
    r.add(s.get("wal_level") != "minimal" and s.get("synchronous_standby_names") == "" and bool(q("select 1 from pg_stat_replication limit 1")), "LOOK", "replication is asynchronous", "synchronous_standby_names is empty", "A failover can lose writes that users were told are saved.", "Decide how much loss is allowed, then choose.")
    if s["archive_mode"] == "off": r.add(True, "LOOK", "archive_mode", "off", "With only a nightly dump, up to a day can be lost.", "Fine when your provider keeps point-in-time backups. Restore one to be sure.")
    else: rule("WAL archiving fails", "select failed_count, last_failed_wal from pg_stat_archiver where last_failed_time > coalesce(last_archived_time, '-infinity')", "DANGER", "Backups are missing the newest changes, and the disk fills.", "Fix the archive command.")

def mysql(url, r):
    u = U.urlparse(url); exe = shutil.which("mariadb") or shutil.which("mysql") or "mysql"
    env = {"MYSQL_PWD": U.unquote(u.password or "")}
    def q(sql): return [l.split("\t") for l in sh([exe, "-h", u.hostname or "127.0.0.1", "-P", str(u.port or 3306), "-u", U.unquote(u.username or "root"), "-N", "-B", "-e", "set session transaction read only; " + sql], env).splitlines() if l]
    s = {k.lower(): v for k, v in q("show global variables")}
    def rule(name, sql, level, why, do):
        try: x = q(sql)
        except Stop as e: return r.skip(name, str(e).splitlines()[0][:160])
        r.add(bool(x), level, name, ", ".join(" ".join(y) for y in x[:5]) + (f" and {len(x)-5} more" if len(x) > 5 else ""), why, do)
    on = lambda k: s.get(k, "").upper() in ("ON", "1", "YES")
    f = s.get("innodb_flush_log_at_trx_commit"); r.add(f != "1", "DANGER", "innodb_flush_log_at_trx_commit", f, "COMMIT answers before the data is safe on disk; a crash can lose about a second.", "Set 1. Jepsen found that this matters in Galera clusters too.")
    if on("log_bin"): r.add(s.get("sync_binlog") != "1", "DANGER", "sync_binlog", s.get("sync_binlog"), "After a crash the replicas and the primary can disagree.", "Set 1.")
    else: r.add(True, "LOOK", "log_bin", "OFF", "No binary log: no point-in-time restore, no replicas, no change stream.", "Turn it on, unless a loss back to the last dump is fine.")
    mode = s.get("sql_mode", ""); r.add("STRICT" not in mode, "DANGER", "sql_mode", mode or "(empty)", "Values that do not fit are cut or changed, with only a warning.", "Add STRICT_TRANS_TABLES.")
    iso = s.get("transaction_isolation") or s.get("tx_isolation"); r.add(iso == "REPEATABLE-READ", "LOOK", "isolation level", iso, "Here this level still allows lost updates and changing reads (Jepsen, 2023).", "Lock with FOR UPDATE, put the condition in the write, or use serializable.")
    k = next((k for k in ("replica_preserve_commit_order", "slave_preserve_commit_order") if k in s), None); w = int(s.get("replica_parallel_workers") or s.get("slave_parallel_workers") or 0)
    if k: r.add(not on(k) and w > 1, "LOOK", k, s[k], "A replica with parallel workers can show a later change without an earlier one.", "Turn it on where order matters.")
    r.add(s.get("innodb_doublewrite", "ON").upper() in ("OFF", "0"), "DANGER", "innodb_doublewrite", s.get("innodb_doublewrite"), "A crash during a page write can damage the table.", "Turn it on, unless the storage promises whole-page writes.")
    r.add(s.get("innodb_rollback_on_timeout", "OFF").upper() == "OFF", "LOOK", "innodb_rollback_on_timeout", "OFF", "After a lock timeout only the last statement is undone; the transaction stays half done and open.", "Make the app roll back and retry on error 1205.")
    ty = "case data_type when 'tinyint' then 127 when 'smallint' then 32767 when 'mediumint' then 8388607 when 'int' then 2147483647 end * if(column_type like '%unsigned%',2,1)"
    skip = "table_schema not in ('mysql','sys','information_schema','performance_schema')"
    rule("integer keys running out", f"select concat(c.table_schema,'.',c.table_name,'.',c.column_name), concat(round(100*t.auto_increment/({ty.replace('data_type','c.data_type').replace('column_type','c.column_type')})),'% used') from information_schema.columns c join information_schema.tables t using(table_schema,table_name) where c.extra like '%auto_increment%' and c.data_type<>'bigint' and t.auto_increment > 0.6*({ty.replace('data_type','c.data_type').replace('column_type','c.column_type')})", "DANGER", "When the type is full, every insert fails. GitHub has been hit twice.", "Move to bigint now, including every column and lookup table that stores this key.")
    rule("tables without a primary key", f"select concat(t.table_schema,'.',t.table_name) from information_schema.tables t where t.{skip} and t.table_type='BASE TABLE' and not exists(select 1 from information_schema.table_constraints k where k.table_schema=t.table_schema and k.table_name=t.table_name and k.constraint_type='PRIMARY KEY')", "LOOK", "Row-based replicas can become extremely slow, and Galera needs a key.", "Add one.")
    rule("tables that are not InnoDB", f"select concat(table_schema,'.',table_name), engine from information_schema.tables where {skip} and table_type='BASE TABLE' and engine not in ('InnoDB','ndbcluster')", "DANGER", "Most other engines have no transactions: half of a change can stay after a failure.", "Convert, unless this was a choice.")
    rule("transactions open too long", "select trx_mysql_thread_id, trx_state, trx_started from information_schema.innodb_trx where trx_started < now() - interval 5 minute", "DANGER", "It holds locks and keeps old row versions alive.", "Find who opened it.")

def redis(url, r):
    base = ["redis-cli", "-u", url, "--no-auth-warning"]
    def info(sec): return dict(l.strip().split(":", 1) for l in sh([*base, "INFO", sec]).splitlines() if ":" in l)
    srv = info("server")
    if not srv: raise Stop("Redis did not answer INFO. Check the address and the password.")
    def cfg(k):
        l = sh([*base, "CONFIG", "GET", k]).splitlines(); return l[1] if len(l) > 1 else None
    aof, save, pol, mx = cfg("appendonly"), cfg("save"), cfg("maxmemory-policy"), cfg("maxmemory")
    if aof is None: r.skip("settings", "This service hides CONFIG. Read persistence and eviction in its console."); 
    else:
        r.add(aof == "no" and not save, "DANGER", "persistence", "none", "A restart empties it, and replicas then copy the empty primary.", "Turn on the append-only file, or treat everything here as a cache and stop automatic restarts of the primary.")
        r.add(aof == "no" and bool(save), "LOOK", "persistence", f"snapshots only ({save})", "A crash loses everything since the last snapshot.", "Turn on the append-only file for queues, locks and counters.")
        r.add(aof == "yes" and cfg("appendfsync") == "no", "LOOK", "appendfsync", "no", "The operating system decides when data reaches the disk.", "Use everysec, or always where each write counts.")
        r.add((pol or "").startswith("allkeys"), "LOOK", "maxmemory-policy", pol, "When memory is full it deletes ANY key, including locks, queues and dedup keys.", "Right for a pure cache. Give everything else its own server with noeviction.")
        r.add(mx == "0", "LOOK", "maxmemory", "0 (no limit)", "It grows until the system kills it.", "Set a limit below the memory of the machine.")
        rep = info("replication")
        if rep.get("role") == "master" and int(rep.get("connected_slaves", 0)): r.add(cfg("min-replicas-to-write") == "0", "LOOK", "min-replicas-to-write", "0", "A primary cut off from its replicas keeps taking writes that a failover will throw away.", "Set 1, with a small min-replicas-max-lag.")
    st = info("stats"); r.add(int(st.get("evicted_keys", 0)) > 0, "LOOK", "evicted keys", st.get("evicted_keys"), "Keys were already deleted to make room.", "Check whether any of them were more than a cache.")
    p = info("persistence"); r.add(p.get("rdb_last_bgsave_status") == "err" or p.get("aof_last_write_status") == "err", "DANGER", "last save", "failed", "What is in memory is not on disk.", "Look for a full disk or missing memory for the fork.")

def kafka(path, r):
    try: s = dict((k.strip(), v.strip()) for k, _, v in (l.partition("=") for l in open(path, encoding="utf-8") if "=" in l and l.strip()[:1] not in "#!"))
    except OSError as e: raise Stop(str(e))
    if any(k in s for k in ("process.roles", "broker.id", "node.id", "log.dirs", "zookeeper.connect")):
        rf, isr = int(s.get("default.replication.factor", 1)), int(s.get("min.insync.replicas", 1))
        r.add(rf < 3, "DANGER", "default.replication.factor", rf, "One lost disk can lose topics that were made without a factor.", "Use 3.")
        r.add(isr < 2, "DANGER", "min.insync.replicas", isr, "acks=all is met by the leader alone when the others are behind.", "Use 2 with three copies. Topics can override it, so check them too.")
        r.add(isr >= rf > 1, "DANGER", "min.insync.replicas equals the copies", f"{isr} of {rf}", "One broker down stops every write.", "Keep it one lower than the number of copies.")
        r.add(s.get("unclean.leader.election.enable", "false") == "true", "DANGER", "unclean.leader.election.enable", "true", "A copy that is behind can become leader; confirmed records disappear.", "Set false, unless being up matters more than the data.")
        r.add(s.get("auto.create.topics.enable", "true") == "true", "LOOK", "auto.create.topics.enable", "true", "A typing mistake becomes a new topic with default settings.", "Set false in production.")
        r.add(int(s.get("offsets.topic.replication.factor", 3)) < 3 or int(s.get("transaction.state.log.replication.factor", 3)) < 3, "DANGER", "copies of internal topics", "fewer than 3", "Losing one broker can lose the positions of consumers.", "Use 3.")
    if any(k in s for k in ("acks", "enable.idempotence", "key.serializer", "retries", "linger.ms")):
        r.add(s.get("acks", "all") not in ("all", "-1"), "DANGER", "acks", s.get("acks"), "Records that were confirmed can vanish in a failover.", "Use all.")
        r.add(s.get("enable.idempotence", "true") == "false", "LOOK", "enable.idempotence", "false", "Retries can write twice and out of order.", "Leave it on.")
    if any(k in s for k in ("group.id", "auto.offset.reset", "enable.auto.commit", "max.poll.records")):
        r.add(s.get("enable.auto.commit", "true") == "true", "LOOK", "enable.auto.commit", "true", "Positions are saved on a timer. If your code hands records to other threads, a crash can skip work.", "Commit after the work is done, and make the work safe to repeat.")
        r.add(s.get("auto.offset.reset", "latest") == "latest", "LOOK", "auto.offset.reset", "latest", "A group with no saved position skips everything already in the topic.", "Use earliest, or none so that it fails loudly.")
        r.add(s.get("isolation.level", "read_uncommitted") == "read_uncommitted", "LOOK", "isolation.level", "read_uncommitted", "Records of aborted transactions are delivered too.", "Use read_committed when producers use transactions.")
    if not r.rows: raise Stop("This file has no Kafka settings that I know.")

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("target"); p.add_argument("--json", action="store_true"); p.add_argument("--all", action="store_true"); o = p.parse_args(); r = Report()
    kind = o.target.split(":", 1)[0]; do = {"postgres": postgres, "postgresql": postgres, "mysql": mysql, "mariadb": mysql, "redis": redis, "rediss": redis, "kafka": lambda x, r: kafka(x[6:], r)}.get(kind)
    try:
        if not do: raise Stop("Start the address with postgres://, mysql://, redis:// or kafka:")
        do(o.target, r)
    except Stop as e: print(f"Not checked: {e}", file=sys.stderr); sys.exit(2)
    n = {l: sum(x["level"] == l for x in r.rows) for l in ("DANGER", "LOOK", "ok", "not checked")}
    if o.json: print(json.dumps(r.rows, indent=1))
    else:
        for l in ("DANGER", "LOOK", "not checked") + (("ok",) if o.all else ()):
            for x in r.rows:
                if x["level"] == l: print(f"{l:<7} {x['name']}: {x['found'] or x['why']}" + (f"\n        why  {x['why']}\n        do   {x['do']}" if x["do"] and l != "ok" else ""))
        print(f"\n{n['DANGER']} danger, {n['LOOK']} to look at, {n['ok']} fine, {n['not checked']} not checked. Settings only: races in your code need wire_test.py.")
    sys.exit(bool(n["DANGER"]))

if __name__ == "__main__": main()
