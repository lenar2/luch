"""Parse explicit administrative messages; no provider credentials or authority.

An authenticated transport supplies the principal and a stable message-derived
operation ID. The host must pass only a current, directly authored message,
not forwarded content, documents, chat history or model-generated text.
"""
import re
from decimal import Decimal
from product_admin_orders import MerchantAdmin

A = r"([A-Za-z0-9_-]{1,128})"
N = r"([0-9]{1,12})"
C = r"(?:клиент[ау]|аккаунт[ау]|пользовател[яю])"

def parse(message):
    if not isinstance(message,str) or len(message)>400:
        return None
    t=message.strip().rstrip(".!")
    if m:=re.fullmatch(r"(?:покажи|выведи) (?:заказы|покупки) "+C+r" "+A,t,re.I):
        return {"action":"orders_read","account_id":m[1]}
    if m:=re.fullmatch(r"покажи статус "+C+r" "+A,t,re.I):
        return {"action":"access_read","account_id":m[1]}
    if m:=re.fullmatch(r"(заблокируй|разблокируй) "+C+r" "+A,t,re.I):
        return {"action":"access_write","account_id":m[2],"suspended":m[1].casefold()=="заблокируй"}
    if m:=re.fullmatch(r"(?:верни|возврати) ([0-9]{1,12}(?:[.,][0-9]{1,2})?) (рубл(?:ь|я|ей)|RUB|USD|EUR) по заказу "+A+r" "+C+r" "+A,t,re.I):
        unit=m[2].upper()
        currency="RUB" if unit.startswith("РУБЛ") else unit
        return {"action":"refund","account_id":m[4],"order_id":m[3],"amount_minor":int(Decimal(m[1].replace(",","."))*100),"currency_hint":currency}
    if m:=re.fullmatch(r"(?:верни|возврати) "+N+r" (минимальных денежных единиц|копеек|центов) по заказу "+A+r" "+C+r" "+A,t,re.I):
        # Currency must be explicit or determined by the merchant order.
        # Integer minor units are accepted only in the unit matching that order.
        unit=m[2].casefold()
        return {"action":"refund","account_id":m[4],"order_id":m[3],"amount_minor":int(m[1]),"currency_hint":"RUB" if unit=="копеек" else "cent" if unit=="центов" else None}
    if m:=re.fullmatch(r"отмени заказ "+A+r" "+C+r" "+A,t,re.I):
        return {"action":"cancel","account_id":m[2],"order_id":m[1]}
    if m:=re.fullmatch(r"(?:проведи|подтверди) авторизованную оплату заказа "+A+r" "+C+r" "+A,t,re.I):
        return {"action":"capture","account_id":m[2],"order_id":m[1]}
    if m:=re.fullmatch(r"проверь операцию "+A+r" "+C+r" "+A,t,re.I):
        return {"action":"operations_read","account_id":m[2],"operation_id":m[1]}
    return None

def execute(service: MerchantAdmin, principal, message, operation_id, *, directly_authored=False):
    if directly_authored is not True:
        return 400,{"ok":False,"error":"direct_instruction_required"}
    request=parse(message)
    if request is None:
        return None
    return service.dispatch(principal,request,operation_id)
