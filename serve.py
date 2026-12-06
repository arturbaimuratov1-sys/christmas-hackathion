import logging
import os
import smtplib
import ssl
import threading
import time
from datetime import date, timedelta
from email.message import EmailMessage
from waitress import create_server
from sqlalchemy import delete, select, update
from app import app, engine, games, members, users, mail, rows, one, add

def deliver():
    while True:
        try:
            with engine.begin() as c:
                due=c.execute(select(games.c.id).where(games.c.drawn.is_(True), games.c.reminded.is_(False), games.c.day.between(date.today(),date.today()+timedelta(days=1)))).scalars().all()
                for gid in due:
                    claimed=c.execute(update(games).where(games.c.id==gid,games.c.reminded.is_(False)).values(reminded=True))
                    if claimed.rowcount:
                        for member in rows(c,members,game=gid):
                            add(c,mail,player=member.player,subject="Скоро вручение подарков!")
            with engine.begin() as c:
                item=c.execute(select(mail).order_by(mail.c.id).limit(1).with_for_update(skip_locked=True)).mappings().first()
                if item:
                    address=one(c,users,id=item.player).email
                    if address:
                        msg=EmailMessage()
                        msg["From"]=os.environ["SMTP_FROM"]
                        msg["To"]=address
                        msg["Subject"]=item.subject
                        msg.set_content(item.subject+"\n"+os.getenv("PUBLIC_URL",""))
                        with smtplib.SMTP(os.environ["SMTP_HOST"],int(os.getenv("SMTP_PORT","587")),timeout=10) as smtp:
                            smtp.starttls(context=ssl.create_default_context())
                            if os.getenv("SMTP_USER"):
                                smtp.login(os.environ["SMTP_USER"],os.environ["SMTP_PASSWORD"])
                            smtp.send_message(msg)
                    c.execute(delete(mail).where(mail.c.id==item.id))
        except Exception:
            logging.exception("Email delivery failed")
        time.sleep(5)
if __name__=="__main__":
    if os.getenv("SMTP_HOST"):
        threading.Thread(target=deliver,daemon=True).start()
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8077"))
    server = create_server(app, host=host, port=port)
    address = f"http://{'127.0.0.1' if host == '0.0.0.0' else host}:{port}"
    print(address, flush=True)
    if os.getenv("OPEN_BROWSER") == "1":
        import webbrowser
        webbrowser.open(address)
    server.run()
