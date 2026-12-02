"""Persist a terminal Claude batch result. Run one coordinator per work directory."""
import argparse
import csv
import io
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from datetime import datetime, timezone


GROUPS = {
    "paper_meta": "paper_id pmid journal year doi title data_type host sample_count_reported sequencing_platform paired_end bioproject_accession accession_type accession_url first_affiliation country",
    "workflow": "total_steps summary:workflow_summary has_diff_abundance has_ml has_functional",
    "assessment": "specification_tier gap_profile tools_profile databases_profile clarity_profile tier_justification",
    "data": "summary:data_summary github_found github_url",
    "claims": "summary:claims_summary",
    "level3": "profile:level3_profile questions_summary:level3_questions_summary",
    "": "reproducibility_verdict status error:error_type retry_count runtime_seconds",
}
COLUMNS = """paper_id pmid journal year doi title data_type host sample_count_reported
sequencing_platform paired_end total_steps specification_tier gap_profile tools_profile
databases_profile clarity_profile workflow_summary has_diff_abundance has_ml has_functional
bioproject_accession accession_type accession_url first_affiliation country data_summary
github_found github_url claims_summary level3_profile level3_questions_summary tier_justification
reproducibility_verdict status error_type retry_count runtime_seconds""".split()


def json_read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def atomic_write(path, function):
    with NamedTemporaryFile("w", encoding="utf-8", newline="", dir=str(path.parent),
                            delete=False) as stream:
        tmp = Path(stream.name)
        try:
            function(stream)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            tmp.unlink()
            raise
    try:
        os.replace(str(tmp), str(path))
    finally:
        if tmp.exists():
            tmp.unlink()


def put_json(path, value):
    atomic_write(path, lambda stream: json.dump(value, stream, ensure_ascii=False))


def flatten(result):
    row = {}
    for group, fields in GROUPS.items():
        values = result.get(group, {}) if group else result
        for field in fields.split():
            key, _, output = field.partition(":")
            value = values.get(key)
            text = "" if value is None else str(value).lower() if isinstance(value, bool) else str(value)
            row[output or key] = " ".join(text.replace("\t", " ").splitlines())
    if not row["paper_id"].strip() or row["status"].lower() not in {"ok", "error", "failed"}:
        raise ValueError("Expected a stable paper_id and a terminal status")
    return row


def persist(workdir, result, replay=None):
    row = flatten(result)
    key = row["paper_id"]
    cp = workdir / "batch_checkpoint.json"
    state = json_read(cp) if cp.exists() else {}
    papers = state.setdefault("papers", {})
    old = papers.get(key, {})
    retries = int(row["retry_count"] or old.get("retries", old.get("retry_count", 0)))
    runtime = float(row["runtime_seconds"] or 0)
    tsv = Path(state.get("output_tsv") or "batch_survey_results.tsv")
    if not tsv.is_absolute():
        tsv = workdir / tsv
    tsv = tsv.resolve()
    if tsv.suffix.lower() != ".tsv" or workdir not in tsv.parents:
        raise ValueError("Batch output must be a TSV in the selected work directory")
    journal = workdir / ".batch-pending.json"
    # Rewrite only for an existing result, replay, or legacy tables without our index.
    if replay is None:
        rewrite = tsv.exists() and tsv.stat().st_size > 0 and (
            old.get("tsv_row_written") or old.get("status") in {"done", "failed"}
            or not state.get("tsv_index_ready"))
        offset = None if rewrite else (tsv.stat().st_size if tsv.exists() else 0)
        put_json(journal, {"result": result, "append_offset": offset, "tsv": str(tsv)})
    else:
        if str(tsv) != replay["tsv"]:
            raise ValueError("Checkpoint and pending write point to different tables")
        offset = replay["append_offset"]
        rewrite = offset is None
    def upsert(stream):
        writer = csv.DictWriter(stream, COLUMNS, dialect="excel-tab", lineterminator="\n")
        writer.writeheader()
        with tsv.open(encoding="utf-8-sig", newline="") as prior:
            reader = csv.DictReader(prior, dialect="excel-tab")
            if reader.fieldnames != COLUMNS:
                raise ValueError("Existing TSV has a different header")
            for item in reader:
                if item["paper_id"] == key:
                    continue
                writer.writerow(item)
                prior_state = papers.setdefault(item["paper_id"], {})
                prior_state.update(tsv_row_written=True, status="done" if item["status"].lower() == "ok" else "failed")
        writer.writerow(row)

    if rewrite:
        atomic_write(tsv, upsert)
    else:
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, COLUMNS, dialect="excel-tab", lineterminator="\n")
        if offset == 0:
            writer.writeheader()
        writer.writerow(row)
        payload = buffer.getvalue().encode("utf-8")
        with tsv.open("a+b") as out:
            size = out.tell()
            if offset < 0 or not offset <= size <= offset + len(payload):
                raise ValueError("TSV length no longer matches the pending append")
            out.seek(offset)
            suffix = out.read()
            if not payload.startswith(suffix):
                raise ValueError("TSV has changed outside the batch coordinator")
            out.seek(0, os.SEEK_END)
            out.write(payload[len(suffix):])
            out.flush()
            os.fsync(out.fileno())
    papers[key] = dict(old, tsv_row_written=True, status="done" if row["status"].lower() == "ok" else "failed",
                       retries=retries, runtime_s=runtime, error_type=row["error_type"] or None)
    if result.get("source_fingerprint"):
        papers[key]["source_fingerprint"] = result["source_fingerprint"]
    state.update(tsv_index_ready=True, output_tsv=str(tsv), updated_at=datetime.now(timezone.utc).isoformat())
    state["completed"] = sum(item.get("status") == "done" for item in papers.values())
    state["failed"] = sum(item.get("status") == "failed" for item in papers.values())
    state["total"] = max(state.get("total", 0), len(papers))
    state["pending"] = state["total"] - state["completed"] - state["failed"]
    put_json(cp, state)
    journal.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workdir", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--recover", action="store_true")
    mode.add_argument("result", type=Path, nargs="?")
    args = parser.parse_args()
    workdir = args.workdir.resolve()
    journal = workdir / ".batch-pending.json"
    if journal.exists():
        pending = json_read(journal)
        persist(workdir, pending["result"], pending)
    if args.result:
        persist(workdir, json_read(args.result))


if __name__ == "__main__":
    main()
