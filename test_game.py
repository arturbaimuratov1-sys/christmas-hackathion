import os
import unittest
os.environ["DATABASE_URL"]="sqlite://"
os.environ["SECRET_KEY"]="test-only"
from app import app, match, engine, pairs, rows

class Exchange(unittest.TestCase):
    def test_exclusions(self):
        for n in (3,4,5,6):
            ids=list(range(n))
            excluded={(0,1)} if n>3 else set()
            result=match(ids,excluded)
            self.assertEqual(sorted(i for i,j in result),ids)
            self.assertEqual(sorted(j for i,j in result),ids)
            self.assertTrue(all(i!=j and tuple(sorted((i,j))) not in excluded for i,j in result))
        self.assertEqual(match([1,2,3],{(1,2)}),[])

    def test_game(self):
        clients=[app.test_client() for _ in range(4)]
        def post(client,action,**data):
            client.get("/")
            with client.session_transaction() as s:
                data["csrf"]=s["csrf"]
            return client.post("/do/"+action,data=data,follow_redirects=True)
        for i,c in enumerate(clients):
            self.assertEqual(post(c,"register",name="Player"+str(i),email=f"p{i}@example.com",password="password1",avatar="X").status_code,200)
        r=post(clients[0],"create",title="Christmas",budget="1000",drawday="2026-12-20",day="2026-12-25")
        import re
        code=re.search(rb"/join/([A-Za-z0-9_-]+)",r.data)[1].decode()
        for c in clients[1:3]:
            post(c,"join",code=code)
        self.assertEqual(clients[3].get("/g/1").status_code,403)
        for c in clients[:3]:
            post(c,"wish",gid=1,title="Book")
        def save_hint(client, already):
            return post(client,"surprise",gid=1,mood="Попробовать новое",interest="Рисование",already=already)
        self.assertEqual(save_hint(clients[3],"outside").status_code,403)
        save_hint(clients[1],"First pencil")
        saved=save_hint(clients[1],"Secret pencils")
        self.assertIn(b"Secret pencils",saved.data)
        self.assertNotIn(b"First pencil",saved.data)
        self.assertNotIn(b"Secret pencils",clients[0].get("/g/1").data)
        post(clients[0],"draw",gid=1)
        with engine.begin() as c:
            result=rows(c,pairs,game=1)
        self.assertEqual(len(result),3)
        assigned=next(pair.giver for pair in result if pair.receiver==2)
        for i,client in enumerate(clients[:3],1):
            page=client.get("/g/1").data
            self.assertEqual(b"Secret pencils" in page,i in (2,assigned))
        post(clients[1],"forget_hint",gid=1)
        self.assertNotIn(b"Secret pencils",clients[assigned-1].get("/g/1").data)
        p=result[0]
        a,b=clients[p.giver-1],clients[p.receiver-1]
        post(a,"message",gid=1,side="out",body="Blue or red?")
        self.assertIn(b"Blue or red?",b.get("/g/1").data)
        third=next(c for c in clients[:3] if c not in (a,b))
        self.assertNotIn(b"Blue or red?",third.get("/g/1").data)
        post(a,"poll",gid=1,question="Choose paint",first="Ink",second="Gouache")
        incoming=b.get("/g/1/chats").json["in"]
        token=re.search(r'name="token" value="([^"]+)"',incoming)[1]
        self.assertNotIn("Choose paint",str(third.get("/g/1/chats").json))
        self.assertEqual(clients[3].get("/g/1/chats").status_code,403)
        self.assertEqual(post(a,"vote",gid=1,token=token,answer="first").status_code,403)
        post(b,"vote",gid=1,token=token,answer="second")
        post(b,"vote",gid=1,token=token,answer="first")
        self.assertIn("Выбор получателя · Gouache",a.get("/g/1/chats").json["out"])
        post(a,"bought",gid=1)
        def submit(client,path,**data):
            with client.session_transaction() as s:
                data["csrf"]=s["csrf"]
            return client.post(path,data=data,follow_redirects=True)
        card=submit(a,"/g/1/tag",letter="Private winter note",riddle="Many pages?",solution="Book")
        self.assertEqual(card.status_code,200)
        self.assertIn(b"data:image/png;base64,",card.data)
        def my_mark(client):
            page=client.get("/g/1").get_data(as_text=True)
            panel=page.split('<details class="finder">',1)[1].split("</details>",1)[0]
            return re.search(r"<h3>([^<]+)</h3>", panel)[1]
        marks=[my_mark(client) for client in clients[:3]]
        self.assertEqual(len(set(marks)),3)
        label=card.get_data(as_text=True).split('class="print-tag">',1)[1].split("</article>",1)[0]
        self.assertIn(f"<h2>{my_mark(b)}</h2>",label)
        self.assertNotIn("Player",label)
        self.assertEqual(a.get("/g/1/tree/counts").json,{"lit":0,"total":3})
        self.assertEqual(clients[3].get("/g/1/tree/counts").status_code,403)
        tree=a.get("/g/1/tree").get_data(as_text=True)
        self.assertEqual(tree.count("data-lamp="),3)
        self.assertNotIn("Player",tree)
        letter_path=re.search(rb'href="http://localhost(/letter/[^"]+)"',card.data)[1].decode()
        self.assertEqual(third.get(letter_path).status_code,403)
        self.assertNotIn(b"Private winter note",third.get(letter_path).data)
        guest=app.test_client()
        self.assertEqual(guest.get(letter_path).status_code,302)
        opened=submit(guest,"/do/login",email=f"p{p.receiver-1}@example.com",password="password1")
        self.assertIn(b"Private winter note",opened.data)
        self.assertIn(b"Many pages?",opened.data)
        self.assertEqual(submit(guest,letter_path,send="thanks",stamp="Первый снег",note="Thanks!").status_code,403)
        self.assertFalse(a.get("/g/1/delivery").json["received"])
        submit(guest,letter_path)
        thank=submit(guest,letter_path,send="thanks",stamp="Первый снег",note="Thanks for the sketchbook!")
        self.assertIn(b"Thanks for the sketchbook!",thank.data)
        submit(guest,letter_path,send="thanks",stamp="Первый снег",note="Duplicate!")
        self.assertIn(b"Thanks for the sketchbook!",a.get("/g/1/tag").data)
        self.assertNotIn(b"Duplicate!",a.get("/g/1/tag").data)
        self.assertNotIn(b"Thanks for the sketchbook!",a.get("/g/1/tag?show=1").data)
        self.assertNotIn(b"Thanks for the sketchbook!",third.get("/g/1/chats").data)
        submit(guest,letter_path)
        self.assertEqual(a.get("/g/1/tree/counts").json,{"lit":1,"total":3})
        for client in clients[:3]: post(client,"received",gid=1)
        self.assertIn('id="treetop" class="on"',a.get("/g/1/tree").get_data(as_text=True))
        self.assertTrue(a.get("/g/1/delivery").json["received"])
        with engine.begin() as c:
            pair=next(x for x in rows(c,pairs) if x.id==p.id)
            self.assertTrue(pair.bought and pair.received)
