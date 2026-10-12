"""Scoped synthetic tests; no endpoints, formal runs or old evidence rewrite."""
import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import d7_ledger_identity_v1 as raw_gate
import test_d7_executor_v1 as executor_fixture
import test_rdinp_v3b0_block_builder as event_fixture

gate = raw_gate.gate
AUTO_DIGEST = object()


def encode_rows(rows):
    previous = "0" * 64
    lines = []
    for index, original in enumerate(rows):
        row = copy.deepcopy(original)
        row["recordIndex"] = index
        row["previousRecordSha256"] = previous
        row.pop("recordSha256", None)
        previous = gate.sha(gate.encode(row))
        row["recordSha256"] = previous
        lines.append(gate.encode(row))
    return b"\n".join(lines) + b"\n"


class D7LedgerIdentityV1Tests(unittest.TestCase):
    def setUp(self):
        self.ctx = executor_fixture.D7ExecutorCandidateV1Tests(methodName="runTest")
        self.ctx.setUp(); self.addCleanup(self.ctx.doCleanups)
        self.key = copy.deepcopy(self.ctx.keys[0])
        claim = json.loads(self.ctx.registry)["claims"][0]
        self.source = {"sourceScheduleSha256":gate.sha(self.ctx.schedule),
            "sourceRegistrySha256":gate.sha(self.ctx.registry),
            "sourcePlanSha256":gate.sha(self.ctx.plan),
            "claimInputSha256":gate.sha(gate.encode(claim))}
        self.client = self.rows(event_fixture.client_rows())
        self.server = self.rows(event_fixture.server_rows())

    def rows(self, rows):
        for row in rows:
            row.update(self.key); row.update(self.source)
            row.update(schemaVersion=raw_gate.VERSION,
                canonicalizationId=raw_gate.CANONICALIZATION,
                qualificationStatus=raw_gate.QUALIFICATION,
                identityBindingKind=raw_gate.BINDING)
        return rows

    def check(self, want=True, client=None, server=None, key=None, expected_client=AUTO_DIGEST, sources="USE"):
        client = encode_rows(self.client) if client is None else client
        server = encode_rows(self.server) if server is None else server
        result = raw_gate.audit_identity_endpoint_ledgers_bytes(
            self.ctx.schedule,self.ctx.registry,self.ctx.plan,
            gate.encode(self.key if key is None else key),client,server,
            gate.sha(self.ctx.registry),gate.sha(self.ctx.plan),
            gate.sha(client) if expected_client is AUTO_DIGEST else expected_client,
            gate.sha(server),self.ctx.sources if sources=="USE" else sources,self.ctx.prereg)
        self.assertIs(result["valid"],want,result["errors"])
        for field in gate.FALSE_GATES + ("executionAuthenticated","rawLedgerSnapshotAtomic",
                "timestampSamplingPlacementVerified","endpointPayloadJoinVerified",
                "statisticalConclusionComputed"):
            self.assertIs(result[field],False)
        if not want:
            for field in ("clientRows","serverRows","clientAudit","serverAudit","plannedKey"):
                self.assertNotIn(field,result)
        return result

    def test_actual_raw_bytes_carry_full_identity_without_legacy_projection(self):
        result=self.check()
        self.assertEqual(5,result["clientAudit"]["recordCount"])
        self.assertEqual(4,result["serverAudit"]["recordCount"])
        self.assertTrue(result["rawRowsContainFullPlannedIdentity"])
        self.assertTrue(result["hashChainCoversIdentityFields"])
        self.assertTrue(result["crossEndpointDeclaredContextMatched"])
        self.assertFalse(result["legacyProjectionUsed"])
        self.assertEqual(self.source,result["sourceBindings"])
        for rows in (result["clientRows"],result["serverRows"]):
            self.assertTrue(all(all(r[f]==self.key[f] for f in gate.IDENTITY) for r in rows))
            self.assertTrue(all(r["claimInputSha256"]==self.source["claimInputSha256"] for r in rows))
        # Endpoint clocks need not agree; no cross-clock latency/bound inference.
        self.assertNotEqual(result["clientRows"][0]["localClockDomainId"],
                            result["serverRows"][0]["localClockDomainId"])

    def test_old_rows_missing_full_identity_and_new_rows_rejected_by_old_parser(self):
        self.check(False,client=event_fixture.encode(event_fixture.client_rows()))
        old=gate.legacy.ledger_verifier.verify_event_ledger_bytes(encode_rows(self.client))
        self.assertFalse(old["valid"])
        self.assertFalse(old["eventSchemaValidated"])

    def test_each_seven_field_rehashed_drift_and_distinct_source_stratum_rejected(self):
        for field in gate.IDENTITY:
            rows=copy.deepcopy(self.client)
            for row in rows:
                row[field]="RETRY_DISPATCH_LAG" if field=="claimMetric" else "UNREGISTERED"
            with self.subTest(field=field):
                self.check(False,client=encode_rows(rows))
        # Same runtime/fault but a distinct planned source stratum/claim cannot reuse these bytes.
        self.assertEqual(self.key["runtimeStratumId"],self.ctx.keys[2]["runtimeStratumId"])
        self.assertEqual(self.key["faultStratumId"],self.ctx.keys[2]["faultStratumId"])
        self.assertNotEqual(self.key["stratumId"],self.ctx.keys[2]["stratumId"])
        self.check(False,key=self.ctx.keys[2])

    def test_exact_raw_hash_chain_and_contiguous_index_required(self):
        raw=encode_rows(self.client)
        self.check(False,client=raw,expected_client="0"*64)
        rows=[json.loads(line) for line in raw.splitlines()]
        for field,value in (("recordIndex",9),("previousRecordSha256","0"*64),
                            ("recordSha256","0"*64),("faultStratumId","UNREGISTERED")):
            bad=copy.deepcopy(rows); bad[1][field]=value
            self.check(False,client=b"\n".join(gate.encode(r) for r in bad)+b"\n")
        reordered=copy.deepcopy(self.client); reordered[0],reordered[1]=reordered[1],reordered[0]
        self.check(False,client=encode_rows(reordered))  # Valid new hash chain, invalid local time order.

    def test_source_pin_or_claim_digest_drift_even_after_rehash_fails(self):
        for field in self.source:
            rows=copy.deepcopy(self.client)
            for row in rows: row[field]="0"*64
            with self.subTest(field=field):
                self.check(False,client=encode_rows(rows))
        sources=dict(self.ctx.sources)
        sources[next(iter(sources))]+=b" "
        self.check(False,sources=sources)
        self.check(False,sources=None)

    def test_endpoint_and_cross_endpoint_context_drift_rejected(self):
        for field,value in (("endpointRole","SERVER"),("logicalOperationId","OTHER"),
                            ("studyRunId","OTHER"),("attemptOrdinal",2),
                            ("localClockDomainId","OTHER"),("initiator","SERVER")):
            rows=copy.deepcopy(self.client); rows[1][field]=value
            with self.subTest(field=field):
                self.check(False,client=encode_rows(rows))
        for field,value in (("studyRunId","OTHER"),("logicalOperationId","OTHER"),
                            ("attemptOrdinal",2),("initiator","SERVER")):
            rows=copy.deepcopy(self.server)
            for row in rows:row[field]=value
            self.check(False,server=encode_rows(rows))
        client=copy.deepcopy(self.client); server=copy.deepcopy(self.server)
        for row in client+server:row["initiator"]="SERVER"
        self.check(False,client=encode_rows(client),server=encode_rows(server))

    def test_local_timestamp_checks_do_not_require_cross_clock_comparison(self):
        for index,field,value in ((0,"sendtoCallStartMonoNs","1001"),
                (1,"timeoutCallbackMonoNs","80000999"),(3,"semanticDecisionMonoNs","150099999"),
                (4,"eventMonoNs","1"),(0,"eventMonoNs","1001")):
            rows=copy.deepcopy(self.client); rows[index][field]=value
            self.check(False,client=encode_rows(rows))
        rows=copy.deepcopy(self.server)
        for row in rows:
            for field in raw_gate.NS_FIELDS:
                if row[field] is not None:row[field]=str(int(row[field])+9000000000)
        self.check(server=encode_rows(rows))  # A private server-clock offset is not a timing claim.

    def test_closed_schema_and_qualification_promotions_rejected(self):
        for field,value in (("extra",False),("hostEvidenceQualified",True),
                ("qualificationStatus","QUALIFIED"),("identityBindingKind","ACTUAL_FAULT_VERIFIED"),
                ("schemaVersion","rdinp-v3b0-operation-timing-ledger-event-v2"),
                ("canonicalizationId","RDINP-CJSON-1"),("accepted",1)):
            rows=copy.deepcopy(self.client);rows[3][field]=value
            self.check(False,client=encode_rows(rows))
        for field in ("stratumId","faultStratumId","claimMetric","claimInputSha256"):
            rows=copy.deepcopy(self.client); del rows[0][field]
            self.check(False,client=encode_rows(rows))

    def test_raw_jsonl_encoding_bounds_duplicates_and_numeric_errors(self):
        raw=encode_rows(self.client)
        for bad in (b"",b"\xef\xbb\xbf"+raw,raw.replace(b"\n",b"\r\n"),raw[:-1],
                    raw+b"\n",b" "+raw,b"\xff\n",b'{"x":0,"x":1}\n',
                    b'[1]\n',b'{"x":1.0}\n',b'{"x":9007199254740992}\n',
                    b'{"x":"\\ud800"}\n',b'{"x":NaN}\n'):
            self.check(False,client=bad)
        with patch.object(gate,"MAX_ROWS",4):
            self.check(False)
        with patch.object(gate,"MAX_BYTES",16):
            self.check(False)

    def test_all_direct_dependency_pin_drifts_fail_before_context(self):
        original=Path.read_bytes
        for path in raw_gate.PINS:
            target=(raw_gate.ROOT/path).resolve()
            def changed(p,target=target):
                raw=original(p)
                return raw+b" " if p.resolve()==target else raw
            with patch.object(Path,"read_bytes",changed),patch.object(gate,"_context") as child:
                self.check(False);child.assert_not_called()

    def test_selected_key_extra_missing_unknown_and_external_digest_types_rejected(self):
        for field in gate.IDENTITY:
            bad=copy.deepcopy(self.key);del bad[field]
            self.check(False,key=bad)
        bad=copy.deepcopy(self.key);bad["extra"]=False;self.check(False,key=bad)
        bad=copy.deepcopy(self.key);bad["claimId"]="UNREGISTERED";self.check(False,key=bad)
        for value in (None,1,"X"*64,"0"*63):
            self.check(False,expected_client=value)


if __name__ == "__main__":
    unittest.main()
