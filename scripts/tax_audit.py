"""Audit the three tax apps to decide which to keep."""
import json, os, glob

SEP = "=" * 60
apps = {
    "prj_20260311_ba4d21": "Quartly",
    "prj_20260312_c2ab58": "SoloCFO",
    "prj_20260313_5d378c": "SnapDeduct",
}

for pid, name in apps.items():
    print(f"\n{SEP}")
    print(f"  {name} ({pid})")
    print(SEP)

    try:
        st = json.load(open(f"state/projects/{pid}.json"))
        print(f"Phase: {st['current_phase']} | Status: {st['status']}")
        qs = st.get("quality_score", "n/a")
        qa = st.get("quality_attempts", 0)
        print(f"Quality score: {qs} | Attempts: {qa}")
        errs = st.get("errors", [])
        print(f"Errors: {len(errs)}")
        for e in errs[-3:]:
            print(f"  - {str(e)[:120]}")
    except Exception as e:
        print(f"State: {e}")

    app_dir = f"outputs/{pid}/app"
    swift_files = glob.glob(f"{app_dir}/**/*.swift", recursive=True)
    total_lines = 0
    for sf in swift_files:
        try:
            total_lines += sum(1 for _ in open(sf))
        except:
            pass
    print(f"\nSwift files: {len(swift_files)} | Total lines: {total_lines:,}")

    for sf in sorted(swift_files):
        rel = sf.replace(app_dir + "/", "")
        try:
            lines = sum(1 for _ in open(sf))
        except:
            lines = 0
        print(f"  {rel} ({lines} lines)")

    yml = os.path.join(app_dir, "project.yml")
    has_yml = "YES" if os.path.exists(yml) else "NO"
    print(f"\nproject.yml: {has_yml}")

    review_path = f"outputs/{pid}/review.json"
    if os.path.exists(review_path):
        try:
            rv = json.load(open(review_path))
            score = rv.get("score", rv.get("quality_score", "?"))
            verdict = rv.get("verdict", rv.get("recommendation", "?"))
            issues = rv.get("issues", rv.get("critical_issues", []))
            print(f"\nReview score: {score} | Verdict: {verdict}")
            print(f"Issues found: {len(issues)}")
            for iss in issues[:5]:
                if isinstance(iss, dict):
                    sev = iss.get("severity", "?")
                    desc = iss.get("description", iss.get("issue", ""))[:100]
                    print(f"  - [{sev}] {desc}")
                else:
                    print(f"  - {str(iss)[:100]}")
        except Exception as ex:
            print(f"Review: parse error ({ex})")
    else:
        print("\nReview: not yet reviewed")
