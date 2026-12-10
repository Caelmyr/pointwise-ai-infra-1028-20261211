from contextlib import closing, contextmanager
import json
import sqlite3

from ..ballots.contracts import Ballot
from ..ballots.service import pair_catalog, receipt
from ..pedigree.service import Pedigree
from .contracts import AlreadyRecorded, DDL, WindowData, check, encode, fingerprint


class Docket:
    def __init__(self, filename):
        self.filename = str(filename)
        with closing(self._open()) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(DDL)

    def _open(self):
        connection = sqlite3.connect(self.filename, timeout=4, isolation_level=None)
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    @contextmanager
    def edit(self, write=False):
        with closing(self._open()) as connection:
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield connection
            except BaseException:
                connection.rollback()
                raise
            else:
                connection.commit()

    def configure(self, pairs, gateways):
        cases = pair_catalog(pairs)
        lineage = Pedigree.read(gateways)
        docs = {
            "pairs": [pair.record() for _, pair in sorted(cases.items())],
            "pedigree": lineage.record(),
        }
        with self.edit(True) as conn:
            for section, body in docs.items():
                old = conn.execute(
                    "SELECT digest,body FROM registration WHERE section=?", (section,)
                ).fetchone()
                if old is not None and check(old) != body:
                    raise AlreadyRecorded(f"docket is already bound to {section}")
                conn.execute(
                    "INSERT OR IGNORE INTO registration VALUES (?,?,?)",
                    (section, fingerprint(body), encode(body)),
                )
        return {name: fingerprint(body) for name, body in docs.items()}

    def config(self, conn):
        data = {
            section: check((digest, body))
            for section, digest, body in conn.execute("SELECT * FROM registration")
        }
        if set(data) != {"pairs", "pedigree"}:
            raise LookupError("configure pairs and gateways before processing")
        return pair_catalog(data["pairs"]), Pedigree.read(data["pedigree"])

    def upload(self, messages):
        added = old_count = 0
        with self.edit(True) as conn:
            self.config(conn)
            for ballot in messages:
                row = conn.execute(
                    "SELECT body FROM ballots WHERE identifier=?", (ballot.identifier,)
                ).fetchone()
                if row:
                    ballot = receipt(Ballot.read(json.loads(row[0])), ballot)
                    old_count += 1
                else:
                    added += 1
                conn.execute(
                    "INSERT OR REPLACE INTO ballots VALUES (?,?,?,?,?)",
                    (
                        ballot.identifier,
                        ballot.pair.item,
                        ballot.pair.version,
                        ballot.received,
                        encode(ballot.record()),
                    ),
                )
        return {"recorded": added, "replayed": old_count}

    def window(self, cutoff, conn=None):
        if conn is None:
            with self.edit() as snapshot:
                return self.window(cutoff, snapshot)
        catalog, gateway = self.config(conn)
        rows = conn.execute(
            "SELECT body FROM ballots WHERE received<? ORDER BY item,version,identifier",
            (cutoff,),
        )
        reveals = {
            (item, version): revealed
            for item, version, revealed in conn.execute(
                "SELECT item,version,revealed FROM reveals"
            )
        }
        return WindowData(
            catalog,
            gateway,
            tuple(Ballot.read(json.loads(body)) for body, in rows),
            reveals,
        )

    def note_reveal(self, pair, ticket, at, conn):
        """Record the first full-model reveal of a candidate version.

        The reveal is permanent: it disqualifies the version from any later
        blind deck regardless of cutoff, reticket or restart.
        """
        key = (pair.key.item, pair.key.version)
        row = conn.execute(
            "SELECT revealed FROM reveals WHERE item=? AND version=?", key
        ).fetchone()
        if row is not None:
            return row[0]
        payload = {
            "item": pair.key.item,
            "version": pair.key.version,
            "ticket": ticket,
            "revealed": at,
        }
        conn.execute(
            "INSERT INTO reveals VALUES(?,?,?,?,?,?)",
            (
                pair.key.item,
                pair.key.version,
                ticket,
                at,
                fingerprint(payload),
                encode(payload),
            ),
        )
        return at

    def reveal_log(self):
        with self.edit() as conn:
            return [
                check((digest, body))
                for digest, body in conn.execute(
                    "SELECT digest,body FROM reveals ORDER BY item,version"
                )
            ]

    def status(self):
        with self.edit() as conn:
            return {
                table: conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in ("ballots", "tickets", "desk", "reveals", "manifests")
            }

    def manifest(self, name, value=None, conn=None):
        if conn is None:
            with self.edit(value is not None) as active:
                return self.manifest(name, value, active)
        row = conn.execute(
            "SELECT digest,body FROM manifests WHERE name=?", (name,)
        ).fetchone()
        if value is None:
            return check(row)
        if row is not None and check(row) != value:
            raise AlreadyRecorded("manifest is already frozen")
        digest = fingerprint(value)
        conn.execute(
            "INSERT OR IGNORE INTO manifests VALUES(?,?,?)",
            (name, digest, encode(value)),
        )
        return digest

    def describe_sources(self, alias, at):
        with self.edit() as conn:
            _, registry = self.config(conn)
            return registry.source_status(alias, at)

    def find_seats(self, role, at):
        with self.edit() as conn:
            _, registry = self.config(conn)
            return registry.next_seats(role, at)

    def catalog_item(self, name):
        from ..ballots.service import candidate_history

        with self.edit() as conn:
            pairs, _ = self.config(conn)
            return candidate_history(pairs, name)

    def upload_extent(self, item=None):
        conditions = "" if item is None else " WHERE item=?"
        args = () if item is None else (item,)
        with self.edit() as conn:
            rows = conn.execute(
                """SELECT item,version,count(*),min(received),max(received) FROM ballots"""
                + conditions
                + " GROUP BY item,version ORDER BY item,version",
                args,
            ).fetchall()
        return [
            {
                "item": name,
                "version": version,
                "ballots": count,
                "first_received": begin,
                "last_received": end,
            }
            for name, version, count, begin, end in rows
        ]
