import json
import unittest

from group_model import _canonical_jcs, member_set_digest
from group_wire import (group_decision_digest, resource_vector_digest,
                        seal_message)
from jcs_integer_profile import CANONICALIZATION_ID
from member_reply_cache import MemberReplyCache


MEMBERS = ["agent-a", "agent-b", "agent-c"]
MEMBER = "agent-a"
COORDINATOR = "resource-authority"
GROUP = "reply-cache-group"
INTENT = "reply-cache-intent"
PLAN = "a" * 64
RESOURCES = {"cpuMilli": 400, "bandwidthKbps": 700}
EPOCH = 1


def envelope(message_type, sender, recipient, ordinal, body, decision_digest=None):
    result = {
        "protocol": "6G-RDINP",
        "version": "0.6-option-b-candidate",
        "canonicalization": CANONICALIZATION_ID,
        "messageType": message_type,
        "groupId": GROUP,
        "intentId": INTENT,
        "memberSetDigest": member_set_digest(MEMBERS),
        "planSha256": PLAN,
        "senderId": sender,
        "recipientId": recipient,
        "attemptOrdinal": ordinal,
        "body": body,
    }
    if decision_digest is not None:
        result["decisionDigest"] = decision_digest
    return seal_message(result)


def request(message_type="GROUP_PREPARE", ordinal=1, resources=None):
    if message_type == "GROUP_PREPARE":
        body = {"resourceEpoch": EPOCH,
                "requestedResources": dict(resources or RESOURCES)}
        digest = None
    else:
        body = {"groupId": GROUP, "intentId": INTENT,
                "memberSetDigest": member_set_digest(MEMBERS),
                "planSha256": PLAN, "resourceEpoch": EPOCH,
                "requestedResources": dict(RESOURCES), "outcome": "COMMIT",
                "reason": "ALL_ACCEPTED_AND_FEASIBLE"}
        digest = group_decision_digest(body)
    return envelope(message_type, COORDINATOR, MEMBER, ordinal, body, digest)


def vote_reply(req, vote="ACCEPT", ordinal=None):
    body = {"vote": vote, "resourceEpoch": EPOCH,
            "requestedResourcesDigest": resource_vector_digest(RESOURCES)}
    return envelope("GROUP_VOTE", MEMBER, COORDINATOR,
                    req["attemptOrdinal"] if ordinal is None else ordinal, body)


def ack_reply(req, ordinal=None):
    body = {"decisionDigest": req["decisionDigest"]}
    return envelope("GROUP_ACK", MEMBER, COORDINATOR,
                    req["attemptOrdinal"] if ordinal is None else ordinal, body)


def raw(message):
    return _canonical_jcs(message)


def new_cache():
    return MemberReplyCache(
        members=MEMBERS, member_id=MEMBER, coordinator_id=COORDINATOR,
        group_id=GROUP, intent_id=INTENT, plan_sha256=PLAN,
        resource_epoch=EPOCH, requested_resources=RESOURCES)


class MemberReplyCacheTests(unittest.TestCase):
    def test_same_attempt_replays_exact_reply_without_recomputing(self):
        cache = new_cache()
        req = request()
        calls = []

        def factory(value):
            calls.append(value["attemptOrdinal"])
            return raw(vote_reply(value))

        first = cache.reply_for(raw(req), factory)
        replay = cache.reply_for(raw(req), factory)
        self.assertEqual(first, replay)
        self.assertEqual([1], calls)

    def test_lexical_json_variation_is_same_canonical_attempt(self):
        cache = new_cache()
        req = request()
        calls = []
        factory = lambda value: (calls.append(value["attemptOrdinal"]) or
                                 raw(vote_reply(value)))
        first = cache.reply_for(raw(req), factory)
        alternate_encoding = json.dumps(req, ensure_ascii=False, indent=2).encode("utf-8")
        replay = cache.reply_for(alternate_encoding, factory)
        self.assertEqual(first, replay)
        self.assertEqual([1], calls)

    def test_new_attempt_gets_correlated_envelope_and_stable_vote(self):
        cache = new_cache()
        replies = []
        for ordinal in (1, 2):
            req = request(ordinal=ordinal)
            replies.append(json.loads(cache.reply_for(raw(req),
                                                      lambda value: raw(vote_reply(value)))))
        self.assertEqual([1, 2], [reply["attemptOrdinal"] for reply in replies])
        for reply in replies:
            reply.pop("attemptOrdinal")
            reply.pop("messageDigest")
        self.assertEqual(replies[0], replies[1])

    def test_same_attempt_changed_payload_latches_before_factory(self):
        cache = new_cache()
        calls = []
        factory = lambda value: (calls.append(value["attemptOrdinal"]) or
                                 raw(vote_reply(value)))
        cache.reply_for(raw(request()), factory)
        changed = request(resources={"cpuMilli": 401, "bandwidthKbps": 700})
        with self.assertRaisesRegex(ValueError, "same messageAttempt"):
            cache.reply_for(raw(changed), factory)
        self.assertTrue(cache.failed_closed)
        self.assertEqual([1], calls)
        with self.assertRaisesRegex(ValueError, "already failed closed"):
            cache.reply_for(raw(request()), factory)

    def test_changed_semantics_on_fresh_attempt_is_rejected_before_factory(self):
        cache = new_cache()
        calls = []
        factory = lambda value: (calls.append(value["attemptOrdinal"]) or
                                 raw(vote_reply(value)))
        cache.reply_for(raw(request()), factory)
        changed = request(ordinal=2,
                          resources={"cpuMilli": 401, "bandwidthKbps": 700})
        with self.assertRaisesRegex(ValueError, "PREPARE body binding"):
            cache.reply_for(raw(changed), factory)
        self.assertEqual([1], calls)

    def test_reply_must_match_request_attempt_and_route(self):
        cache = new_cache()
        req = request()
        with self.assertRaisesRegex(ValueError, "does not correlate"):
            cache.reply_for(raw(req), lambda value: raw(vote_reply(value, ordinal=2)))
        self.assertTrue(cache.failed_closed)

    def test_semantic_vote_cannot_change_between_fresh_attempts(self):
        cache = new_cache()
        req1 = request(ordinal=1)
        cache.reply_for(raw(req1), lambda value: raw(vote_reply(value, "ACCEPT")))
        req2 = request(ordinal=2)
        with self.assertRaisesRegex(ValueError, "semantic reply changed"):
            cache.reply_for(raw(req2), lambda value: raw(vote_reply(value, "REJECT")))
        self.assertTrue(cache.failed_closed)

    def test_decision_ack_is_attempt_correlated_and_cached(self):
        cache = new_cache()
        req1 = request("GROUP_DECISION", 1)
        calls = []

        def factory(value):
            calls.append(value["attemptOrdinal"])
            return raw(ack_reply(value))

        first = cache.reply_for(raw(req1), factory)
        self.assertEqual(first, cache.reply_for(raw(req1), factory))
        req2 = request("GROUP_DECISION", 2)
        second = json.loads(cache.reply_for(raw(req2), factory))
        self.assertEqual(2, second["attemptOrdinal"])
        self.assertEqual(json.loads(first)["body"], second["body"])
        self.assertEqual([1, 2], calls)

    def test_duplicate_json_properties_are_rejected(self):
        cache = new_cache()
        req = raw(request()).decode("utf-8")
        duplicate = req[:-1] + ',"groupId":"shadow"}'
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            cache.reply_for(duplicate.encode("utf-8"),
                            lambda value: raw(vote_reply(value)))
        self.assertEqual({}, cache._attempts)


if __name__ == "__main__":
    unittest.main()
