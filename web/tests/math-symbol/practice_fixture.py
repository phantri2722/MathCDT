"""Seed and clean up only this browser test's rows in mathcdt_test."""

import json
import secrets
import sys

import psycopg

from server.src.app import create_app
from server.src.modules.accounts.service import hash_password
from tests.integration.tutoring_support import TutoringDatabaseFixture, _test_database_url


def make_app():
    TutoringDatabaseFixture.setUpClass()
    return create_app(TutoringDatabaseFixture.database_url, secrets.token_bytes(32))


def seed(connection, key, password):
    email = f"math-symbol-{key}@example.test"
    connection.execute(
        "insert into accounts (email, password_hash, verified_at) values (%s, %s, now())",
        (email, hash_password(password)),
    )
    exercise_id = connection.execute(
        "insert into exercises (exercise_key, equation_text, reviewed_at) "
        "values (%s, 'x+1=6', now()) returning id",
        (f"math-symbol-{key}",),
    ).fetchone()[0]
    return {"email": email, "exerciseId": str(exercise_id)}


def cleanup(connection, key):
    exercise_key = f"math-symbol-{key}"
    attempts = connection.execute(
        "select practice_attempts.id from practice_attempts "
        "join exercises on exercises.id = practice_attempts.exercise_id "
        "where exercises.exercise_key = %s",
        (exercise_key,),
    ).fetchall()
    for (attempt_id,) in attempts:
        connection.execute("delete from practice_checks where attempt_id = %s", (attempt_id,))
        connection.execute("delete from practice_steps where attempt_id = %s", (attempt_id,))
        connection.execute("delete from practice_attempts where id = %s", (attempt_id,))
    connection.execute("delete from exercises where exercise_key = %s", (exercise_key,))
    connection.execute("delete from accounts where email = %s", (f"{exercise_key}@example.test",))


if __name__ == "__main__":
    action, key = sys.argv[1:]
    with psycopg.connect(_test_database_url(), connect_timeout=5) as db:
        if db.execute("select current_database()").fetchone()[0] != "mathcdt_test":
            raise RuntimeError("Practice fixture requires mathcdt_test")
        if action == "seed":
            print(json.dumps(seed(db, key, sys.stdin.read())))
        elif action == "cleanup":
            cleanup(db, key)
        else:
            raise ValueError(action)
