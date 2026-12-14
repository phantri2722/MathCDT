"""Preview or apply versioned curriculum tags and ranks."""

import argparse
import json
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from server.src.modules.adaptation.patterns import ERROR_KEY, SKILL_KEY, signatures
from server.src.modules.mathematics import PROBLEM_KINDS


CATALOG = Path(__file__).resolve().parent / "seeds/adaptation_catalog.json"
FINGERPRINT_FIELDS = ("equation_text", "problem_kind", "assume_pos", "statement")


def database_url(setting):
    if value := os.getenv(setting):
        return value
    env = CATALOG.parents[2] / ".env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == setting:
                return value.strip()
    raise ValueError(f"Set {setting} to the intended PostgreSQL database.")


def read_catalog(path=CATALOG):
    return json.loads(path.read_text(encoding="utf-8"))


def load_catalog(db, catalog, *, apply=False, skills=None):
    vocabulary = catalog["skills"]
    wanted = set(vocabulary) if skills is None else set(skills)
    if not wanted <= vocabulary.keys() or not wanted:
        raise ValueError("Select known skills from the curriculum inventory.")
    assignments = {
        key: row for key, row in catalog["exercises"].items() if row["primary_skill_key"] in wanted
    }
    if not assignments:
        raise ValueError("No exercises found for the selected skills.")
    keys = set()
    for key, row in assignments.items():
        tags = [row["primary_skill_key"], *row["secondary_skill_keys"]]
        if (
            not key.strip() or len(tags) != len(set(tags)) or not set(tags) <= vocabulary.keys()
            or row["problem_kind"] not in PROBLEM_KINDS or type(row["assume_pos"]) is not bool
            or type(row["difficulty_rank"]) is not int or row["difficulty_rank"] not in (1, 2, 3)
            or not row["review_reference"].strip()
        ):
            raise ValueError(f"Invalid curriculum record for {key}")
        keys.update(tags)

    loaded = db.execute(
        """
        select id, exercise_key, equation_text, problem_kind, assume_pos, statement
        from exercises where exercise_key = any(%s) and reviewed_at is not null and retired_at is null
        order by id
        """ + (" for update" if apply else ""),
        (list(assignments),),
    ).fetchall()
    rows = {row["exercise_key"]: row for row in loaded}
    mismatches = [
        key for key, expected in assignments.items()
        if key not in rows or any(rows[key][field] != expected[field] for field in FINGERPRINT_FIELDS)
    ]
    if mismatches:
        raise ValueError("Missing or changed exercise content: " + ", ".join(sorted(mismatches)))
    retired = db.execute(
        "select skill_key from skills where retired_at is not null and skill_key = any(%s)", (list(keys),),
    ).fetchall()
    if retired:
        raise ValueError("Curriculum refers to retired skills: " + ", ".join(sorted(row["skill_key"] for row in retired)))
    if apply:
        for key in sorted(keys):
            db.execute(
                "insert into skills (skill_key, name_vi) values (%s, %s) on conflict (skill_key) do nothing",
                (key, vocabulary[key]),
            )
        patterns = [(row.skill_key, row.pattern_key, row.revision, row.label_vi, row.explanation_vi)
                    for row in signatures() if row.skill_key in keys]
        if SKILL_KEY in keys:
            patterns.append((
                SKILL_KEY, ERROR_KEY, 1, "Sai dấu khi chuyển hạng tử",
                "Để khử hạng tử hằng ở một vế, hãy trừ cùng hạng tử đó ở cả hai vế.",
            ))
        for skill_key, pattern, revision, label, explanation in patterns:
            db.execute(
                """
                insert into error_patterns (
                    pattern_key, revision_number, skill_id, label_vi, explanation_vi, reviewed_at
                )
                select %s, %s, id, %s, %s, now() from skills where skill_key = %s
                on conflict (pattern_key, revision_number) do nothing
                """, (pattern, revision, label, explanation, skill_key),
            )
        for key, expected in assignments.items():
            exercise_id = rows[key]["id"]
            primary = expected["primary_skill_key"]
            tags = [primary, *expected["secondary_skill_keys"]]
            db.execute("update exercises set difficulty_rank=%s where id=%s", (expected["difficulty_rank"], exercise_id))
            db.execute(
                """
                delete from exercise_skills tag using skills s
                where tag.exercise_id = %s and tag.skill_id = s.id and not(s.skill_key = any(%s))
                """, (exercise_id, tags),
            )
            db.execute(
                """
                update exercise_skills tag set is_primary=false from skills s
                where tag.exercise_id=%s and tag.skill_id=s.id and tag.is_primary and s.skill_key<>%s
                """, (exercise_id, primary),
            )
            db.execute(
                """
                insert into exercise_skills (exercise_id, skill_id, reviewed_at, is_primary)
                select %s, id, now(), skill_key = %s from skills where skill_key = any(%s)
                on conflict (exercise_id, skill_id) do update set is_primary = excluded.is_primary
                where exercise_skills.is_primary is distinct from excluded.is_primary
                """, (exercise_id, primary, tags),
            )
    return {"exercises": len(assignments), "skills": len(keys), "applied": apply}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-env", default="DATABASE_URL")
    parser.add_argument("--skill", action="append", help="Preview or apply only these primary skills")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        with psycopg.connect(database_url(args.database_env), row_factory=dict_row, connect_timeout=5) as db:
            db.execute("set transaction isolation level repeatable read" + ("" if args.apply else " read only"))
            print(json.dumps(load_catalog(db, read_catalog(), apply=args.apply, skills=args.skill)))
    except psycopg.Error as error:
        parser.exit(1, f"Catalog import failed ({type(error).__name__}).\n")
    except ValueError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
