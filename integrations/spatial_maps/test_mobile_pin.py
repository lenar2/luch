"""Offline regression for an explicit Android/iOS Share draft, Telegram and the existing extension."""
import json
from pathlib import Path
import subprocess
from unittest import TestCase
from urllib.parse import urlsplit, parse_qs

from integrations.spatial_maps import server as maps, telegram_spatial as tg

PIN = "geo:51.1,13.2"


class MobilePin(TestCase):
    def test_from_mobile_via_existing_dispatch(self):
        message={"jsonrpc":"2.0","method":"tools/call","id":9,
                 "params":{"name":"maps_parse_shared_text","arguments":{"shared_text":"Встреча\n"+PIN+"\n"+PIN}}}
        parsed=maps.dispatch(message)
        self.assertEqual(parsed["id"],9)
        result=json.loads(parsed["result"]["content"][0]["text"])
        self.assertEqual(result["recognized"],1)
        self.assertFalse(any(result[k] for k in ("fetched","visit_confirmed","persisted")))
        self.assertEqual(tg.destination(result["links"][0]),{"latitude":51.1,"longitude":13.2})

    def test_telegram_owner_reply_and_saved_handoff(self):
        msg={"reply_to_message":{"from":{"id":17},"text":PIN}}
        self.assertEqual(tg.intake(msg,"Маршрут сюда",18),"Маршрут сюда")
        text=tg.intake(msg,"Маршрут сюда",17)
        saved,keyboard=tg.plan(text,"ru")
        self.assertEqual(saved.count(PIN),1)
        urls=[row[0]["url"] for row in keyboard["inline_keyboard"]]
        self.assertEqual(len(set(urls)),4)
        self.assertTrue(all(u.startswith("https://") and saved.count(u)==1 for u in urls))
        self.assertEqual(parse_qs(urlsplit(urls[0]).query),{"mlat":["51.1"],"mlon":["13.2"]})
        self.assertEqual(parse_qs(urlsplit(urls[2]).query)["rtext"],["~51.1,13.2"])

    def test_original_browser_context_never_appends_same_pin_twice(self):
        saved,buttons=tg.plan(PIN,"en")
        url=buttons["inline_keyboard"][0][0]["url"]
        js="""const m=require('./browser/map-context.js'), {url,saved}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
        const map=m.identify(url); if(!map)throw Error();
        const draft=m.appendDraft('',map,false);
        if(m.appendDraft(saved,map,true)!==saved||m.appendDraft(draft,map,true)!==draft)throw Error();"""
        subprocess.run(["node","-e",js],input=json.dumps({"url":url,"saved":saved}),
                       cwd=Path(__file__).parent,text=True,check=True)

    def test_ambiguous_search_and_invalid_coordinates_do_not_create_routes(self):
        for value in ("geo:0,0?q=shop", "geo:0,0?q=1,2&q=3,4","geo:4,5?q=2,3","geo:91,0",
                      "geo:0,-181","geo:1,2?z=12","geo:1,2#fragment","geo:1,2;u=3","geo://1,2","geo:1,2?q="):
            self.assertEqual(tg.links(value),[],value)
            self.assertIsNone(tg.plan("Directions to "+value,"en"))
        self.assertEqual(tg.links("https://example.com/?place=geo:1,2"),[])
        self.assertEqual(tg.destination(tg.links("geo:0,0?q=-33.3%2C18.4")[0]),
                         {"latitude":-33.3,"longitude":18.4})
        self.assertIsNone(tg.plan(PIN+"\ngeo:4,5","ru"))
