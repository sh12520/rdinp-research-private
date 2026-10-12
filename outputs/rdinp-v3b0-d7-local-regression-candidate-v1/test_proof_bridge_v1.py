"""Pure arithmetic/structural negative controls; no stage, endpoint or host run."""
import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import audit_proof_bridge_v1 as bridge


class ProofBridgeV1Tests(unittest.TestCase):
    def inputs(self):
        read=lambda name:json.loads((bridge.ROOT/name).read_bytes())
        profile=read('outputs/rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json')
        plan=read(bridge.V05+'examples/b2-four-phase-shared-clock-candidate.json')
        raw=read('outputs/rdinp-v3b0-d7-ledger-identity-candidate-v1/d7-timing-event-v1-candidate.schema.json')
        block=read('outputs/rdinp-v3b0-d7-identity-block-candidate-v1/d7-identity-block-v1-candidate.schema.json')
        publication=dict(arithmeticallyConsistent=True,fullProtocolQualified=False,
            terminalPublicationProofStatus='OPEN',rejectStrictSlackMs=20,commitStrictSlackMs=40)
        return profile,plan,publication,raw,block

    def test_actual_read_only_audit_preserves_open_proof_and_distinct_deadline_contracts(self):
        result=bridge.audit()
        self.assertTrue(result['valid'],result['errors'])
        self.assertEqual('720000000',result['d7SingleOperationExample']['operationDeadlineOffsetNs'])
        self.assertEqual([480]*4,result['fourPhaseExample']['phaseDeadlinesMs'])
        self.assertEqual(20,result['fourPhaseExample']['rejectDeclaredPublicationSlackMs'])
        self.assertEqual(40,result['fourPhaseExample']['commitDeclaredPublicationSlackMs'])
        self.assertEqual(8,len(result['openObligations']))
        for field in ('protocolProofComplete','fullProtocolQualified','approvalVerified','parametersFrozen',
            'd7PassImpliesFourPhaseDeadline','d7PassImpliesResourceFeasibility',
            'd7PassImpliesConsistentAtomicTerminal','d7PassImpliesHostQualification'):
            self.assertIs(result[field],False)

    def test_derived_deadline_worst_guard_or_nonpositive_margin_rejected(self):
        for field,value in (('derivedA9OperationDeadlineNs','1'),('derivedA9WorstCaseCompletionNs','1'),
            ('derivedA9DeadlineMarginNs','1'),('rtoNs','1')):
            values=self.inputs();values[0][field]=value
            with self.assertRaises(ValueError):bridge.calculate(*values)

    def test_profile_plan_or_publication_promotion_rejected(self):
        for index,field,value in ((0,'qualificationStatus','QUALIFIED'),(0,'profileClass','HOST'),
            (1,'resourceLeaseProofStatus','PROVEN'),(1,'qualificationStatus','QUALIFIED'),
            (2,'fullProtocolQualified',True),(2,'terminalPublicationProofStatus','PROVEN'),
            (2,'arithmeticallyConsistent',False)):
            values=self.inputs();values[index][field]=value
            with self.assertRaises(ValueError):bridge.calculate(*values)

    def test_changed_phase_arithmetic_and_new_schema_binding_require_reviewed_version(self):
        values=self.inputs();values[1]['phases'][0]['completionGuardMs']+=1
        with self.assertRaises(ValueError):bridge.calculate(*values)
        values=self.inputs();values[3]['required'].append('phaseId')
        with self.assertRaisesRegex(ValueError,'new reviewed bridge version'):bridge.calculate(*values)
        values=self.inputs();values[4]['properties']['sourceBindings']['required'].append('phasePlanSha256')
        with self.assertRaisesRegex(ValueError,'new reviewed bridge version'):bridge.calculate(*values)

    def test_original_byte_pin_drift_cannot_be_hidden_by_arithmetic(self):
        original=Path.read_bytes
        target=bridge.ROOT/bridge.V05/'examples/b2-four-phase-shared-clock-candidate.json'
        def read(path):
            value=original(path)
            return value+b' ' if path==target else value
        with patch.object(Path,'read_bytes',read):result=bridge.audit()
        self.assertFalse(result['valid'])
        self.assertIn('source pin drift',result['errors'][0])
        self.assertNotIn('fourPhaseExample',result)
        self.assertIs(result['fullProtocolQualified'],False)


if __name__=='__main__':unittest.main()
