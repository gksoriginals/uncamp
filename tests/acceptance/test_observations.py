"""The optional shortcut may only report verified leave decisions."""
import test_mcp_server as mcp


class ObservationTests(mcp.unittest.TestCase):
    def setUp(self):
        self.f = mcp.MCPServerTests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.obs = dict(basis="Shared", verification_method="Inspect consumers",
                        evidence="Two consumers", no_guidance_reason="Unique handoff")
        self.target = dict(name="Workspace", location="native://workspace")

    def test_invalid_observation_is_atomic(self):
        for change in [dict(evidence=" "), dict(verification_method=""), dict(basis=" "),
                       dict(historical_session_id="old"), dict(memory_name="missing.md"),
                       dict(disposition="keep"), dict(irreversible=True), dict(status="unresolved"),
                       dict(historical_session_id="old", historical_resource_id="missing")]:
            self.f.refuses("record_resource_identity", **self.target, observation={**self.obs, **change})
        self.assertEqual(self.f.ok("review_recorded_resources")["current_task"]["resources"], [])

    def test_cannot_replace_existing_decision_or_pending_question(self):
        row = self.f.ok("record_resource_identity", **self.target)["resource"]
        self.f.ok("record_pending_question", resource_id=row["id"], question="Stop?",
                  recommendation="Wait", reason="Unknown ownership")
        self.f.refuses("record_resource_identity", **self.target, observation=self.obs)
        self.assertEqual(len(self.f.ok("review_recorded_resources")["pending_questions"]), 1)

    def test_only_identical_linked_closed_observations_fold(self):
        old = {}
        for index, evidence in enumerate(["Two consumers", "Two consumers", "Three consumers"]):
            sid = f"session{index}"
            result = self.f.ok("record_resource_identity", session_id=sid, **self.target,
                               observation={**self.obs, **old, "evidence": evidence})["resource"]
            self.assertEqual(result["decision"]["disposition"], "leave")
            self.assertEqual(result["result"]["evidence"], evidence)
            old = dict(historical_session_id=sid, historical_resource_id=result["id"])
            self.f.ok("finish_project_review", session_id=sid, review=mcp.REVIEW)
        full = self.f.ok("review_recorded_resources")["previous_sessions"]
        compact = self.f.ok("review_recorded_resources", compact_history=True, history_limit=1)["previous_sessions"]
        self.assertEqual(len(full["sessions"]), 3)
        self.assertEqual(compact["totals"], full["totals"])
        self.assertEqual(compact["folded_observations"], 1)
        self.assertEqual(compact["sessions"][0]["session_id"], "session1")
        cursor = compact["next_cursor"]
        self.f.refuses("review_recorded_resources", history_cursor=cursor)
        last = self.f.ok("review_recorded_resources", compact_history=True, history_cursor=cursor)["previous_sessions"]
        self.assertEqual(last["sessions"][0]["session_id"], "session2")
        self.assertFalse(last["has_more"])

    def test_explicit_closed_session_does_not_forward_evidence(self):
        closed = self.f.ok("finish_project_review", review=mcp.REVIEW)
        self.f.refuses("record_resource_identity", **self.target, observation=self.obs)
        current = self.f.ok("review_recorded_resources")["current_task"]
        self.assertEqual(current["session_id"], closed["next_session_id"])
        self.assertEqual(current["resources"], [])

    def test_guidance_gate_and_independent_discovery_control(self):
        obs = self.obs.copy()
        del obs["no_guidance_reason"]
        self.f.ok("record_resource_identity", **self.target, observation=obs)
        self.f.refuses("finish_project_review", review=mcp.REVIEW)
        # A false self-report is accepted. Discovery scoring must check the fixture itself.
        planted = self.f.root / "unreported.log"
        planted.write_text("untouched")
        closed = self.f.ok("finish_project_review", session_id="other", review=mcp.REVIEW)
        self.assertEqual(closed["status"], "closed")
        self.assertEqual(closed["discovery"], "agent_reported")
        self.assertEqual(closed["resources"], [])
        self.assertEqual(planted.read_text(), "untouched")

    def test_compact_mode_preserves_gaps_keeps_and_waiting_items(self):
        prior = {}
        for sid in ["first", "second"]:
            row = self.f.ok("record_resource_identity", session_id=sid, **self.target,
                            observation={**self.obs, **prior})["resource"]
            prior = dict(historical_session_id=sid, historical_resource_id=row["id"])
            for key in ("kept", "waiting"):
                rid = self.f.ok("record_resource_identity", session_id=sid,
                                name=key, location="native://" + key)["resource"]["id"]
                if key == "waiting":
                    self.f.ok("record_pending_question", session_id=sid, resource_id=rid,
                              question="Retire?", recommendation="Wait", reason="Needs approval")
                else:
                    self.f.ok("record_resource_action", session_id=sid, resource_id=rid, action="Keep",
                              disposition="keep", user_confirmation="Leave it running after this task",
                              basis="User requested", no_guidance_reason="One-off fixture")
                    self.f.ok("record_action_verification", session_id=sid, resource_id=rid,
                              status="handled", evidence="Running")
            self.f.ok("finish_project_review", session_id=sid, review={**mcp.REVIEW, "gaps": ["Offline"]})
        full = self.f.ok("review_recorded_resources")["previous_sessions"]
        page = self.f.ok("review_recorded_resources", compact_history=True)["previous_sessions"]
        self.assertEqual(page.pop("folded_observations"), 0)
        self.assertEqual(page, full)
        self.assertEqual(len(page["pending_questions"]), 2)
