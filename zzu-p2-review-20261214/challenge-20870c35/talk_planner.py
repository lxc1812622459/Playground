"""Audience- and duration-calibrated academic talk planner, selection-rationale auditor, and Q&A defense pack generator."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from font_utils import contains_cjk

AUDIENCE_PROFILES: dict[str, dict] = {
    "general": {"min_bg_ratio": 0.18, "max_bg_ratio": 0.40, "min_results_ratio": 0.25, "label": "General / Broad Scientific"},
    "cross_disciplinary": {"min_bg_ratio": 0.15, "max_bg_ratio": 0.35, "min_results_ratio": 0.30, "label": "Cross-Disciplinary"},
    "domain_expert": {"min_bg_ratio": 0.05, "max_bg_ratio": 0.22, "min_results_ratio": 0.45, "label": "Domain Experts / Conference Peers"},
    "committee": {"min_bg_ratio": 0.08, "max_bg_ratio": 0.25, "min_results_ratio": 0.45, "label": "Thesis / Review Committee"},
    "group_meeting": {"min_bg_ratio": 0.05, "max_bg_ratio": 0.20, "min_results_ratio": 0.50, "label": "Lab Group Meeting / Advisor"},
}

QA_CATEGORIES = {"mechanism", "data_stats", "baseline_control", "limitations"}
EVIDENCE_LEVELS = {"direct_empirical", "supporting", "preliminary", "limitation", "context"}


def _estimate_speaking_seconds(text: str) -> float:
    t = text.strip()
    if not t:
        return 0.0
    if contains_cjk(t):
        # ~220 CJK chars per minute -> ~3.67 chars/sec
        return round(len(t) / 3.67, 1)
    # ~135 English words per minute -> ~2.25 words/sec
    return round(len(t.split()) / 2.25, 1)


def audit_talk_plan(plan: dict) -> dict:
    errors: list[str] = []
    warnings: list[str] = []

    audience = plan.get("audience", "domain_expert")
    profile = AUDIENCE_PROFILES.get(audience, AUDIENCE_PROFILES["domain_expert"])
    max_sec = float(plan.get("max_seconds", 600))
    pages = plan.get("pages", [])
    if not pages:
        errors.append("Talk plan has 0 slides")

    main_pages = [p for p in pages if p.get("role") != "backup"]
    backup_pages = [p for p in pages if p.get("role") == "backup"]

    total_sec = sum(float(p.get("seconds", 0)) for p in main_pages)
    if total_sec <= 0:
        errors.append("Main slides must declare positive speaking seconds")
    elif total_sec > max_sec:
        errors.append(f"Main talk duration {total_sec:.0f}s exceeds budget {max_sec:.0f}s")
    elif total_sec < max_sec * 0.60:
        warnings.append(f"Main talk duration {total_sec:.0f}s uses <60% of budget {max_sec:.0f}s")

    role_secs: dict[str, float] = {}
    pacing_rows = []
    for idx, p in enumerate(main_pages, start=1):
        role = p.get("role", "content")
        sec = float(p.get("seconds", 0))
        role_secs[role] = role_secs.get(role, 0.0) + sec
        if sec <= 0:
            errors.append(f"Slide {idx} missing positive speaking duration")
        if not p.get("claim", "").strip():
            errors.append(f"Slide {idx} missing single takeaway claim")
        if not p.get("sources"):
            errors.append(f"Slide {idx} missing primary source locators")
        ev_lvl = p.get("evidence_strength")
        if ev_lvl and ev_lvl not in EVIDENCE_LEVELS:
            warnings.append(f"Slide {idx} unknown evidence_strength '{ev_lvl}'")

        notes = str(p.get("notes", "")).strip()
        est_sec = _estimate_speaking_seconds(notes)
        if not notes:
            warnings.append(f"Slide {idx} missing speaker notes")
        elif sec > 0 and est_sec > sec * 1.45:
            warnings.append(f"Slide {idx} speaker notes (~{est_sec:.0f}s) significantly exceed allocated {sec:.0f}s")
        pacing_rows.append({"page": idx, "role": role, "claim": p.get("claim", ""), "allocated_s": sec, "estimated_notes_s": est_sec, "evidence_strength": ev_lvl or "unspecified"})

    # Audience-calibrated time allocation check
    if total_sec > 0 and len(main_pages) >= 4:
        bg_sec = role_secs.get("title", 0.0) + role_secs.get("motivation", 0.0) + role_secs.get("background", 0.0)
        res_sec = role_secs.get("method", 0.0) + role_secs.get("results", 0.0) + role_secs.get("comparison", 0.0)
        bg_ratio = bg_sec / total_sec
        res_ratio = res_sec / total_sec
        if bg_ratio > profile["max_bg_ratio"]:
            warnings.append(f"Background/title takes {bg_ratio:.0%} of time (>{profile['max_bg_ratio']:.0%} recommended for '{audience}' audience)")
        if res_ratio < profile["min_results_ratio"]:
            warnings.append(f"Method+Results take {res_ratio:.0%} of time (<{profile['min_results_ratio']:.0%} recommended for '{audience}' audience)")

    # Selection trade-off log (kept vs omitted/deferred for auditable editorial decisions)
    editorial_decisions = plan.get("selection_log", [])
    if not editorial_decisions:
        warnings.append("Missing selection_log documenting what source material was kept vs omitted/deferred to backup")

    # Q&A Defense Matrix check
    qa_bank = list(plan.get("qa_bank", []))
    for p in pages:
        qa_bank.extend(p.get("qa", []))
    cats_covered = set()
    for q in qa_bank:
        if not str(q.get("question") or "").strip() or not str(q.get("answer") or "").strip():
            errors.append("Every Q&A entry needs a question and answer")
        refs = q.get("source") or []
        if isinstance(refs,str):
            refs = [k.strip() for k in re.split(r"[,，;；]",refs) if k.strip()]
        evidence = plan.get("evidence",{})
        for key in refs:
            if evidence and key not in evidence and re.fullmatch(r"E[\d_][\w.-]*",key):
                errors.append(f"Unresolved Q&A source: {key}")
        for fact in q.get("facts",[]):
            key = fact["source"]
            literal = fact["literal"].strip()
            quote = evidence.get(key,{}).get("quote","")
            if key not in refs or not literal or literal not in quote or literal not in q.get("answer",""):
                errors.append(f"Q&A fact differs from cited evidence: {key} / {literal}")
        for number in re.findall(r"(?:slide\s*|第\s*)(\d+)",str(q.get("slide_ref","")),re.I):
            if not 1<=int(number)<=len(pages):
                errors.append(f"Q&A references a nonexistent slide: {number}")
        if not q.get("source"):
            errors.append(f"Q&A item missing primary source locator: '{q.get('question', '')[:40]}'")
        cat = q.get("category")
        if cat:
            cats_covered.add(cat)
    if not qa_bank:
        warnings.append("No anticipated Q&A defense items prepared")
    elif len(cats_covered) < 2:
        warnings.append(f"Q&A defense only covers categories {sorted(cats_covered)}; aim to cover mechanism/data_stats/baseline_control/limitations")

    status = "fail" if errors else ("pass_with_warnings" if warnings else "pass")
    return {
        "status": status,
        "goal": plan.get("goal", ""),
        "audience": audience,
        "audience_label": profile["label"],
        "main_slide_count": len(main_pages),
        "backup_slide_count": len(backup_pages),
        "planned_seconds": total_sec,
        "max_seconds": max_sec,
        "role_seconds": role_secs,
        "qa_count": len(qa_bank),
        "qa_categories_covered": sorted(cats_covered),
        "selection_decisions_count": len(editorial_decisions),
        "pacing": pacing_rows,
        "errors": errors,
        "warnings": warnings,
    }


def export_talk_artifacts(plan: dict, audit: dict, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    # 1. Structured Talk Outline & Editorial Selection Log
    lines = [
        f"# Academic Talk Blueprint — {plan.get('title', 'Presentation')}",
        f"- **Goal**: {plan.get('goal', 'N/A')} | **Audience**: `{audit['audience']}` ({audit['audience_label']})",
        f"- **Slides**: {audit['main_slide_count']} main + {audit['backup_slide_count']} backup | **Pacing**: {audit['planned_seconds']:.0f}s / {audit['max_seconds']:.0f}s",
        "",
        "## Slide-by-Slide Pacing & Claims",
        "| Slide | Role | Claim | Evidence Strength | Time (s) | Sources |",
        "| :---: | :--- | :--- | :--- | :---: | :--- |",
    ]
    for idx, p in enumerate(plan.get("pages", []), start=1):
        lines.append(
            f"| {idx} | {p.get('role', 'content')} | {p.get('claim', '')} | {p.get('evidence_strength', 'unspecified')} | {p.get('seconds', 0)} | {', '.join(p.get('sources', []))} |"
        )
    if plan.get("selection_log"):
        lines.extend(["", "## Editorial Selection Log (Kept vs Omitted / Deferred to Backup)"])
        for item in plan["selection_log"]:
            lines.append(f"- **[{item.get('decision', 'kept').upper()}]** {item.get('item', '')} — *{item.get('rationale', '')}* (`{item.get('source', '')}`)")
    outline_md = out_dir / "talk_outline.md"
    outline_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # 2. Q&A Defense Pack
    qa_lines = [f"# Anticipated Q&A Defense Pack — {plan.get('title', 'Presentation')}", ""]
    all_qa = list(plan.get("qa_bank", []))
    for idx, p in enumerate(plan.get("pages", []), start=1):
        for q in p.get("qa", []):
            all_qa.append({**q, "slide_ref": q.get("slide_ref", f"Slide {idx}")})
    for i, q in enumerate(all_qa, start=1):
        qa_lines.append(f"### Q{i} [{q.get('category', 'general')}] {q.get('question', '')}")
        qa_lines.append(f"- **Answer**: {q.get('answer', '')}")
        qa_lines.append(f"- **Slide / Backup Ref**: {q.get('slide_ref', 'N/A')} | **Primary Source**: `{q.get('source', '')}`\n")
    qa_md = out_dir / "qa_defense_pack.md"
    qa_md.write_text("\n".join(qa_lines), encoding="utf-8")

    audit_json = out_dir / "talk_plan_audit.json"
    audit_json.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"talk_outline": str(outline_md), "qa_defense_pack": str(qa_md), "talk_plan_audit": str(audit_json)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan", type=Path)
    ap.add_argument("--out-dir", type=Path)
    ap.add_argument("--fail-on-warning", action="store_true")
    args = ap.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    audit = audit_talk_plan(plan)
    if args.out_dir:
        audit["exported"] = export_talk_artifacts(plan, audit, args.out_dir)
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    if audit["status"] == "fail" or (args.fail_on_warning and audit["warnings"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
