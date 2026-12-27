"""Versioned SQLite feedback storage. Only numeric parameters are loaded."""

import json
import sqlite3
from collections import defaultdict

from app.learning.trainer import valid


class LearningStore:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        if self.db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
            self.db.close()
            raise ValueError("Unsupported learning schema")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS votes (
                scope TEXT, session TEXT, query_id TEXT, version TEXT, symbol TEXT,
                position INTEGER, features TEXT, label INTEGER, profile INTEGER,
                updated TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(session,symbol));
            CREATE INDEX IF NOT EXISTS votes_scope ON votes(scope,query_id);
            CREATE TABLE IF NOT EXISTS splits (
                scope TEXT, query_id TEXT, ordinal INTEGER, PRIMARY KEY(scope,query_id));
            CREATE TABLE IF NOT EXISTS runs (
                id INTEGER PRIMARY KEY, scope TEXT, state TEXT, n INTEGER,
                parent INTEGER, groups_json TEXT, weights TEXT, metrics TEXT,
                created TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS active (scope TEXT PRIMARY KEY, model INTEGER);
            CREATE TABLE IF NOT EXISTS history (
                scope TEXT, previous INTEGER, model INTEGER, changed TEXT DEFAULT CURRENT_TIMESTAMP);
            UPDATE runs SET state='interrupted' WHERE state='training';
            PRAGMA user_version=1;
        """)

    def profile(self, key):
        row = self.db.execute(
            """SELECT id, weights FROM runs JOIN active
            ON active.model=runs.id AND active.scope=runs.scope WHERE runs.scope=?""",
            (key,),
        ).fetchone()
        if row:
            weights = json.loads(row[1])
            if not valid(weights):
                raise ValueError("Invalid weights")
            return row[0], weights
        return None, None

    def vote(self, session, symbol, label):
        with self.db:
            if label == 0:
                self.db.execute(
                    "DELETE FROM votes WHERE session=? AND symbol=?", (session.token, symbol)
                )
            else:
                self.db.execute(
                    """INSERT OR REPLACE INTO votes
                    (scope,session,query_id,version,symbol,position,features,label,profile)
                    VALUES (?,?,?,?,?,?,?,?,?)""",
                    (
                        session.key,
                        session.token,
                        session.query_id,
                        session.version,
                        symbol,
                        session.order.index(symbol) + 1,
                        json.dumps(session.features[symbol]),
                        label,
                        session.profile,
                    ),
                )
                # Fix a question's fold when its first pair is complete, before
                # the lower-threshold embedding experiment can learn from it.
                self.db.execute(
                    """INSERT OR IGNORE INTO splits(scope, query_id, ordinal)
                    SELECT ?,?,(SELECT coalesce(max(ordinal),-1)+1 FROM splits WHERE scope=?)
                    WHERE EXISTS (SELECT 1 FROM votes WHERE session=? AND label=?)""",
                    (session.key, session.query_id, session.key, session.token, -label),
                )

    def count_groups(self, key):
        return self.db.execute(
            """SELECT count(DISTINCT query_id) FROM (
            SELECT query_id,session FROM votes WHERE scope=?
            GROUP BY query_id,session HAVING min(label)=-1 AND max(label)=1
        )""",
            (key,),
        ).fetchone()[0]

    def groups(self, key):
        # Use a single complete impression per question. Repeated searches cannot leak across splits.
        rows = self.db.execute(
            """SELECT query_id,session,features,label FROM votes
            WHERE scope=? ORDER BY rowid""",
            (key,),
        )
        impressions = defaultdict(list)
        for q, token, features, label in rows:
            impressions[q, token].append((json.loads(features), label))
        eligible = {q: g for (q, _), g in impressions.items() if len({y for _, y in g}) == 2}
        with self.db:
            order = self.split_ordinals(key)
            for q in eligible:
                if q not in order:
                    order[q] = len(order)
                    self.db.execute("INSERT INTO splits VALUES (?,?,?)", (key, q, order[q]))
        return sorted((order[q], q, g) for q, g in eligible.items())

    def latest(self, key):
        return self.db.execute(
            "SELECT n,state FROM runs WHERE scope=? ORDER BY id DESC LIMIT 1", (key,)
        ).fetchone()

    def split_ordinals(self, key):
        return dict(self.db.execute("SELECT query_id,ordinal FROM splits WHERE scope=?", (key,)))

    def calibration_groups(self, session):
        """One complete impression per other query, scoped to this snapshot and scorer."""
        neural = next(iter(session.features.values()))[5]
        rows = self.db.execute(
            """
            WITH complete AS (
              SELECT query_id,session,max(rowid) AS newest
              FROM votes WHERE scope=? AND version=? AND query_id<>?
              AND json_extract(features,'$[5]')=?
              GROUP BY query_id,session HAVING min(label)=-1 AND max(label)=1
            ), ranked AS (
              SELECT *, row_number() OVER (PARTITION BY query_id ORDER BY newest DESC) AS priority
              FROM complete
            ), recent AS (
              SELECT query_id,session,newest AS last_vote FROM ranked
              WHERE priority=1 ORDER BY newest DESC LIMIT 200
            )
            SELECT r.query_id,s.ordinal,json_extract(v.features,'$[7]'),v.label
            FROM recent r JOIN votes v ON r.session=v.session AND r.query_id=v.query_id
            LEFT JOIN splits s ON s.query_id=r.query_id AND s.scope=v.scope
            WHERE v.scope=? AND v.version=? ORDER BY r.last_vote DESC,v.rowid
            """,
            (session.key, session.version, session.query_id, neural, session.key, session.version),
        )
        groups = defaultdict(list)
        for query, ordinal, x, y in rows:
            if not isinstance(x, (int, float)) or not 0 < x <= 1 or y not in (-1, 1):
                raise ValueError("Invalid calibration sample")
            groups[query, ordinal].append((x, int(y == 1)))
        return [(ordinal, g) for (_, ordinal), g in groups.items()]

    def start(self, key, groups, parent):
        with self.db:
            return self.db.execute(
                """INSERT INTO runs (scope,state,n,parent,groups_json)
                VALUES (?,'training',?,?,?)""",
                (key, len(groups), parent, json.dumps([(i, q) for i, q, _ in groups])),
            ).lastrowid

    def finish(self, identity, state, weights, metrics):
        with self.db:
            self.db.execute(
                "UPDATE runs SET state=?, weights=?, metrics=? WHERE id=?",
                (state, json.dumps(weights), json.dumps(metrics), identity),
            )

    def status(self, key):
        models = self.db.execute(
            """SELECT id,state,n,parent,metrics,created FROM runs WHERE scope=?
            ORDER BY id DESC LIMIT 20""",
            (key,),
        )
        return dict(
            active=self.profile(key)[0],
            groups=self.count_groups(key),
            votes=self.db.execute("SELECT count(*) FROM votes WHERE scope=?", (key,)).fetchone()[0],
            runs=[
                dict(
                    id=i,
                    state=s,
                    groups=n,
                    parent=p,
                    metrics=json.loads(m) if m else None,
                    created=d,
                )
                for i, s, n, p, m, d in models
            ],
        )

    def change(self, key, expected, target, rollback):
        with self.db:
            current, _ = self.profile(key)
            if current != expected:
                raise ValueError("Active profile changed")
            if target is not None:
                row = self.db.execute(
                    """SELECT weights,parent FROM runs WHERE id=? AND scope=?
                    AND state='ready'""",
                    (target, key),
                ).fetchone()
                if not row or not valid(json.loads(row[0])):
                    raise ValueError("Invalid candidate")
                if rollback:
                    if not self.db.execute(
                        "SELECT 1 FROM history WHERE scope=? AND model=?", (key, target)
                    ).fetchone():
                        raise ValueError("Unknown previous profile")
                elif row[1] != current:
                    raise ValueError("Candidate was evaluated against another profile")
            elif not rollback:
                raise ValueError("Choose a candidate")
            self.db.execute("INSERT OR REPLACE INTO active VALUES (?,?)", (key, target))
            self.db.execute(
                "INSERT INTO history (scope,previous,model) VALUES (?,?,?)", (key, current, target)
            )
