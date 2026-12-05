"""Emit real PostgreSQL checks for the exact reader's EXCHANGE_SQL.

Run after platform_issuer_approval_fixture.sql in a disposable DB, never live.
Example: PYTHONPATH=home/app python3 home/tests/platform_issuer_query_fixture.py | psql -v ON_ERROR_STOP=1 ...
"""
from platform_issuer_session import EXCHANGE_SQL
import re
i=iter(range(1,11))
query=re.sub(r"%s",lambda _: "$"+str(next(i)),EXCHANGE_SQL)
assert query.count("$")==10
print("PREPARE p029_check AS "+query+";")
u="30000000-0000-0000-0000-000000000001"
c="20000000-0000-0000-0000-000000000001"
g="40000000-0000-0000-0000-000000000001"
s="50000000-0000-0000-0000-000000000003"
old="50000000-0000-0000-0000-000000000001"
res="https://api.lenarsalimov.ru/luch/core/mcp"
def case(name,expected,*,session=s,user=u,client=c,at="2026-12-05 00:07Z",auth="fresh",resource=res,scope="openid email"):
    params=(session,user,client,g,at,scope,scope,auth,resource,scope)
    assert all("'" not in x for x in params)
    expr=",".join("'"+x+"'" for x in params)
    print("EXECUTE p029_check("+expr+") \\gset")
    print("\\if :exists")
    if expected:
        print("\\echo PASS "+name)
    else:
        print("\\echo FAIL "+name+"\nSELECT 1/0;")
    print("\\else")
    if expected:
        print("\\echo FAIL "+name+"\nSELECT 1/0;")
    else:
        print("\\echo PASS "+name)
    print("\\endif")
case("fresh_exact",True)
case("stale_original",False,session=old,at="2026-12-05 00:02Z",auth="explicit")
case("stale_with_new_consent",False,session=old,auth="explicit")
case("wrong_authorization",False,auth="reuse")
case("wrong_resource",False,resource="https://example.test/mcp")
case("wrong_subject",False,user="30000000-0000-0000-0000-000000000002")
case("wrong_client",False,client="20000000-0000-0000-0000-000000000002")
case("wrong_session",False,session="50000000-0000-0000-0000-000000000002")
case("scope_escalation",False,scope="openid email profile")
print("UPDATE auth.sessions SET not_after='2000-01-01Z' WHERE id='"+s+"';")
case("expired_session",False)
print("UPDATE auth.sessions SET not_after=NULL WHERE id='"+s+"';")
print("UPDATE auth.oauth_consents SET revoked_at=now();")
case("revoked_consent",False)
print("UPDATE auth.oauth_consents SET revoked_at=NULL;")
print("UPDATE auth.oauth_clients SET deleted_at=now();")
case("deleted_client",False)
print("DEALLOCATE p029_check;")
print("\\echo NATIVE_READER_SQL_PASS")
