"""Ask the interviews a question.

    python ask.py "Why are decisions slow?"

Prints an answer backed by quotes that were verified word for word against the files,
or exactly "Not in the interviews." Every answer is appended to outputs/qa_log.jsonl.
"""

import sys

from evidence.loader import PROJECT_ROOT, load_interviews
from evidence.qa import ask_question, format_answer, log_answer

QA_LOG = PROJECT_ROOT / "outputs" / "qa_log.jsonl"


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        print(__doc__)
        return 2
    result = ask_question(sys.argv[1], load_interviews())
    log_answer(QA_LOG, result)
    print(format_answer(result))
    if result["dropped"]:
        print(f"\n({len(result['dropped'])} point(s) dropped because a quote did not verify; see {QA_LOG.name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
