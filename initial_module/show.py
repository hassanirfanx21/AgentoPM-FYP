# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# TERMINAL DISPLAY: prints what each stage produced, right after it finishes.
# WHY:  Kept apart from the stage files so those contain only the pipeline logic.
#       main.py calls show.stage(<node name>, <what the node returned>, <full state>).
# ───────────────────────────────────────────────────────────────────────────────────────────────
LINE = "─" * 86


def banner(title: str) -> None:
    print(f"\n{LINE}\n {title}\n{LINE}")


def short(text: str, n: int = 70) -> str:
    return text if len(text) <= n else text[: n - 3] + "..."


def stage1(u: dict, s: dict) -> None:
    banner("STAGE 1  Ingestion + prompt-injection guard + PII masking")
    print(f"   read {len(u['items']) + len(u['quarantined'])} feedback rows and {len(u['usage'])} usage features")
    print(f"   kept {len(u['items'])} | quarantined {len(u['quarantined'])} | personal details masked: {u['pii_masked']}")
    for q in u["quarantined"]:
        print(f"   BLOCKED  row {q['row']}: {short(q['text'])}")
    for it in u["items"]:
        if "_PROTECTED]" in it["text"]:
            print(f"   MASKED   {it['id']}: {short(it['text'], 75)}")


def stage2(u: dict, s: dict) -> None:
    a = u["ahp"]
    banner("STAGE 2  Analysis: themes, usage matrix, RICE + AHP ranking")
    print(f"   {len(s['items'])} items -> {len(u['themes'])} themes + {len(u['noise'])} noise "
          f"({', '.join(n['id'] for n in u['noise'])})")
    print(f"   AHP focus '{a['focus']}': weights Reach {a['reach']:.2f}  Impact {a['impact']:.2f}  "
          f"Confidence {a['confidence']:.2f}  Effort {a['effort']:.2f} | CR {a['cr']:.2f} "
          f"({'consistent' if a['consistent'] else 'INCONSISTENT'})")
    print(f"\n   {'#':>2}  {'theme':<34}{'ment':>5}  {'usage label':<24}{'R':>5}{'I':>4}{'C':>6}{'E':>4}{'prio':>7}  ledger")
    for t in u["themes"]:
        gate = "" if t["passes_gate"] else "  (below noise gate)"
        print(f"   {t['id']:>2}  {short(t['name'], 33):<34}{t['mentions']:>5}  {t['usage_label']:<24}"
              f"{t['reach']:>5}{t['impact']:>4}{t['confidence']:>6.2f}{t['effort']:>4}{t['priority']:>7.2f}"
              f"  {t['ledger']['tier']}{gate}")
    print("\n   keywords per theme (class-based TF-IDF):")
    for t in u["themes"]:
        print(f"   {t['id']:>2}  {', '.join(t['keywords'])}")
    named = {t["named_by"] for t in u["themes"]}
    print(f"   theme names and problem types by: {', '.join(sorted(named))}")


def stage3(u: dict, s: dict) -> None:
    banner("STAGE 3  Synthesis: PRDs, precedent check, stories, story points")
    for p in u["prds"]:
        t, g = p["theme"], p["grounding"]
        print(f"\n   [{t['id']}] {t['name']}  (priority {t['priority']:.2f})  -> {p['file']}")
        led = t["ledger"]
        print(f"       Confidence Ledger: {led['tier']} ({led['score']:.2f}) = volume {led['parts']['volume']:.2f}, "
              f"coherence {led['parts']['coherence']:.2f}, usage {led['parts']['usage']:.0f}, "
              f"diversity {led['parts']['diversity']:.2f}")
        if not p["alerts"]:
            print("       Precedent Engine: no similar past decision")
        for a in p["alerts"]:
            if a["match"]:
                print(f"       PRECEDENT ALERT: \"{a['theme']}\" was {a['decision']} on {a['date']} "
                      f"(similarity {a['similarity']:.2f}, gate 2 by {a['gate2']}). Reason: {a['reason']}")
            else:
                print(f"       Precedent Engine: \"{a['theme']}\" is similar ({a['similarity']:.2f}) but a "
                      f"different root cause, so no alert")
        print(f"       PRD text and stories written by: {p['written_by']}")
        for note in p.get("notes", []):
            print(f"       note: {note}")
        print(f"       Grounding check: {g['citations']} citations, {g['quotes']} quotes, "
              f"{'all verified' if g['ok'] else 'PROBLEMS: ' + str(g['bad_citations'] + g['bad_quotes'])}")
        e = p["epic"]
        print(f"       Epic: {e['epic']}")
        for st in e["stories"]:
            lint = "lint ok" if not st["lint_issues"] else "lint: " + "; ".join(st["lint_issues"])
            print(f"         - {short(st['title'], 52):<53} rubric {st['rubric_sum']:>2} -> "
                  f"{st['story_points']:>2} pts  ({lint})")
        print(f"       total story points: {e['total_points']}")


def stage4_prompt_header(payload: dict) -> None:
    banner("STAGE 4  Human review gate (the graph is PAUSED here)")
    print("   Nothing is published until you decide. a = approve, r = reject (reason needed), d = defer")


def stage4(u: dict, s: dict) -> None:
    print("\n   decisions recorded:")
    for tid, d in u["decisions"].items():
        print(f"     theme {tid}: {d['decision']:<9} {d['reason']}")


def stage5(u: dict, s: dict) -> None:
    banner("STAGE 5  Output")
    print(f"   published to tracker (simulated, approved only): {len(u['published'])} epic(s)")
    for e in u["published"]:
        print(f"     - {e}")
    print(f"   decisions saved to the Precedent Engine's memory: {u['remembered']}")


PRINTERS = {"stage1_ingestion": stage1, "stage2_analysis": stage2, "stage3_synthesis": stage3,
            "stage4_review": stage4, "stage5_output": stage5}


def stage(node: str, update: dict, state: dict) -> None:
    if node in PRINTERS and update:
        PRINTERS[node](update, state)
