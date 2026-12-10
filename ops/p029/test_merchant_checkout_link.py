import json,unittest
import merchant_checkout_link as m
class Tests(unittest.TestCase):
    def setUp(self):
        self.url=m.ORIGIN+"/products/shoe?variant=12345678"
        self.catalog={"variants":[{"id":12345678,"title":"Chocolate / UK 5","available":True},
          {"id":12345679,"title":"UK 6","available":False}]}
        self.profile={"ucp":{"capabilities":{"dev.ucp.shopping.permalink":[{"version":"2026-08-25","config":{"endpoint":m.ORIGIN+"/buy"}}]}}}
        self.calls=[]
    def fetch(self,url,limit):
        self.calls.append(url)
        return json.dumps(self.profile if url.endswith("/.well-known/ucp") else self.catalog)
    def test_exact(self):
        text,markup=m.direct("Купить "+self.url,"ru",self.fetch)
        self.assertIn("не списывает",text)
        self.assertEqual(markup["inline_keyboard"][0][0]["url"],m.ORIGIN+"/buy/12345678:1?ucp/version=2026-08-25")
        self.assertEqual(self.calls,[m.ORIGIN+"/products/shoe.js",m.ORIGIN+"/.well-known/ucp"])
    def test_quantity(self):
        self.assertIn("/12345678:2?",m.direct("buy 2 "+self.url,"en",self.fetch)[1]["inline_keyboard"][0][0]["url"])
    def test_no_guess(self):
        self.assertEqual(m.offers([self.url.replace("12345678","12345679")],self.fetch),[])
        self.assertEqual(m.offers([self.url.replace("12345678","12345670")],self.fetch),[])
        self.assertIsNone(m.direct("buy https://evil.example/products/shoe?variant=12345678","en",self.fetch))
    def test_profile_origin(self):
        self.profile["ucp"]["capabilities"]["dev.ucp.shopping.permalink"][0]["config"]["endpoint"]="https://evil.example/buy"
        self.assertEqual(m.offers([self.url],self.fetch),[])
    def test_no_payment_or_bank_data(self):
        self.assertEqual(m.direct("Купить 0 "+self.url,"ru",self.fetch)[1]["inline_keyboard"][0][0]["url"],self.url)
        self.assertEqual(self.calls,[])
    def test_result_buttons(self):
        rows=[{"url":self.url},{"url":self.url.replace("12345678","12345679")}]
        buttons=m.buttons(rows,"ru",self.fetch)
        self.assertEqual(len(buttons),1)
        self.assertTrue(buttons[0][0]["text"].startswith("Купить"))
        self.assertEqual(self.calls.count(m.ORIGIN+"/products/shoe.js"),1)
if __name__=="__main__":unittest.main()
