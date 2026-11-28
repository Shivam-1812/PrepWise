"""Seed one pre-made candidate with a finished session so the demo works even if the live run fails.

Everything goes through the real pipeline (speech analysis, difficulty engine, aggregation,
report builder, memory), so the seeded report matches what a live session would produce.
"""

from typing import Any, Dict, List

from analysis.speech import analyze_speech
from interview import questions as Q
from interview.difficulty import DifficultyEngine, is_confident
from planner.generator import build_session_config, days_until, fallback_plan
from profile.parser import heuristic_parse, normalize_profile
from profile.skillcheck import heuristic_skill_check
from providers import ProviderRegistry
from report.builder import end_session

RESUME = """Alex Chen
alex.chen@prepwise.dev
Summary
Final-year computer science student focused on backend engineering.
Skills
Languages: Python, JavaScript, Rust
Frameworks: React, FastAPI, Kubernetes
Experience
Backend Intern - Acme Corp (Jun 2026 - Aug 2026)
- Built REST endpoints with Python and FastAPI serving 2k requests per day.
- Wrote React dashboards for internal ops teams.
Projects
Campus Marketplace
- Full-stack marketplace for students using React, FastAPI and Python. Tech: React, FastAPI, Python
Education
B.Tech Computer Science, State Institute of Technology, 2027
"""

# (question id or None for resume opener, answer, duration_sec, eye_contact_pct, pause_count)
SCRIPT: List[Dict[str, Any]] = [
    {"qid": "arr-m1", "dur": 38, "eye": 78, "pauses": 0,
     "answer": "I would walk the array once and keep a hash map of values I have already seen. For each element I check whether target minus that element is in the map because that gives the pair in one pass. That is O(n) time and O(n) space instead of a nested loop which is O(n squared)."},
    {"qid": "hash-m1", "dur": 41, "eye": 74, "pauses": 1,
     "answer": "Collisions happen when two keys map to the same bucket. The common fix is chaining where each bucket holds a linked list, or open addressing where you probe for another slot. As the load factor grows there are more collisions so tables resize and rehash, for example when the load factor passes about 0.75."},
    {"qid": "tree-m1", "dur": 33, "eye": 55, "pauses": 2,
     "answer": "Um, I think you just check that the left child is smaller and the right child is bigger, like for each node, basically, and that should be it I guess."},
    {"qid": "db-m1", "dur": 30, "eye": 48, "pauses": 3,
     "answer": "An index is like, um, a thing that makes the database faster. I think you should add as many as possible, basically, because faster is better, you know."},
    {"qid": "__code__", "dur": 36, "eye": 70, "pauses": 1, "code": {"passed": 3, "total": 4},
     "answer": "I used a stack because every closing bracket must match the most recent opening one. The loop is O(n) time and O(n) space in the worst case. It failed one case because I forgot the empty stack check before popping."},
    {"qid": "hr-1", "dur": 62, "eye": 72, "pauses": 1,
     "answer": "During my internship at Acme two of us disagreed about how to structure an API. My task was to deliver the endpoints by Friday. I set up a short call, listed the trade-offs of each design, and proposed we benchmark both. As a result we picked the simpler one, delivered a day early and I learned to resolve disagreements with data."},
    {"qid": "hr-2", "dur": 40, "eye": 60, "pauses": 2,
     "answer": "Once I missed a deadline for a college project. I should have asked for help earlier. I learned a lot from it and now I start earlier."},
]


async def seed_demo(providers: ProviderRegistry, user: Dict[str, Any]) -> Dict[str, Any]:
    store = providers.store
    for s in store.list_sessions(user["id"]):
        if s["state"].get("seeded"):
            return {"session_id": s["id"], "created": False}

    parsed = normalize_profile(heuristic_parse(RESUME))
    checks = heuristic_skill_check(parsed)
    skill_check = {"skills": checks, "flagged": [c for c in checks if not c["evidence_found"] or c["depth"] == "shallow"],
                   "checked_by": "heuristic", "parsed_by": "heuristic"}
    store.save_profile(user["id"], source_type="resume_pdf", raw_text=RESUME, parsed=parsed, skill_check=skill_check)

    config = build_session_config(company_id="amazon", role="SDE-1", rounds=["Technical", "Coding", "HR"], persona="strict")
    plan_body = fallback_plan(num_days=days_until(None), role="SDE-1", culture_id=config["culture"],
                              flagged=[f["skill"] for f in skill_check["flagged"]], weaknesses=[])
    plan_body.update(generated_by="seed", num_days=len(plan_body["days"]))
    plan = store.save_plan(user["id"], company=config["company_label"], role="SDE-1", rounds=config["rounds"],
                           interview_date=None, persona="strict", culture=config["culture"], plan=plan_body, session_config=config)

    schedule = ["Technical"] * 4 + ["Coding", "HR", "HR"]
    engine = DifficultyEngine(level=config["starting_difficulty"])
    state = {"config": config, "schedule": schedule, "engine": engine.to_state(), "asked_ids": [], "asked_topics": [],
             "current_question": None, "weaknesses": [], "memory_applied": [], "events": [], "pending_code": None, "seeded": True}
    session = store.create_session(user["id"], plan_id=plan["id"], company=config["company_label"], role="SDE-1",
                                   persona="strict", difficulty=config["starting_difficulty"], state=state)

    for i, step in enumerate(SCRIPT):
        round_type = schedule[i]
        if step["qid"] == "__code__":
            prob = Q.problem("valid-parentheses")
            question = f"Here's a coding problem: {prob['title']}. {prob['statement']}"
            entry, topic = None, prob["topic"]
            ratio = step["code"]["passed"] / step["code"]["total"]
            score = round(0.7 * ratio * 10 + 0.3 * 8.0, 1)
            ev = {"score": score, "topic": topic, "question_id": prob["id"], "missing": ["a solution that passes all tests"],
                  "feedback": f"{step['code']['passed']}/{step['code']['total']} tests passed. Good explanation.",
                  "better_answer": "Handle the empty-stack case before popping, then confirm the stack is empty at the end.",
                  "hint": ""}
            code = {**step["code"], "language": "python", "pass_ratio": ratio, "runs": 2, "review": None}
        else:
            entry = Q.bank_entry(step["qid"])
            question, topic, code = entry["text"], entry["topic"], None
            ev = Q.heuristic_eval(entry, question, step["answer"], "strict", round_type)
            ev["question_id"] = entry["id"]
        ev["correct"] = "true" if ev["score"] >= 7 else "partial" if ev["score"] >= 4 else "false"
        speech = analyze_speech(step["answer"], step["dur"], pause_count=step["pauses"], behavioral=round_type == "HR")
        confident = is_confident(step["eye"], speech["fillers_per_100_words"])
        difficulty_at_ask = engine.level
        tr = engine.step(ev["correct"], confident)
        ev.update(speech=speech, round=round_type, transition=tr.as_dict(), confident=confident)
        store.add_turn(session["id"], turn_index=i, round_type=round_type, difficulty=difficulty_at_ask, question=question,
                       answer=step["answer"], duration_sec=step["dur"],
                       telemetry={"eye_contact_pct": step["eye"], "pause_count": step["pauses"], "interrupted": False, "code": code},
                       evaluation=ev, score=ev["score"])

    state["engine"] = engine.to_state()
    state["events"] = [{"type": "tab_switch", "round": "Coding", "ts": 0}]
    fresh = store.update_session(session["id"], state=state, difficulty=engine.level)
    await end_session(providers, fresh)
    return {"session_id": session["id"], "created": True}
