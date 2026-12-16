"""Stage 2: the model proposes; code checks and decides.

Two modes:
  discover_themes()   model proposes a theme list (id + one-line statement). A person reviews it as themes.json.
  propose_extracts()  model sorts extracts into the fixed themes from themes.json. It cannot add themes.

Everything after the model call is plain code (verify_proposals):
  - every proposed extract is checked word for word against its file (evidence.verifier)
  - speaker, heading, type, verified, start and end come from the file, never from the model
  - every quotation inside a verified extract is stored in its `quotes` list with its own positions; it is
    highlighted inside its bullet and is not counted as a new passage
  - extracts under 4 words are flagged `short` so they are never picked as a theme's top extract
  - a passage under more than one theme keeps a record in each, and each lists the others in `also_in`
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import anthropic

from evidence.loader import PROJECT_ROOT, Interview
from evidence.verifier import quoted_passages, verify

MODEL = "claude-opus-5-5"  # pinned: no fallback to another model
DISCOVER_PROMPT = PROJECT_ROOT / "prompts" / "discover_themes_v2.md"
EXTRACT_PROMPT = PROJECT_ROOT / "prompts" / "extraction_v5.md"
SHORT_WORDS = 4  # extracts with fewer words than this are flagged `short`


# ---------- prompts and schemas ----------

def build_prompt(template: Path, interviews: list[Interview], themes: list[dict] | None = None) -> str:
    blocks = "\n\n".join(
        f'<interview file="{i.file}" speaker="{i.speaker}">\n{i.text.strip()}\n</interview>' for i in interviews
    )
    prompt = template.read_text(encoding="utf-8").replace("{{INTERVIEWS}}", blocks)
    if themes is not None:
        prompt = prompt.replace("{{THEMES}}", "\n".join(f"- {t['id']}: {t['statement']}" for t in themes))
    return prompt


def _object(properties: dict) -> dict:
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def discover_schema() -> dict:
    theme = _object({"id": {"type": "string"}, "statement": {"type": "string"}})
    return _object({"themes": {"type": "array", "items": theme}})


def extract_schema(interviews: list[Interview], themes: list[dict]) -> dict:
    """theme_id and file are limited to the fixed theme ids and the real file names."""
    extract = _object({
        "theme_id": {"type": "string", "enum": [t["id"] for t in themes]},
        "file": {"type": "string", "enum": [i.file for i in interviews]},
        "text": {"type": "string"},
        "reason": {"type": "string"},
    })
    return _object({"extracts": {"type": "array", "items": extract}})


# ---------- model calls (the only code that talks to the model) ----------

def ask_model(template: Path, prompt: str, schema: dict, client: anthropic.Anthropic | None,
              effort: str = "medium") -> dict:
    """One structured-output call to the pinned model. Returns {model, prompt, generated_at, output}."""
    client = client or anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
    with client.messages.stream(
        model=MODEL,
        max_tokens=32000,
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        message = stream.get_final_message()

    if message.stop_reason == "refusal":
        raise RuntimeError(f"model declined the request: {message.stop_details}")
    if message.stop_reason == "max_tokens":
        raise RuntimeError("model output was cut off at max_tokens; the JSON is incomplete")
    text = next(block.text for block in message.content if block.type == "text")
    return {
        "model": message.model,
        "prompt": template.name,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "output": json.loads(text),
    }


def discover_themes(interviews: list[Interview], client: anthropic.Anthropic | None = None) -> dict:
    return ask_model(DISCOVER_PROMPT, build_prompt(DISCOVER_PROMPT, interviews), discover_schema(), client)


def propose_extracts(interviews: list[Interview], themes: list[dict],
                     client: anthropic.Anthropic | None = None) -> dict:
    prompt = build_prompt(EXTRACT_PROMPT, interviews, themes)
    return ask_model(EXTRACT_PROMPT, prompt, extract_schema(interviews, themes), client)


# ---------- themes.json ----------

def load_themes(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"{path.name} not found. Run `python run_pipeline.py --discover` first.")
    themes = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(themes, list) or not themes:
        raise ValueError(f"{path.name} must be a non-empty list of themes")
    for t in themes:
        if not isinstance(t, dict) or not str(t.get("id", "")).strip() or not str(t.get("statement", "")).strip():
            raise ValueError(f"{path.name}: every theme needs a non-empty 'id' and 'statement': {t!r}")
    ids = [t["id"] for t in themes]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{path.name}: theme ids must be unique")
    return [{"id": t["id"], "statement": t["statement"]} for t in themes]


def write_themes(path: Path, themes: list[dict]) -> None:
    path.write_text(json.dumps(themes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ---------- verification (plain code, no model) ----------

def _new_record(theme_id: str, text: str, file: str, reason: str) -> dict:
    return {
        "theme_id": theme_id, "text": text, "speaker": None, "file": file, "heading": None,
        "type": None, "verified": False, "start": None, "end": None, "source_text": None,
        "reason": reason,           # why it supports the theme (from the model)
        "quotes": [],               # quotations inside this passage, found by code: {text, start, end, type}
        "short": False,             # under SHORT_WORDS words: never a theme's top extract
        "also_in": [],              # other themes that cite the same passage
        "failure_reason": None,     # why verification failed
    }


def _fill_from_file(record: dict, interview: Interview, start: int, end: int, quote_type: str) -> dict:
    source_text = interview.text[start:end]
    record.update(
        speaker=interview.speaker, heading=interview.line_at(start).heading, type=quote_type,
        verified=True, start=start, end=end, source_text=source_text,
        short=len(source_text.split()) < SHORT_WORDS,
        quotes=[
            {"text": interview.text[s:e], "start": s, "end": e, "type": "direct_quote"}
            for s, e in quoted_passages(interview, start, end)
        ],
    )
    return record


def check_extract(proposed: dict, by_file: dict[str, Interview], theme_ids: set[str]) -> dict:
    """Build one record from a model proposal. Only theme_id, text, file and reason come from the model."""
    record = _new_record(proposed["theme_id"], proposed["text"], proposed["file"], proposed["reason"])
    interview = by_file.get(proposed["file"])
    if proposed["theme_id"] not in theme_ids:
        record["failure_reason"] = f"unknown theme {proposed['theme_id']!r} (not in themes.json)"
        return record
    if interview is None:
        record["failure_reason"] = f"unknown file {proposed['file']!r}"
        return record

    record["speaker"] = interview.speaker
    result = verify(proposed["text"], interview)
    if not result.verified:
        record["failure_reason"] = result.reason
        # Say so if the text is real but was attributed to the wrong person.
        elsewhere = [f for f, other in by_file.items() if f != proposed["file"] and verify(proposed["text"], other).verified]
        if elsewhere:
            record["failure_reason"] += f"; but found word for word in {', '.join(elsewhere)} (wrong attribution)"
        return record
    return _fill_from_file(record, interview, result.start, result.end, result.type)


def verify_proposals(output: dict, interviews: list[Interview], themes: list[dict]) -> list[dict]:
    """Turn the model's proposals into checked extract records."""
    by_file = {i.file: i for i in interviews}
    theme_ids = {t["id"] for t in themes}
    records, seen = [], set()
    for proposed in output["extracts"]:
        record = check_extract(proposed, by_file, theme_ids)
        if record["verified"]:
            key = (record["theme_id"], record["file"], record["start"], record["end"])
            if key in seen:  # the same passage under the same theme counts once
                continue
            seen.add(key)
        records.append(record)

    link_shared_passages(records)
    return records


def link_shared_passages(records: list[dict]) -> None:
    """Fill `also_in`: the other themes that cite exactly the same passage (same file, start and end)."""
    themes_by_span: dict[tuple, list[str]] = {}
    for r in records:
        if r["verified"]:
            themes_by_span.setdefault((r["file"], r["start"], r["end"]), []).append(r["theme_id"])
    for r in records:
        if r["verified"]:
            span_themes = themes_by_span[(r["file"], r["start"], r["end"])]
            r["also_in"] = sorted(set(span_themes) - {r["theme_id"]})


# ---------- counting ----------

def count_summary(records: list[dict]) -> dict:
    """Count each passage once, however many themes cite it. A quote inside a bullet is not a new passage.

    passages                  distinct verified spans (file, start, end)
    passages_with_quotes      passages that are a direct quote or contain one
    quotes_and_notes_verified every verified piece of text: each passage, plus each quote inside a note
    theme_links               verified records (a passage under two themes counts twice here)
    """
    verified = [r for r in records if r["verified"]]
    passages = {(r["file"], r["start"], r["end"]): r for r in verified}
    inner_quotes = {(r["file"], q["start"], q["end"]) for r in passages.values() for q in r["quotes"]}
    return {
        "passages": len(passages),
        "passages_with_quotes": sum(r["type"] == "direct_quote" or bool(r["quotes"]) for r in passages.values()),
        "quotes_and_notes_verified": len(passages.keys() | inner_quotes),
        "theme_links": len(verified),
        "failures": len(records) - len(verified),
    }


def headline(counts: dict) -> str:
    return (f"{counts['passages']} passages ({counts['passages_with_quotes']} contain direct quotes) · "
            f"{counts['quotes_and_notes_verified']} quotes and notes verified word-for-word · "
            f"{counts['failures']} failures")


def write_extracts(path: Path, raw: dict, themes: list[dict], records: list[dict],
                   must_find: list[dict] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": raw["generated_at"],
        "model": raw["model"],
        "prompt": raw["prompt"],
        "themes": themes,
        "counts": count_summary(records),
        "must_find": must_find,  # None when tests/must_find.json is missing (check skipped)
        "extracts": records,
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
