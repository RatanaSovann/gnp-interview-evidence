"""Stage 4: grounded Q&A.

  1. candidate_passages()  every note line from every interview is a candidate (id, speaker, heading, positions).
                           The interviews are small enough to give the model all of them, so "retrieval" is
                           simply taking every line. A larger corpus would rank and keep the top K here.
  2. ask_question()        the model answers only from the candidates, as points, each backed by quotes.
  3. check_answer()        plain code. Every quote goes through the same verifier as the extracts. A point is
                           kept only if all its quotes verify. If no point survives, or the model says the
                           passages don't answer the question, the answer is exactly NOT_IN_INTERVIEWS.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import anthropic

from evidence.extract import ask_model
from evidence.loader import PROJECT_ROOT, Interview
from evidence.verifier import quoted_passages, verify

NOT_IN_INTERVIEWS = "Not in the interviews."
QA_PROMPT = PROJECT_ROOT / "prompts" / "qa_v1.md"


def candidate_passages(interviews: list[Interview]) -> list[dict]:
    """Every note line (not the header line, headings or blank lines) as a candidate passage."""
    candidates = []
    for interview in interviews:
        for line in interview.lines:
            text = line.text.strip()
            is_heading = line.heading is not None and text == line.heading
            if line.number == 1 or not text or is_heading:
                continue
            candidates.append({
                "id": f"c{len(candidates) + 1}",
                "file": interview.file,
                "speaker": interview.speaker,
                "heading": line.heading,
                "line": line.number,
                "text": text[2:] if text.startswith("- ") else text,
            })
    return candidates


def build_prompt(question: str, candidates: list[dict]) -> str:
    passages = "\n".join(
        f"[{c['id']}] ({c['speaker']}{' · ' + c['heading'] if c['heading'] else ''}) {c['text']}" for c in candidates
    )
    template = QA_PROMPT.read_text(encoding="utf-8")
    return template.replace("{{QUESTION}}", question.strip()).replace("{{PASSAGES}}", passages)


def answer_schema(candidates: list[dict]) -> dict:
    quote = {
        "type": "object",
        "properties": {"candidate_id": {"type": "string", "enum": [c["id"] for c in candidates]},
                       "quote": {"type": "string"}},
        "required": ["candidate_id", "quote"], "additionalProperties": False,
    }
    point = {
        "type": "object",
        "properties": {"text": {"type": "string"}, "quotes": {"type": "array", "items": quote}},
        "required": ["text", "quotes"], "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"answerable": {"type": "boolean"}, "points": {"type": "array", "items": point}},
        "required": ["answerable", "points"], "additionalProperties": False,
    }


def check_answer(output: dict, candidates: list[dict], interviews: list[Interview]) -> dict:
    """Verify every quote in the model's answer. Returns {answer, points, dropped}.

    answer is NOT_IN_INTERVIEWS exactly when nothing verified survives; otherwise None and `points` holds the
    answer, each point with its verified quotes (positions, speaker, heading and type all from code).
    """
    by_id = {c["id"]: c for c in candidates}
    by_file = {i.file: i for i in interviews}
    points, dropped = [], []

    for point in output["points"] if output["answerable"] else []:
        quotes, problems = [], []
        for q in point["quotes"]:
            candidate = by_id.get(q["candidate_id"])
            if candidate is None:
                problems.append(f"unknown passage id {q['candidate_id']!r}")
                continue
            result = verify(q["quote"], by_file[candidate["file"]])
            if not result.verified:
                problems.append(f"{q['quote']!r}: {result.reason}")
                continue
            interview = by_file[candidate["file"]]
            quotes.append({
                "text": interview.text[result.start:result.end],  # the file's own text, cut by position
                "speaker": result.speaker, "file": result.file, "heading": result.heading,
                "type": result.type, "start": result.start, "end": result.end,
                "line": interview.line_at(result.start).number,
                "quotes": [  # quotations inside an interviewer note, for highlighting in place
                    {"text": interview.text[s:e], "start": s, "end": e, "type": "direct_quote"}
                    for s, e in quoted_passages(interview, result.start, result.end)
                ],
            })
        if quotes and not problems:
            points.append({"text": point["text"], "quotes": quotes})
        else:
            dropped.append({"text": point["text"], "problems": problems or ["no quotes"]})

    return {"answer": None if points else NOT_IN_INTERVIEWS, "points": points, "dropped": dropped}


def ask_question(question: str, interviews: list[Interview], client: anthropic.Anthropic | None = None) -> dict:
    """Ask, verify, and return the checked answer plus what the model proposed (for the log)."""
    if not question.strip():
        raise ValueError("empty question")
    candidates = candidate_passages(interviews)
    raw = ask_model(QA_PROMPT, build_prompt(question, candidates), answer_schema(candidates), client, effort="low")
    checked = check_answer(raw["output"], candidates, interviews)
    return {"question": question.strip(), "model": raw["model"], "prompt": raw["prompt"],
            "asked_at": raw["generated_at"], **checked, "model_output": raw["output"]}


def format_answer(result: dict) -> str:
    """Plain-text answer for the command line."""
    if result["answer"] == NOT_IN_INTERVIEWS:
        return NOT_IN_INTERVIEWS
    lines = []
    for n, point in enumerate(result["points"], start=1):
        lines.append(f"{n}. {point['text']}")
        for q in point["quotes"]:
            where = f"{q['file']}, line {q['line']}, chars {q['start']}-{q['end']}"
            lines.append(f'     "{q["text"]}"\n       - {q["speaker"]}'
                         f'{" · " + q["heading"] if q["heading"] else ""} · {q["type"]} · {where}')
    return "\n".join(lines)


def log_answer(path: Path, result: dict) -> None:
    """Append one Q&A to a JSON-lines log, so every answer shown can be audited later."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({**result, "logged_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                           ensure_ascii=False) + "\n")
