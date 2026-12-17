"""Private saved indicators and network rules. Only canonical values enter SQLite."""

import ipaddress
import sqlite3
from uuid import uuid4

from threatlens.core.models import utcnow


def list_inputs(history, user_id):
    with history.connection() as db:
        rows = db.execute(
            "SELECT id,kind,value,label,notes,protect,external_lookup,country_code,isp "
            "FROM inputs WHERE user_id=? ORDER BY updated_at DESC,id",
            (user_id,),
        ).fetchall()
    return [
        dict(row, protect=bool(row["protect"]), external_lookup=bool(row["external_lookup"]))
        for row in rows
    ]


def save_input(history, user_id, item, entry_id=None):
    fields = (
        "kind",
        "value",
        "label",
        "notes",
        "protect",
        "external_lookup",
        "country_code",
        "isp",
    )
    values = tuple(item[field] for field in fields)
    with history.connection() as db:
        try:
            if entry_id is None:
                entry_id = str(uuid4())
                db.execute(
                    "INSERT INTO inputs(id,user_id,kind,value,label,notes,protect,external_lookup,"
                    "country_code,isp,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (entry_id, user_id, *values, utcnow()),
                )
            else:
                updated = db.execute(
                    "UPDATE inputs SET kind=?,value=?,label=?,notes=?,protect=?,external_lookup=?,"
                    "country_code=?,isp=?,updated_at=? WHERE id=? AND user_id=?",
                    (*values, utcnow(), entry_id, user_id),
                )
                if not updated.rowcount:
                    return None
        except sqlite3.IntegrityError:
            raise ValueError("Duplicate input.") from None
    return {"id": entry_id, **item}


def delete_input(history, user_id, entry_id):
    with history.connection() as db:
        return db.execute(
            "DELETE FROM inputs WHERE user_id=? AND id=?", (user_id, entry_id)
        ).rowcount


def matching_rules(history, user_id, address):
    if not user_id or not address:
        return []
    ip = ipaddress.ip_address(address)
    matches = []
    for item in list_inputs(history, user_id):
        if item["kind"] != "ioc":
            network = ipaddress.ip_network(item["value"])
            if ip in network:
                matches.append((network.prefixlen, item))
    return [item for _, item in sorted(matches, key=lambda match: -match[0])]
