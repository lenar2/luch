"""Run using python3 -m unittest discover -s integrations/spatial_maps -p 'test_*.py'."""
import json
import pathlib
import subprocess
import sys
import unittest
from urllib.parse import parse_qs, urlsplit

SERVER = pathlib.Path(__file__).with_name("server.py")

def call(i,name,**arguments):
    return {"jsonrpc":"2.0","id":i,"method":"tools/call",
            "params":{"name":name,"arguments":arguments}}

class TestSpatialMCP(unittest.TestCase):
    def test_stdio(self):
        requests=[
          {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"luch-test","version":"1"}}},
          {"jsonrpc":"2.0","method":"notifications/initialized"},
          {"jsonrpc":"2.0","id":2,"method":"tools/list"},
          call(3,"maps_search_links",query="кафе & парк"),
          call(4,"maps_route_links",origin={"latitude":55.75,"longitude":37.62},destination={"latitude":55.8,"longitude":37.65},mode="walking"),
          call(5,"maps_location_links",latitude=51.5,longitude=-0.1),
          call(6,"maps_parse_shared_link",shared_url="https://yandex.ru/maps/?rtext=55.75%2C37.62~55.8%2C37.65&rtt=pd"),
          call(7,"maps_parse_shared_link",shared_url="https://maps.app.goo.gl/example"),
          call(8,"maps_location_links",latitude=91,longitude=0),
          call(9,"maps_parse_shared_link",shared_url="https://www.google.com.evil.example/maps/?query=x"),
          call(10,"maps_route_links",destination="Горно-Алтайск"),
          call(11,"maps_parse_shared_text",shared_text="Место на карте\nhttps://www.google.de/maps/search/?api=1&query=Park\nhttps://maps.app.goo.gl/example\nhttps://www.google.de/maps/search/?api=1&query=Park\nhttps://evil.example/x"),
          call(12,"maps_parse_shared_text",shared_text="No map here"),
        ]
        run=subprocess.run([sys.executable,str(SERVER)],input="".join(json.dumps(x)+"\n" for x in requests),capture_output=True,text=True,check=True,timeout=10)
        replies={r["id"]:r["result"] for r in map(json.loads,run.stdout.splitlines())}
        def payload(i): return json.loads(replies[i]["content"][0]["text"])
        self.assertEqual(len(replies),12)
        self.assertEqual(replies[1]["protocolVersion"],"2025-11-25")
        self.assertEqual(len(replies[2]["tools"]),5)
        search=payload(3)
        self.assertEqual(len(search),4)
        self.assertTrue(all(not x["api_called"] for x in search))
        self.assertEqual(parse_qs(urlsplit(search[0]["url"]).query)["query"],["кафе & парк"])
        route=payload(4)["links"]
        self.assertEqual(len(route),3)
        self.assertTrue(all(not x["route_calculated"] for x in route))
        self.assertEqual(parse_qs(urlsplit(route[1]["url"]).query)["rtext"],["55.75,37.62~55.8,37.65"])
        self.assertEqual(len(payload(5)),4)
        self.assertEqual(payload(6)["provider"],"yandex")
        self.assertFalse(payload(6)["visit_confirmed"])
        self.assertTrue(payload(7)["unresolved"])
        self.assertFalse(payload(7)["fetched"])
        self.assertTrue(replies[8]["isError"])
        self.assertTrue(replies[9]["isError"])
        self.assertTrue(payload(10)["yandex_coordinates_required"])
        self.assertEqual(payload(11)["recognized"],2)
        self.assertTrue(payload(11)["links"][1]["unresolved"])
        self.assertFalse(payload(11)["visit_confirmed"])
        self.assertFalse(payload(11)["persisted"])
        self.assertEqual(payload(12)["recognized"],0)

if __name__=="__main__":
    unittest.main()
