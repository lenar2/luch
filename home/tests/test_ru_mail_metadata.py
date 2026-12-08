"""Offline fixed-provider read-only mailbox fixtures."""
import dataclasses
import unittest
from home.app import ru_mail_metadata as rm

HEADER=b"Subject: Report\r\nFrom: Alice <alice@example.test>\r\nDate: Tue, 1 Dec 2026 10:00:00 +0000\r\nMessage-ID: <a@example.test>\r\n\r\n"
MESSAGE=b"Subject: Report\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nReady."
def binding(provider="yandex",**opts):
    ops=frozenset(op for op,(p,_) in rm.OPERATIONS.items() if p==provider)
    args=dict(subject="home-subject",client="home-client",connection_id="fixture",generation=1,provider=provider,
              provider_account_id="verified-same-account",login="user@example.test",mailbox_wire="INBOX",
              scopes=frozenset({"mail:imap_ro"}) if provider=="yandex" else frozenset(),
              allowed_operations=ops,verified_read_consent=True,token="fixture-token")
    args.update(opts);return rm.Binding(**args)
class ImapFixture:
    def __init__(self):self.calls=[];self.version=42;self.uid_match=7
    def authenticate(self,mechanism,callback):
        self.calls.append(("auth",mechanism))
        self.asserted_response=callback(b"")
        return ("OK",[])
    def select(self,name,readonly=False):
        self.calls.append(("select",name,readonly));return ("OK",[b"12"])
    def response(self,name):return ("UIDVALIDITY",[str(self.version).encode()])
    def fetch(self,sequence,fields):
        self.calls.append(("fetch",sequence,fields))
        return ("OK",[(b"12 (UID 7 RFC822.SIZE 100)",HEADER),b")"])
    def uid(self,cmd,uid,fields):
        self.calls.append(("uid",cmd,uid,fields))
        meta=("12 (UID %d RFC822.SIZE %d)"%(self.uid_match,len(MESSAGE))).encode()
        return ("OK",[(meta,MESSAGE),b")"])
    def logout(self):self.calls.append(("logout",));return ("BYE",[])

class MailTests(unittest.TestCase):
    def invoke(self,op,args,b,fixture,resolve=None):
        def connect(provider):
            self.assertEqual(provider,b.provider);return fixture
        return rm.execute("home-subject","home-client",op,args,resolve=resolve or (lambda *a:b),connect=connect)
    def test_yandex_list_recent_headers_readonly(self):
        imap=ImapFixture();value=self.invoke(rm.YANDEX_LIST,{"limit":3},binding(),imap)
        self.assertEqual(value["uidvalidity"],42)
        self.assertEqual(value["messages"][0]["subject"],"Report")
        self.assertIn(("select",'"INBOX"',True),imap.calls)
        self.assertEqual(imap.calls[2][1],"10:12")
        self.assertIn("BODY.PEEK",imap.calls[2][2])
        self.assertNotIn("text",value["messages"][0])
        self.assertEqual(imap.calls[-1],("logout",))
    def test_mailru_current_existing_consent_only(self):
        imap=ImapFixture();value=self.invoke(rm.MAILRU_LIST,{},binding("mailru"),imap)
        self.assertEqual(value["messages"][0]["uid"],7)
        self.assertEqual(rm.HOSTS["mailru"],"imap.mail.ru")
        self.assertIn(("auth","XOAUTH2"),imap.calls)
    def test_read_exact_uid_revision_and_plain_text(self):
        imap=ImapFixture();value=self.invoke(rm.YANDEX_READ,{"uid":7,"uidvalidity":42},binding(),imap)
        self.assertEqual(value["text"],"Ready.")
        self.assertTrue(value["message_complete"]);self.assertTrue(value["text_complete"]);self.assertFalse(value["attachments_returned"])
        self.assertEqual(imap.calls[2][:3],("uid","FETCH","7"))
        self.assertIn("BODY.PEEK",imap.calls[2][3])
    def test_mailbox_revision_change_no_message_read(self):
        imap=ImapFixture()
        with self.assertRaisesRegex(rm.ProviderError,"mailbox_revision_changed"):
            self.invoke(rm.YANDEX_READ,{"uid":7,"uidvalidity":41},binding(),imap)
        self.assertFalse(any(c[0]=="uid" for c in imap.calls))
    def test_missing_or_mismatched_consent_never_connects(self):
        def forbidden(*a):self.fail("connection without granted access")
        for b in (None,binding(subject="other"),binding(verified_read_consent=False),binding(scopes=frozenset())):
            with self.assertRaises(rm.ProviderError):
                rm.execute("home-subject","home-client",rm.YANDEX_LIST,{},resolve=lambda *a:b,connect=forbidden)
        with self.assertRaisesRegex(rm.ProviderError,"not_authorized"):
            rm.execute("home-subject","home-client",rm.MAILRU_LIST,{},resolve=lambda *a:binding("mailru",verified_read_consent=False),connect=forbidden)
    def test_reconciled_binding_after_provider_call(self):
        b=binding();seq=iter((b,dataclasses.replace(b,generation=2)))
        with self.assertRaisesRegex(rm.ProviderError,"authority_changed"):
            self.invoke(rm.YANDEX_LIST,{},b,ImapFixture(),resolve=lambda *a:next(seq))
    def test_no_arbitrary_host_folder_or_uid(self):
        for op,args in ((rm.YANDEX_LIST,{"host":"example.test"}),(rm.YANDEX_READ,{"uid":"7:9","uidvalidity":42})):
            with self.assertRaises(rm.ProviderError):
                rm.execute("home-subject","home-client",op,args,resolve=lambda *a:binding(),connect=lambda *a:self.fail("unexpected network"))
    def test_wrong_provider_uid_unavailable(self):
        imap=ImapFixture();imap.uid_match=8
        with self.assertRaisesRegex(rm.ProviderError,"message_unavailable"):
            self.invoke(rm.YANDEX_READ,{"uid":7,"uidvalidity":42},binding(),imap)

    def test_partial_message_and_unavailable_text_are_distinct(self):
        class Partial(ImapFixture):
            def uid(self,cmd,uid,fields):
                meta=("12 (UID 7 RFC822.SIZE %d)"%(len(MESSAGE)+100)).encode()
                return ("OK",[(meta,MESSAGE),b")"])
        value=self.invoke(rm.YANDEX_READ,{"uid":7,"uidvalidity":42},binding(),Partial())
        self.assertTrue(value["text_available"])
        self.assertFalse(value["message_complete"])
        self.assertFalse(value["text_complete"])
        html=b"Subject: Report\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<p>Ready.</p>"
        class HtmlOnly(ImapFixture):
            def uid(self,cmd,uid,fields):
                meta=("12 (UID 7 RFC822.SIZE %d)"%len(html)).encode()
                return ("OK",[(meta,html),b")"])
        value=self.invoke(rm.YANDEX_READ,{"uid":7,"uidvalidity":42},binding(),HtmlOnly())
        self.assertTrue(value["message_complete"])
        self.assertFalse(value["text_available"])
        self.assertFalse(value["text_complete"])

if __name__=="__main__":unittest.main(verbosity=2)
