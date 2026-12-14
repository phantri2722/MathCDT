"""Verify registered development signatures against the configured STACK service."""

import json
import sys

from server.src.modules.adaptation.patterns import signatures
from server.src.modules.mathematics import StackConfigurationError, StackTechnicalError, check_stack_step
from evaluation.adaptation.expanded_replay import LINEAR


def main():
    results = []
    for item in (*signatures(), LINEAR):
        try:
            wrong = check_stack_step(item.original, item.prior, item.invalid_answer,
                                     kind=item.kind, assume_pos=item.assume_pos)
            correct = check_stack_step(item.original, item.prior, item.valid_answer,
                                       kind=item.kind, assume_pos=item.assume_pos)
            results.append({
                "skill": item.skill_key, "invalid_example": wrong.status,
                "valid_example": correct.status, "terminal": correct.terminal,
            })
        except (StackConfigurationError, StackTechnicalError) as error:
            results.append({"skill": item.skill_key, "error": type(error).__name__})
    print(json.dumps(results, indent=2))
    completed = {row["skill"] for row in results if row.get("terminal")}
    return (
        completed != {row["skill"] for row in results}
        or any(row.get("invalid_example") != "invalid" or row.get("valid_example") != "valid"
               for row in results)
    )


if __name__ == "__main__":
    sys.exit(main())
