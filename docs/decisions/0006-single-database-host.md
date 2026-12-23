# Decision 0006: the database stacks run on one host, and every entry point enforces it

**Date:** 2026-11-23 · **Status:** active · **Decided by:** the author

## What happened

The project storage is shared and mounted on several hosts. Work moved from alu17 to alu15, and both
machines ended up with their own copy of both compose stacks, each with `restart: unless-stopped`.
After the hosts restarted on 2026-11-02, both brought both stacks back:

| Container | alu15 | alu17 |
|---|---|---|
| `asd_adar_postgres` (published database) | started 04:30 | started 04:48 |
| `asd_adar_postgres_test` (scratch) | crash-looping | crash-looping |

alu17's production server started 18 minutes after alu15's and ran crash recovery on a data
directory that alu15's server was using, because Postgres's `postmaster.pid` lock cannot see a
process on another host. The two then ran on the published database for three weeks. The
scratch database, with two servers of different minor versions (16.15 and 16.11) on it, was
left with `PANIC: could not locate a valid checkpoint record` and restarted about 30,000 times
on each host.

It is the same failure as the September incident with alu18, recorded in the project notes,
arrived at by a different route.

## What was checked before acting

- No other host holds a container on either data directory. alu14 and alu16 have none; alu18 has
  two stopped containers mounted on the archive repository, not this one.
- The published database came through. The database was idle, so the two servers barely wrote
  (the WAL position moved by a few hundred bytes), and after consolidation all 42 oracle
  annotations and 17 artifact checksums agree, and a read-only scan reads all 48 tables and
  8,439,993 rows without error, with `default_transaction_read_only` enforced at the server.

## Decision

alu17 keeps both stacks. It was the documented production host and colleagues' scripts point at
it. On alu15 the four containers had their restart policy set to `no` and were stopped with
`docker kill`, never `docker stop`: a clean shutdown flushes that server's stale buffers and
writes a checkpoint over the live server's state, which is the one action that would corrupt.

The scratch database's damaged data directory was moved to `db_test/postgres.damaged-2026-11-23`,
not deleted, and the scratch stack recreated empty on alu17.

## How it is enforced, so it cannot recur

`ASD_DB_HOST` in the env files names the one host. Then:

- **`docker-compose.yml`** mounts the host's `/etc/hostname` into the Postgres container, whose
  entrypoint refuses to start unless it matches `ASD_DB_HOST`, before Postgres opens the data
  directory. Checked with a throwaway, fully isolated stack: on alu15 it exits with
  `refusing to start` and leaves its data directory empty; on alu17 it initialises and accepts
  connections.
- **`scripts/run_pipeline.py`** and **`reset_db.sh`** refuse off `ASD_DB_HOST`, because both
  reach Postgres through `docker exec`, which only sees the local daemon. Each prints the
  `ssh` command to run it on the right host.
- **`reset_db.sh`** now uses `docker kill` for stale containers instead of `docker stop`.
- **`scripts/db_tunnel.sh`** forwards the four stack ports from any other host to `127.0.0.1`,
  so reading (the oracle, the figures, `export_tables.py`) works unchanged from alu15.

## Cost

Anything that writes must be run on alu17, through `ssh`. The tunnel does not survive a reboot of
the host it runs on and has to be re-run. The compose guard applies only when a container is
next created; the running production container on alu17 was not recreated for this change.

## Rejected

- **Binding the stack ports to the network** so alu15 could reach alu17 directly. It would expose
  Hasura's admin endpoint beyond localhost.
- **Repairing the scratch database with `pg_resetwal`.** It would start, but on data of unknown
  consistency, and its only purpose is to be rebuilt from scratch by the pipeline anyway.
