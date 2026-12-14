"""Read-only coverage report for the reviewed exercise bank."""

import argparse
from collections import Counter, defaultdict
import json
import sys

import psycopg
from psycopg.rows import dict_row


from server.seed_adaptation_catalog import database_url, read_catalog


def audit(connection, catalog):
    rows = connection.execute("""
        select e.exercise_key, e.equation_text, e.statement, e.problem_kind, e.assume_pos, e.difficulty_rank,
               array_agg(s.skill_key order by s.skill_key) filter (where s.id is not null) as tags,
               max(s.skill_key) filter (where to_jsonb(es)->>'is_primary' = 'true') as primary_key
        from exercises e
        left join exercise_skills es on es.exercise_id = e.id
        left join skills s on s.id = es.skill_id and s.retired_at is null
        where e.reviewed_at is not null and e.retired_at is null
        group by e.id order by e.exercise_key
    """).fetchall()
    patterns = defaultdict(list)
    for row in connection.execute("""
        select s.skill_key, p.pattern_key, p.revision_number, count(o.check_id) as observations
        from error_patterns p join skills s on s.id = p.skill_id
        left join error_observations o on o.error_pattern_id = p.id
        where s.retired_at is null and p.retired_at is null
        group by s.id, p.id order by s.skill_key, p.pattern_key, p.revision_number
    """):
        patterns[row.pop("skill_key")].append(row)
    cohorts = defaultdict(Counter)
    secondary = Counter()
    unclassified = []
    for row in rows:
        tags = row["tags"] or []
        primary = tags[0] if len(tags) == 1 else row["primary_key"]
        secondary.update(tag for tag in tags if tag != primary)
        if primary and row["difficulty_rank"] is not None:
            cohorts[primary][(row["problem_kind"], row["assume_pos"], row["difficulty_rank"])] += 1
        else:
            unclassified.append(row["exercise_key"])
    observed = {row["exercise_key"] for row in rows}
    expected = set(catalog["exercises"])
    drifted = [
        row["exercise_key"] for row in rows if row["exercise_key"] in expected
        and any(row[field] != catalog["exercises"][row["exercise_key"]][field]
                for field in ("equation_text", "statement", "problem_kind", "assume_pos"))
    ]
    unmatched_checks = connection.execute("""
        select count(*) as n from practice_checks c
        left join error_observations o on o.check_id = c.id
        where c.outcome = 'invalid' and o.check_id is null
    """).fetchone()["n"]
    active_skills = {row["skill_key"] for row in connection.execute(
        "select skill_key from skills where retired_at is null"
    )}
    return {
        "reviewed_exercises": len(rows),
        "by_kind": dict(Counter(row["problem_kind"] for row in rows)),
        "unmapped_bank_keys": sorted(observed - expected),
        "missing_bank_keys": sorted(expected - observed),
        "drifted_reviewed_content": drifted,
        "missing_primary_or_rank": unclassified,
        "unclassified_historical_invalid_checks": unmatched_checks,
        "skills": [
            {
                "skill_key": key, "in_inventory": key in catalog["skills"],
                "secondary_count": secondary[key], "active_reviewed_patterns": patterns[key],
                "cohorts": [
                    {"problem_kind": kind, "assume_pos": assume_pos, "rank": rank, "exercises": count}
                    for (kind, assume_pos, rank), count in sorted(cohorts[key].items())
                ],
                "comparable_bank_ready": any(count >= 3 for count in cohorts[key].values()),
            }
            for key in sorted(active_skills | set(catalog["skills"]))
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-env", default="DATABASE_URL", help="Name of the database setting")
    args = parser.parse_args()
    try:
        with psycopg.connect(database_url(args.database_env), row_factory=dict_row, connect_timeout=5) as db:
            db.execute("set transaction isolation level repeatable read read only")
            report = audit(db, read_catalog())
    except psycopg.Error as error:
        parser.exit(1, f"Catalog audit failed ({type(error).__name__}).\n")
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    ready = sum(skill["comparable_bank_ready"] for skill in report["skills"])
    print(
        f"{report['reviewed_exercises']} reviewed exercises, {ready}/{len(report['skills'])} skills with comparable banks.",
        file=sys.stderr,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
