import base64
from dataclasses import asdict, replace
import hashlib
import json
import threading
import unittest

from studio_private_attestation import (ARTIFACT_VIEW, ATTESTATION_SCHEMA, Scope,
    UnverifiedPrivateResult, verify_for_fenced_write)

JOB="9a28d7fc-6955-4895-8c43-765ea1aa1747"
SCOPE=Scope(subject="fixture-buyer",install_id="i"*32,app_id="a"*32,
    configuration_revision="f"*64,client_id="12345678-1000-4000-8000-0123456789ab",
    grant_id="fixture-grant",generation=4,device_id="fixture-device",
    path="/fixture/releases.md")
DATA=b"Release notes for synthetic buyer."


def digest(data):
    return hashlib.sha256(data).hexdigest()


def proof(scope=SCOPE, *, actual_path=None):
    doc=json.dumps({"ok":True,"provider":"luch.files.v0.1","operation":"read",
        "result":{"path":scope.path if actual_path is None else actual_path,
            "encoding":"base64","data":base64.b64encode(DATA).decode(),"size":len(DATA),
            "sha256":digest(DATA),"truncated":False}},separators=(",",":"))
    return {"ok":True,"job":{"id":JOB,"tool":"files_read","state":"DONE","error":"",
        "deviceId":scope.device_id,"resultProjection":ARTIFACT_VIEW,"resultByteBinding":"VERIFIED",
        "privateBinding":asdict(scope)|{"schema":ATTESTATION_SCHEMA,"job_id":JOB},
        "resultByteReceipt":{"schema":"luch.core.native-result-bytes.v1","jobId":JOB,
            "executionSubject":scope.subject,"deviceId":scope.device_id,
            "artifact":{"encoding":"base64-content","bytes":len(DATA),"sha256":digest(DATA)},
            "result":{"encoding":"utf8","bytes":len(doc.encode()),"sha256":digest(doc.encode())}},
        "result":{"isError":False,"content":[{"type":"text","text":doc}]}}}


class Gate(unittest.TestCase):
    def assert_rejected(self, reply, current=SCOPE, admitted=SCOPE, job=JOB):
        with self.assertRaisesRegex(UnverifiedPrivateResult,"^PRIVATE_RESULT_NOT_VERIFIED$"):
            verify_for_fenced_write(admitted,current,job,reply)

    def test_exact_binding_returns_metadata_only(self):
        actual=verify_for_fenced_write(SCOPE,SCOPE,JOB,proof())
        self.assertEqual(set(actual),{"job_id","install_id","configuration_revision",
                                      "binding_sha256","bytes","sha256"})
        self.assertEqual(actual["sha256"],digest(DATA))
        self.assertEqual(actual["bytes"],len(DATA))

    def test_existing_subject_device_native_receipt_is_not_app_consent(self):
        reply=proof()
        del reply["job"]["privateBinding"]
        self.assert_rejected(reply)

    def test_each_binding_mismatch_fails(self):
        changes={"subject":"different","install_id":"j"*32,"app_id":"b"*32,
            "configuration_revision":"a"*64,"client_id":"22345678-1000-4000-8000-0123456789ab",
            "grant_id":"different-grant","generation":5,"device_id":"other-device",
            "path":"/fixture/other.md","operation":"files_write","audience":"https://other.invalid",
            "schema":"v0","job_id":"not-matching"}
        for k,v in changes.items():
            with self.subTest(field=k):
                reply=proof()
                reply["job"]["privateBinding"][k]=v
                self.assert_rejected(reply)

    def test_wrong_resource_in_verified_bytes_fails(self):
        self.assert_rejected(proof(actual_path="/fixture/other.md"))

    def test_tampering_with_bytes_receipt_or_unfinished_job_fails(self):
        for key,new in [("resultByteBinding","UNKNOWN"),("state","RUNNING"),("resultProjection","unknown")]:
            with self.subTest(key=key):
                reply=proof()
                reply["job"][key]=new
                self.assert_rejected(reply)
        reply=proof()
        reply["job"]["resultByteReceipt"]["artifact"]["sha256"]="a"*64
        self.assert_rejected(reply)

    def test_grant_replay_after_regrant_and_late_install_after_rollback_fail(self):
        for current in (None,replace(SCOPE,generation=5),replace(SCOPE,grant_id="new"),
                        replace(SCOPE,install_id="k"*32)):
            with self.subTest(current=current):
                self.assert_rejected(proof(),current=current)

    def test_revocation_wins_before_final_authority_section(self):
        # This is the contract for the real authority, not a second production lock.
        lock=threading.Lock()
        running=threading.Event()
        finish=threading.Event()
        active=[SCOPE]
        receipts=[]
        errors=[]
        def finalize():
            running.set()
            finish.wait(2)
            with lock:
                try:
                    receipts.append(verify_for_fenced_write(SCOPE,active[0],JOB,proof()))
                except UnverifiedPrivateResult as e:
                    errors.append(str(e))
        worker=threading.Thread(target=finalize)
        worker.start()
        self.assertTrue(running.wait(2))
        with lock:
            active[0]=None
        finish.set()
        worker.join(2)
        self.assertEqual(receipts,[])
        self.assertEqual(errors,["PRIVATE_RESULT_NOT_VERIFIED"])

    def test_no_invented_audience_admitted(self):
        other=replace(SCOPE,audience="https://wrong.invalid")
        self.assert_rejected(proof(other),current=other,admitted=other)


if __name__=="__main__":
    unittest.main()
