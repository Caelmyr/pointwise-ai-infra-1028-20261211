from dataclasses import dataclass
import hashlib
import json


DDL = """
CREATE TABLE IF NOT EXISTS registration(
    section TEXT PRIMARY KEY, digest TEXT NOT NULL, body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ballots(
    identifier TEXT PRIMARY KEY, item TEXT NOT NULL, version INTEGER NOT NULL,
    received INTEGER NOT NULL, body TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ballot_window ON ballots(item, version, received);
CREATE TABLE IF NOT EXISTS tickets(
    name TEXT PRIMARY KEY, item TEXT NOT NULL, version INTEGER NOT NULL, body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS desk(
    ticket TEXT NOT NULL REFERENCES tickets(name), view TEXT NOT NULL,
    opened INTEGER NOT NULL, digest TEXT NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY(ticket, view)
);
CREATE TABLE IF NOT EXISTS activity(
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket TEXT NOT NULL, digest TEXT NOT NULL, body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reveals(
    item TEXT NOT NULL, version INTEGER NOT NULL, ticket TEXT NOT NULL,
    revealed INTEGER NOT NULL, digest TEXT NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY(item, version)
);
CREATE TABLE IF NOT EXISTS manifests(
    name TEXT PRIMARY KEY, digest TEXT NOT NULL, body TEXT NOT NULL
);
"""


def encode(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def check(row):
    if row is None:
        raise LookupError("requested record has not been stored")
    digest, body = row
    parsed = json.loads(body)
    if digest != fingerprint(parsed):
        raise ValueError("docket content digest differs")
    return parsed


class AlreadyRecorded(ValueError):
    """A docket identifier already names a different stored payload."""


@dataclass(frozen=True)
class WindowData:
    catalog: dict
    sources: object
    ballots: tuple
    reveals: dict
