"""Run after npm run build. Isolated stdio fixtures, no installed host changes."""
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path.cwd() / "tests/acceptance"))
from test_mcp_server import MCPServerTests, REVIEW


def run(count, rounds, mode, changed=False):
    fixture = MCPServerTests()
    try:
        fixture.setUp()
        call = fixture.ok
        note = "storage.md"
        call("list_resource_guidance", session_id="setup")
        call("save_resource_guidance", session_id="setup", name=note,
             markdown="# Storage\n## Shared use\nCheck mounts before making changes.\n")
        locations = [f"native://storage/{i}" for i in range(count)]
        previous = {}
        for index in range(rounds + 1):
            sid = f"task{index}"
            start = perf_counter()
            options = {} if mode == "base" else {"history_limit": 100}
            if mode == "fast":
                options["compact_history"] = True
            page = call("review_recorded_resources", session_id=sid, **options)["previous_sessions"]
            seen = {}
            while True:
                for task in page["sessions"]:
                    for row in task["resources"]:
                        if not row["reassessed"]:
                            seen[row["location"]] = (task["session_id"], row["id"])
                if not page["has_more"]:
                    break
                page = call("review_recorded_resources", session_id=sid,
                            history_cursor=page["next_cursor"], **options)["previous_sessions"]
            assert seen == previous
            call("list_resource_guidance", session_id=sid)
            if count:
                call("read_resource_guidance", session_id=sid, name=note)
            for location in locations:
                old = seen.get(location)
                link = dict(historical_session_id=old[0], historical_resource_id=old[1]) if old else {}
                observation = dict(basis="Shared mount", memory_name=note,
                                   verification_method="Mount inventory", evidence=f"Mount revision {index}" if changed else "Two consumers")
                args = dict(session_id=sid, name="Storage", location=location)
                if mode == "fast":
                    args["observation"] = {**observation, **link}
                row = call("record_resource_identity", **args)["resource"]
                rid = row["id"]
                previous[location] = (sid, rid)
                if mode != "fast":
                    if link:
                        call("link_historical_reassessment", session_id=sid, resource_id=rid, **link)
                    call("record_resource_action", session_id=sid, resource_id=rid, disposition="leave",
                         action="Leave in place", basis=observation["basis"], memory_name=note)
                    call("record_action_verification", session_id=sid, resource_id=rid, status="handled",
                         verification_method=observation["verification_method"], evidence=observation["evidence"])
            result = call("finish_project_review", session_id=sid, review=REVIEW)
            elapsed = perf_counter() - start
            assert result["status"] == "closed"
            rows = result.get("resources", [])
            assert sorted(r["id"] for r in rows) == sorted(v[1] for v in previous.values())
            for r in rows:
                assert r["decision"] == "Leave in place" and r["memory_name"] == note
                assert r["result"]["evidence"] == observation["evidence"]
                assert r["result"]["status"] == "handled"
                assert bool(r.get("reassesses")) == bool(index)
            stats = result["diagnostics"]
        print(mode, count, rounds, "changed" if changed else "stable", stats["calls"], stats["estimated_tokens"], round(elapsed * 1000, 1))
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    for mode in sys.argv[1:] or ["base", "pages", "fast"]:
        for size, history in [(0, 0), (1, 0), (5, 1), (5, 10)]:
            run(size, history, mode)
        run(3, 4, mode, changed=True)
