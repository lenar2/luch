"""Merchant-native checkout handoff; no order submission or payment API."""
import json
import re
from urllib.parse import urlsplit

ORIGIN = "https://arnoutsshoes.co.uk"
PRODUCT = re.compile(r"https://arnoutsshoes\.co\.uk/products/([a-z0-9-]+)\?variant=([0-9]{6,18})")
DIRECT = re.compile(r"^\s*(?:купи(?:ть)?|buy)\s+(?:(\d{1,3})\s+(?:(?:шт\.?|items?)\s+)?)?(https://arnoutsshoes\.co\.uk/products/[a-z0-9-]+\?variant=[0-9]{6,18})\s*[.!]?\s*$",re.I)

def _json(fetch, url):
    try:
        raw = fetch(url, 400000)
        value = json.loads(raw) if raw else None
        return value if isinstance(value,dict) else {}
    except (ValueError,TypeError):
        return {}

def _endpoint(fetch):
    profile = _json(fetch, ORIGIN+"/.well-known/ucp")
    ucp = profile.get("ucp")
    caps = ucp.get("capabilities") if isinstance(ucp,dict) else None
    if not isinstance(caps,dict):return None
    options=caps.get("dev.ucp.shopping.permalink")
    if not isinstance(options,list):return None
    for option in options:
        if not isinstance(option,dict):continue
        config=option.get("config")
        if (option.get("version")=="2026-08-25" and isinstance(config,dict)
                and config.get("endpoint")==ORIGIN+"/buy"):
            return config["endpoint"]
    return None

def offers(urls, fetch, quantity=1):
    """Only exact, currently available public catalog variants; no guessed IDs."""
    if type(quantity) is not int or quantity<1:return []
    products={}
    verified=[]
    for url in dict.fromkeys(urls):
        m=PRODUCT.fullmatch(url) if isinstance(url,str) else None
        if not m:continue
        slug,variant=m.groups()
        if slug not in products:
            products[slug]=_json(fetch,ORIGIN+"/products/"+slug+".js")
        product=products[slug]
        rows=product.get("variants")
        if not isinstance(rows,list):continue
        matches=[row for row in rows if isinstance(row,dict) and str(row.get("id"))==variant
                 and row.get("available") is True]
        if len(matches)!=1:continue
        title=matches[0].get("title")
        if not isinstance(title,str) or not title.strip():continue
        verified.append((variant,title.strip(),url))
    if not verified:return []
    endpoint=_endpoint(fetch)
    if not endpoint:return []
    return [{"url":endpoint+"/"+vid+":"+str(quantity)+"?ucp/version=2026-08-25",
             "variant":title,"product_url":url,"quantity":quantity}
            for vid,title,url in verified]

def buttons(rows,lang,fetch):
    urls=[row.get("url") for row in rows if isinstance(row,dict) and isinstance(row.get("url"),str)]
    return [[{"text":("Купить · " if lang=="ru" else "Buy · ")+offer["variant"][:48],
              "url":offer["url"]}] for offer in offers(urls,fetch)]

def direct(message,lang,fetch):
    match=DIRECT.fullmatch(message) if isinstance(message,str) else None
    if not match:return None
    qty=int(match[1] or "1")
    url=match[2]
    items=offers([url],fetch,qty)
    ru=lang=="ru"
    if not items:
        text=("Не удалось подтвердить доступный вариант и checkout продавца. Заказ не оформлен."
              if ru else "Could not verify an available variant and merchant checkout. No order was placed.")
        return text,{"inline_keyboard":[[{"text":"Карточка товара" if ru else "View product","url":url}]]}
    offer=items[0]
    text=(("Вариант: "+offer["variant"]+" · "+str(qty)+" шт.\n"
           "Кнопка откроет новую корзину продавца с выбранным товаром. Итоговая цена, доставка и оплата — на сайте магазина. "
           "Заказ ещё не оформлен; открытие checkout не списывает деньги.")
          if ru else ("Variant: "+offer["variant"]+" · quantity "+str(qty)+"\n"
           "The button opens a new merchant cart with the selected item. Final price, delivery and payment are on the store site. "
           "No order has been placed; opening checkout does not charge you."))
    text+="\n\n"+offer["url"]
    return text,{"inline_keyboard":[[{"text":"Купить" if ru else "Buy","url":offer["url"]}]]}
