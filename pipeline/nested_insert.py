"""Do what a Hasura nested insert mutation does, as SQL sent straight to Postgres.

Phase 2 builds, for every variant, one nested object: the variant, the rows it hangs from
(coordinate, gene, codons) and the rows that hang from it (consequences, scores, sources).
Hasura turned each object into one single-row `INSERT ... ON CONFLICT` per nested row, sent one
after another. 500 variants took about 40 seconds, and the 329,279 variants of the second
loading loop took more than seven hours (issue #30).

This module performs exactly the same single-row upserts, in exactly the same order, inside the
database instead of across HTTP:

1. `flatten` walks the nested objects in Hasura's order and records one *attempt* per row:
   the table, the scalar columns given, the conflict rule, and where each foreign key comes
   from (which earlier attempt, and which of its columns).
2. `render` turns the attempts into one SQL script: a staging table per target table, loaded
   with COPY, then one PL/pgSQL loop per table that replays the attempts in their original
   order with `INSERT ... ON CONFLICT ... RETURNING`.

Why row by row, and not one set-based INSERT per table: the published database's ids are
attempt ordinals. `ON CONFLICT` consumes a sequence value even when the row already exists, so
`coordinates_id_seq` stands at 854,795 after 525,516 + 329,279 attempts although the table holds
328,624 rows. Replaying every attempt, conflicting ones included, reproduces every id; a
set-based insert of the distinct rows would not. `DO UPDATE` also depends on order when two
attempts hit the same row.

Tables can be replayed one after another, parents before children, because a sequence belongs
to one table and a conflict can only involve rows of one table: the order of attempts *within*
each table is all that decides ids and final values, and that order is kept.

docs/decisions/0017 records the design and the evidence that it is equivalent.
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping, Sequence

Scalar = str | int | float | bool | None

# Hasura inserts a row's object relationships before the row itself. When two of them point at
# the same table, their order decides which row gets the lower id. Hasura does not follow the
# order of the input (phase 2 lists alt_codon before ref_codon) but the published database shows
# the reference codon inserted first: staging row 51, codons `acC/acT`, has ACC as codon 1 and
# ACT as codon 2. The order is therefore pinned here, and `flatten` refuses any table with two
# such relationships that is not listed, so a new case cannot be decided by accident.
OBJECT_RELATIONSHIP_ORDER: dict[str, tuple[str, ...]] = {
    "variants": ("ref_codon", "alt_codon"),
}

_FK = re.compile(
    r"ALTER TABLE ONLY public\.(\w+)\s+ADD CONSTRAINT \w+ FOREIGN KEY \((\w+)\) "
    r"REFERENCES public\.(\w+)\((\w+)\)"
)


@dataclass(frozen=True)
class Relationship:
    """One Hasura relationship, reduced to the foreign key it stands for.

    For an object relationship the row holds the key: `local` is this table's column and it
    takes the value of `remote_column` in the related row. For an array relationship the
    related rows hold it: each takes this row's `local` value into its `remote_column`.
    """

    kind: str  # "object" or "array"
    remote_table: str
    local: str
    remote_column: str


@dataclass(frozen=True)
class Catalog:
    """The relationships of every table, keyed by table and relationship name."""

    relationships: Mapping[str, Mapping[str, Relationship]]

    @classmethod
    def load(cls, metadata_path: Path, schema_path: Path) -> "Catalog":
        """Read relationships from the Hasura metadata and their keys from the schema."""
        foreign_keys = {
            (table, column): (remote, remote_column)
            for table, column, remote, remote_column in _FK.findall(schema_path.read_text())
        }
        metadata = json.loads(metadata_path.read_text())
        tables = metadata.get("metadata", metadata)["sources"][0]["tables"]
        relationships: dict[str, dict[str, Relationship]] = {}
        for entry in tables:
            table = entry["table"]["name"]
            found: dict[str, Relationship] = {}
            for rel in entry.get("object_relationships", []):
                on = rel["using"].get("foreign_key_constraint_on")
                if isinstance(on, str) and (table, on) in foreign_keys:
                    remote, remote_column = foreign_keys[(table, on)]
                    found[rel["name"]] = Relationship("object", remote, on, remote_column)
            for rel in entry.get("array_relationships", []):
                on = rel["using"].get("foreign_key_constraint_on")
                if isinstance(on, dict):
                    remote, column = on["table"]["name"], on["column"]
                    if (remote, column) in foreign_keys:
                        found[rel["name"]] = Relationship(
                            "array", remote, foreign_keys[(remote, column)][1], column
                        )
            relationships[table] = found
        return cls(relationships)


@dataclass(frozen=True)
class Conflict:
    """An `on_conflict` argument: the constraint, and the columns to overwrite."""

    constraint: str
    update_columns: tuple[str, ...]

    @classmethod
    def of(cls, raw: Mapping[str, object] | None) -> "Conflict | None":
        """A Conflict from a mutation's `on_conflict` argument; None when there is none."""
        if raw is None:
            return None
        return cls(str(raw["constraint"]), tuple(raw["update_columns"]))  # type: ignore[arg-type]


@dataclass(frozen=True)
class Reference:
    """A foreign key value that is only known once an earlier attempt has run."""

    table: str
    seq: int
    column: str


@dataclass
class Attempt:
    """One single-row insert, as Hasura would send it."""

    seq: int
    scalars: dict[str, Scalar]
    references: dict[str, Reference]
    conflict: Conflict | None


@dataclass
class Plan:
    """Every attempt of one batch, per table, in the order Hasura would run them."""

    attempts: dict[str, list[Attempt]] = field(default_factory=dict)
    total: int = 0

    def add(self, table: str, scalars: dict[str, Scalar], references: dict[str, Reference],
            conflict: Conflict | None) -> int:
        """Record one attempt on `table` and return its sequence number.

        The number counts attempts across every table of the batch, starting at 1, so it also
        says in which order Hasura would have run them.
        """
        self.total += 1
        self.attempts.setdefault(table, []).append(
            Attempt(self.total, scalars, references, conflict)
        )
        return self.total


def _as_list(data: object) -> list[Mapping[str, object]]:
    """GraphQL coerces a single input object to a list of one."""
    return [data] if isinstance(data, Mapping) else list(data)  # type: ignore[list-item,arg-type]


def _ordered(table: str, rels: list[tuple[str, Relationship, Mapping[str, object]]]
             ) -> list[tuple[str, Relationship, Mapping[str, object]]]:
    """Object relationships in Hasura's order, refusing an order nobody has pinned."""
    by_remote: dict[str, list[str]] = {}
    for name, rel, _ in rels:
        by_remote.setdefault(rel.remote_table, []).append(name)
    pinned = OBJECT_RELATIONSHIP_ORDER.get(table, ())
    for remote, names in by_remote.items():
        if len(names) > 1 and not set(names) <= set(pinned):
            raise ValueError(
                f"{table} inserts {remote} through {sorted(names)} in one object, and their order "
                "decides the ids. Pin it in OBJECT_RELATIONSHIP_ORDER from evidence."
            )
    rank = {name: i for i, name in enumerate(pinned)}
    return sorted(rels, key=lambda r: rank.get(r[0], len(rank)))  # stable for the rest


def _walk(catalog: Catalog, plan: Plan, table: str, obj: Mapping[str, object],
          conflict: Conflict | None, inherited: dict[str, Reference]) -> int:
    """Record the attempts for one nested object and return the sequence number of its own row.

    Hasura's order: first the rows behind the object relationships, because this row takes its
    foreign keys from them; then the row itself; then the rows behind the array relationships,
    which take their key from this row. `inherited` holds the key a child takes from its
    parent. A nested value under a name that is not a known relationship raises ValueError.
    """
    rels = catalog.relationships.get(table, {})
    scalars: dict[str, Scalar] = {}
    objects: list[tuple[str, Relationship, Mapping[str, object]]] = []
    arrays: list[tuple[str, Relationship, Mapping[str, object]]] = []
    for key, value in obj.items():
        rel = rels.get(key)
        if rel is None:
            if isinstance(value, (Mapping, list)):
                raise ValueError(f"{table}.{key} is nested but is not a relationship this module knows")
            scalars[key] = value  # type: ignore[assignment]
        elif value is None:
            continue  # a relationship given as null inserts nothing
        elif rel.kind == "object":
            objects.append((key, rel, value))  # type: ignore[arg-type]
        else:
            arrays.append((key, rel, value))  # type: ignore[arg-type]

    references = dict(inherited)
    for _, rel, value in _ordered(table, objects):
        parent = _walk(catalog, plan, rel.remote_table, value["data"],  # type: ignore[arg-type]
                       Conflict.of(value.get("on_conflict")), {})  # type: ignore[arg-type]
        references[rel.local] = Reference(rel.remote_table, parent, rel.remote_column)
    seq = plan.add(table, scalars, references, conflict)
    for _, rel, value in arrays:
        child_conflict = Conflict.of(value.get("on_conflict"))  # type: ignore[arg-type]
        for child in _as_list(value["data"]):
            _walk(catalog, plan, rel.remote_table, child, child_conflict,
                  {rel.remote_column: Reference(table, seq, rel.local)})
    return seq


def flatten(catalog: Catalog, table: str, objects: Sequence[Mapping[str, object]],
            on_conflict: Mapping[str, object] | None) -> Plan:
    """Turn the `objects` of an `insert_<table>` mutation into ordered single-row attempts."""
    plan = Plan()
    conflict = Conflict.of(on_conflict)
    for obj in objects:
        _walk(catalog, plan, table, obj, conflict, {})
    return plan


# ── SQL ────────────────────────────────────────────────────────────────────────────────────────

_COPY_ESCAPES = str.maketrans({"\\": "\\\\", "\t": "\\t", "\n": "\\n", "\r": "\\r"})


def copy_text(value: Scalar) -> str:
    """One value in COPY's text format. NULL is `\\N`; an empty string stays an empty string."""
    if value is None:
        return "\\N"
    if isinstance(value, bool):
        return "t" if value else "f"
    if isinstance(value, float):
        return repr(float(value))
    if isinstance(value, int):
        return str(int(value))
    return str(value).translate(_COPY_ESCAPES)


def _q(name: str) -> str:
    """`name` as a quoted SQL identifier."""
    return '"' + name.replace('"', '""') + '"'


def _replay_order(plan: Plan) -> list[str]:
    """Parents before the tables that take keys from them."""
    needs = {t: {r.table for a in attempts for r in a.references.values()} - {t}
             for t, attempts in plan.attempts.items()}
    order: list[str] = []
    while needs:
        ready = sorted(t for t, deps in needs.items() if not deps & set(needs))
        if not ready:
            raise ValueError(f"tables depend on each other in a cycle: {sorted(needs)}")
        order.extend(ready)
        for t in ready:
            del needs[t]
    return order


def render(plan: Plan) -> str:
    """The SQL script that replays `plan`: one transaction, parents first."""
    returned: dict[str, set[str]] = {}
    for attempts in plan.attempts.values():
        for a in attempts:
            for ref in a.references.values():
                returned.setdefault(ref.table, set()).add(ref.column)

    out: list[str] = ["BEGIN;"]
    for table in _replay_order(plan):
        attempts = plan.attempts[table]
        conflicts = {a.conflict for a in attempts}
        if len(conflicts) != 1:
            raise ValueError(f"{table} is inserted with {len(conflicts)} different conflict rules in one batch")
        conflict = next(iter(conflicts))
        scalar_cols = sorted({c for a in attempts for c in a.scalars})
        ref_cols = sorted({c for a in attempts for c in a.references})
        if set(scalar_cols) & set(ref_cols):
            raise ValueError(f"{table}: {sorted(set(scalar_cols) & set(ref_cols))} given both as a value and through a relationship")
        # A shape is the set of columns one attempt names. Columns it leaves out take their
        # DEFAULT, exactly as in Hasura's statement, so each shape gets its own INSERT.
        shapes: dict[tuple[str, ...], int] = {}
        for a in attempts:
            shapes.setdefault(tuple(sorted([*a.scalars, *a.references])), len(shapes) + 1)
        ret_cols = sorted(returned.get(table, ()))
        stage, ret = f"_ni_{table}", f"_ni_{table}_ret"

        select = ", ".join(_q(c) for c in scalar_cols) or "NULL::int AS _none"
        out.append(f"CREATE TEMP TABLE {_q(stage)} ON COMMIT DROP AS SELECT {select} FROM public.{_q(table)} WITH NO DATA;")
        adds = ["ADD COLUMN _seq bigint", "ADD COLUMN _shape int"] + [f"ADD COLUMN {_q('_p_' + c)} bigint" for c in ref_cols]
        out.append(f"ALTER TABLE {_q(stage)} {', '.join(adds)};")
        if ret_cols:
            out.append(f"CREATE TEMP TABLE {_q(ret)} ON COMMIT DROP AS SELECT {', '.join(_q(c) for c in ret_cols)} FROM public.{_q(table)} WITH NO DATA;")
            out.append(f"ALTER TABLE {_q(ret)} ADD COLUMN _seq bigint;")

        copy_cols = [*scalar_cols, "_seq", "_shape", *("_p_" + c for c in ref_cols)]
        out.append(f"COPY {_q(stage)} ({', '.join(_q(c) for c in copy_cols)}) FROM STDIN;")
        for a in attempts:
            shape = shapes[tuple(sorted([*a.scalars, *a.references]))]
            fields = [copy_text(a.scalars[c]) if c in a.scalars else "\\N" for c in scalar_cols]
            fields += [str(a.seq), str(shape)]
            fields += [str(a.references[c].seq) if c in a.references else "\\N" for c in ref_cols]
            out.append("\t".join(fields))
        out.append("\\.")

        # Resolve every foreign key from the parent attempt it came from, then replay in order.
        joins, resolved = [], []
        for i, c in enumerate(ref_cols):
            sources = {(a.references[c].table, a.references[c].column) for a in attempts if c in a.references}
            if len(sources) != 1:
                raise ValueError(f"{table}.{c} takes its value from more than one place: {sorted(sources)}")
            parent, parent_col = next(iter(sources))
            joins.append(f"LEFT JOIN {_q('_ni_' + parent + '_ret')} p{i} ON p{i}._seq = a.{_q('_p_' + c)}")
            resolved.append(f"p{i}.{_q(parent_col)} AS {_q(c)}")
        source = f"SELECT a.*{''.join(', ' + r for r in resolved)} FROM {_q(stage)} a {' '.join(joins)} ORDER BY a._seq"

        on_conflict = ""
        if conflict is not None:
            sets = ", ".join(f"{_q(c)} = EXCLUDED.{_q(c)}" for c in conflict.update_columns)
            on_conflict = f" ON CONFLICT ON CONSTRAINT {_q(conflict.constraint)} DO " + (f"UPDATE SET {sets}" if sets else "NOTHING")
        returning = f" RETURNING {', '.join(_q(c) for c in ret_cols)} INTO STRICT {', '.join('v_' + str(i) for i in range(len(ret_cols)))}" if ret_cols else ""
        branches = []
        for cols, number in shapes.items():
            names = ", ".join(_q(c) for c in cols)
            values = ", ".join("r." + _q(c) for c in cols)
            insert = (f"INSERT INTO public.{_q(table)} ({names}) VALUES ({values})" if cols
                      else f"INSERT INTO public.{_q(table)} DEFAULT VALUES")
            branches.append(f"{'IF' if not branches else 'ELSIF'} r._shape = {number} THEN {insert}{on_conflict}{returning};")
        declare = "".join(f" v_{i} public.{_q(table)}.{_q(c)}%TYPE;" for i, c in enumerate(ret_cols))
        record = (f" INSERT INTO {_q(ret)} ({', '.join(_q(c) for c in ret_cols)}, _seq) VALUES "
                  f"({', '.join('v_' + str(i) for i in range(len(ret_cols)))}, r._seq);") if ret_cols else ""
        out.append(
            f"DO $ni$ DECLARE r record;{declare} BEGIN FOR r IN {source} LOOP "
            f"{' '.join(branches)} END IF;{record} END LOOP; END $ni$;"
        )
        if ret_cols:
            out.append(f"CREATE INDEX ON {_q(ret)} (_seq); ANALYZE {_q(ret)};")
    out.append("COMMIT;")
    return "\n".join(out) + "\n"


@dataclass(frozen=True)
class Writer:
    """Sends nested inserts to one database through `psql` in its container."""

    catalog: Catalog
    container: str
    user: str
    database: str

    def insert(self, table: str, objects: Sequence[Mapping[str, object]],
               on_conflict: Mapping[str, object] | None = None) -> int:
        """Insert `objects` as `insert_<table>` would. Returns the number of rows attempted.

        One call is one transaction: all of it is written or none of it. Any error stops the
        run, where the mutation loop used to note the failed batch and carry on.
        """
        if not objects:
            return 0
        plan = flatten(self.catalog, table, objects, on_conflict)
        result = subprocess.run(
            ["docker", "exec", "-i", self.container, "psql", "-q", "-v", "ON_ERROR_STOP=1",
             "-U", self.user, "-d", self.database],
            input=render(plan), capture_output=True, text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(f"nested insert into {table} failed:\n{result.stderr[-2000:]}")
        return plan.total


def tables_written(plans: Iterable[Plan]) -> set[str]:
    """Every table a set of plans touches (for tests and reports)."""
    return {t for p in plans for t in p.attempts}
