import os
import json
import secrets
import segno
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.parse import urlsplit

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from sqlalchemy import Column, Integer, String, Text, Boolean, Date, MetaData, Table, create_engine, select, insert, update, delete, func
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
base = Path(__file__).resolve().parent
KAZAKH = json.loads((base / "kk.json").read_text(encoding="utf-8"))

def language():
    return "kk" if request.cookies.get("konvert_language") == "kk" else "ru"

def translate(text):
    if language() == "ru":
        return text
    name, separator, series = text.partition(" · ")
    if separator and series.isdigit():
        return KAZAKH.get(name, name) + separator + series
    return KAZAKH.get(text, text)

def language_link(code):
    return "?" + urlencode({**request.args, "lang": code})

app.jinja_env.globals.update(t=translate, language=language, language_link=language_link)

@app.before_request
def select_language():
    if request.method == "GET" and request.args.get("lang") in ("ru", "kk"):
        query = urlencode([(k,v) for k,v in request.args.items(multi=True) if k != "lang"])
        response = redirect(request.path + ("?" + query if query else ""))
        response.set_cookie("konvert_language",request.args["lang"],max_age=31536000,
                            httponly=True,samesite="Lax",secure=app.config["SESSION_COOKIE_SECURE"])
        return response
if os.getenv("SECRET_KEY"):
    app.secret_key = os.environ["SECRET_KEY"]
else:
    key = base / ".secret"
    if not key.exists():
        key.write_text(secrets.token_hex(32))
    app.secret_key = key.read_text()
app.config.update(MAX_CONTENT_LENGTH=64000, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.getenv("HTTPS_ONLY") == "1")
url = os.getenv("DATABASE_URL", "sqlite:///" + str(base / "game.db"))
if url.startswith(("postgres://", "postgresql://")):
    url = "postgresql+psycopg://" + url.split("://", 1)[1]
engine = create_engine(url, pool_pre_ping=True)
meta = MetaData()
def table(name, *cols):
    return Table(name, meta, Column("id", Integer, primary_key=True), *cols)
def col(name, typ=String, **kw):
    return Column(name, typ, **kw)
users = table("players", col("email", unique=True), col("password"), col("name"), col("avatar"))
games = table("games", col("title"), col("owner", Integer), col("code", unique=True), col("budget", Integer), col("drawday", Date), col("day", Date), col("drawn", Boolean, default=False), col("reminded", Boolean, default=False))
from sqlalchemy import UniqueConstraint
members = table("members", col("game", Integer), col("player", Integer), col("avoid", Text, default=""), UniqueConstraint("game","player"))
wishes = table("wishes", col("member", Integer), col("title"), col("note"), col("link"))
surprises = table("surprises", col("member", Integer, unique=True, nullable=False),
                  col("mood"), col("interest"), col("already"))
MOODS = ("Попробовать новое", "Заняться любимым делом", "Отдохнуть")
INTERESTS = ("Рисование", "Музыка", "Книги", "Игры", "Кулинария", "Прогулки", "Рукоделие")
blocks = table("exclusions", col("game", Integer), col("a", Integer), col("b", Integer))
pairs = table("pairs", col("game", Integer), col("giver", Integer), col("receiver", Integer), col("bought", Boolean, default=False), col("received", Boolean, default=False), UniqueConstraint("game","giver"), UniqueConstraint("game","receiver"))
messages = table("messages", col("pair", Integer), col("sender", Integer), col("body", Text))
polls = table("gift_polls", col("message", Integer, unique=True, nullable=False),
              col("token", unique=True, nullable=False), col("first"), col("second"), col("answer"))
mail = table("outbox", col("player", Integer), col("subject"))
tags = table("gift_tags", col("pair", Integer, unique=True), col("token", unique=True), col("letter", Text))
clues = table("parcel_riddles", col("pair", Integer, unique=True), col("riddle"), col("solution"))
thanks = table("thank_you_cards", col("pair", Integer, unique=True), col("stamp"), col("body", Text))
STAMPS = ("Северное сияние", "Первый снег", "Полярная звезда")
marks = table("parcel_marks", col("pair", Integer, unique=True, nullable=False),
              col("game", Integer, nullable=False), col("slot", Integer, nullable=False),
              UniqueConstraint("game", "slot"))
meta.create_all(engine)

# Original star charts. A written name also works on a monochrome printer.
CHARTS = (
    ("Лиса", ((8,12),(29,24),(50,12),(46,35),(29,47),(12,34),(8,12))),
    ("Парус", ((10,39),(30,7),(31,39),(48,38),(38,48),(18,48),(10,39))),
    ("Корона", ((5,17),(17,29),(30,8),(42,29),(55,17),(48,42),(12,42),(5,17))),
    ("Лебедь", ((6,31),(22,37),(38,27),(46,10),(54,15),(46,10),(36,38),(22,42),(6,31))),
    ("Ключ", ((6,30),(14,21),(23,28),(16,37),(6,30),(14,21),(42,7),(46,14),(53,10))),
    ("Комета", ((5,43),(34,18),(39,7),(45,15),(55,17),(47,23),(44,32),(37,25),(12,48))),
    ("Колокол", ((9,39),(16,30),(18,17),(30,9),(42,17),(44,30),(51,39),(9,39),(30,47))),
    ("Маяк", ((14,45),(21,23),(21,14),(30,6),(39,14),(39,23),(46,45),(14,45))),
)

def parcel_mark(c, pair):
    mark = one(c, marks, pair=pair.id)
    if mark is None:
        # One transaction assigns all parcels, including games drawn before this feature.
        c.execute(update(games).where(games.c.id==pair.game).values(drawn=True))
        mark = one(c, marks, pair=pair.id)
        if mark is None:
            group_pairs = rows(c, pairs, game=pair.game)
            slots = list(range(len(group_pairs)))
            secrets.SystemRandom().shuffle(slots)
            for item, slot in zip(group_pairs, slots):
                add(c, marks, pair=item.id, game=pair.game, slot=slot)
            mark = one(c, marks, pair=pair.id)
    series, shape = divmod(mark.slot, len(CHARTS))
    name, points = CHARTS[shape]
    return {"name": name if not series else f"{name} · {series+1}", "points": points}

@app.get("/g/<int:gid>/tree")
@app.get("/g/<int:gid>/tree/counts")
def shared_tree(gid):
    with engine.begin() as c:
        game = one(c, games, id=gid)
        if not game or not game.drawn or not one(c,members,game=gid,player=session.get("uid")):
            abort(403)
        total, lit = c.execute(select(func.count(),func.count().filter(pairs.c.received.is_(True)))
                               .select_from(pairs).where(pairs.c.game==gid)).one()
        if request.path.endswith("/counts"):
            return {"total":total,"lit":lit}
        return render_template("tree.html",game=game,total=total,lit=lit)
def rows(c,t,**where):
    return c.execute(select(t).filter_by(**where).order_by(t.c.id)).mappings().all()
def one(c,t,**where):
    return next(iter(rows(c,t,**where)),None)
def add(c,t,**data):
    return c.execute(insert(t).values(**data)).inserted_primary_key[0]
def edit(c,t,i,**data):
    c.execute(update(t).where(t.c.id==i).values(**data))
def field(n,size=160):
    return request.form.get(n,"").strip()[:size]
def need(ok,msg):
    if not ok:
        raise ValueError(msg)
def match(ids, exclusions):
    allowed = {i:[j for j in ids if i!=j and tuple(sorted((i,j))) not in exclusions] for i in ids}
    rng = secrets.SystemRandom()
    for choices in allowed.values():
        rng.shuffle(choices)
    owners = {}
    def assign(i,seen):
        for j in allowed[i]:
            if j in seen:
                continue
            seen.add(j)
            if j not in owners or assign(owners[j],seen):
                owners[j]=i
                return True
        return False
    order=list(ids)
    rng.shuffle(order)
    if all(assign(i,set()) for i in order):
        return [(i,j) for j,i in owners.items()]
    return []
@app.before_request
def protect():
    session.setdefault("csrf",secrets.token_hex(24))
    if request.method=="POST" and request.form.get("csrf")!=session["csrf"]:
        abort(403)
@app.after_request
def private(r):
    r.headers["Cache-Control"]="no-store"
    r.headers["Referrer-Policy"]="no-referrer"
    return r
@app.get("/join/<code>")
def invitation(code):
    session["invite"]=code
    return redirect("/")

def conversations(c, outgoing, incoming):
    chats = []
    for title, side, pair in (("Спросить получателя", "out", outgoing),
                              ("Мой Тайный Санта", "in", incoming)):
        query = (select(messages.c.sender, messages.c.body, polls.c.token, polls.c.first,
                        polls.c.second, polls.c.answer)
                 .select_from(messages.outerjoin(polls, messages.c.id == polls.c.message))
                 .where(messages.c.pair == pair.id).order_by(messages.c.id))
        chats.append((title, side, c.execute(query).mappings().all()))
    return chats

@app.get("/g/<int:gid>/chats")
def live_chats(gid):
    uid = session.get("uid")
    with engine.begin() as c:
        outgoing = one(c, pairs, game=gid, giver=uid)
        incoming = one(c, pairs, game=gid, receiver=uid)
        if not outgoing or not incoming:
            abort(403)
        return {side: render_template("chat_feed.html", side=side, chat=chat, gid=gid, uid=uid)
                for _, side, chat in conversations(c, outgoing, incoming)}

@app.get("/g/<int:gid>/delivery")
def delivery(gid):
    with engine.begin() as c:
        pair = one(c, pairs, game=gid, giver=session.get("uid"))
        if not pair: abort(403)
        return {"received": pair.received}

@app.route("/g/<int:gid>/tag", methods=["GET","POST"])
def gift_tag(gid):
    with engine.begin() as c:
        pair = one(c, pairs, game=gid, giver=session.get("uid"))
        if not pair or not pair.bought: abort(403)
        if request.method == "POST":
            # Serialize saves so repeated submissions keep the printed QR valid.
            c.execute(update(pairs).where(pairs.c.id==pair.id).values(bought=True))
            letter = field("letter", 1200)
            riddle, solution = field("riddle",240), field("solution",120)
            if not letter:
                flash("Добавьте несколько слов для получателя.")
            elif bool(riddle) != bool(solution):
                flash("У загадки должны быть и вопрос, и ответ.")
            else:
                tag = one(c, tags, pair=pair.id)
                if tag:
                    edit(c, tags, tag.id, letter=letter)
                else:
                    add(c, tags, pair=pair.id, token=secrets.token_urlsafe(24), letter=letter)
                c.execute(delete(clues).where(clues.c.pair==pair.id))
                if riddle:
                    add(c,clues,pair=pair.id,riddle=riddle,solution=solution)
            return redirect(url_for("gift_tag", gid=gid))
        tag = one(c, tags, pair=pair.id)
        address = None
        qr = None
        if tag:
            origin = os.getenv("PUBLIC_URL") or request.url_root
            address = origin.rstrip("/") + url_for("gift_letter", token=tag.token)
            qr = segno.make_qr(address, error="m").png_data_uri(scale=6, border=4)
        return render_template("gift.html", mode="tag", pair=pair, tag=tag, qr=qr,mark=parcel_mark(c,pair),
                               address=address, recipient=one(c,users,id=pair.receiver).name,
                               clue=one(c,clues,pair=pair.id), card=one(c,thanks,pair=pair.id))

@app.route("/letter/<token>", methods=["GET","POST"])
def gift_letter(token):
    with engine.begin() as c:
        tag = one(c, tags, token=token)
        if not tag: abort(404)
        uid = session.get("uid")
        if not uid:
            session["pending_letter"] = token
            return redirect("/")
        pair = one(c, pairs, id=tag.pair)
        if not pair or pair.receiver != uid:
            return render_template("gift.html",mode="private"),403
        if request.method == "POST":
            if request.form.get("send")=="thanks":
                if not pair.received: abort(403)
                stamp, body = field("stamp"), field("note",500)
                if stamp not in STAMPS or not body:
                    flash("Выберите марку и напишите пару слов.")
                else:
                    c.execute(update(pairs).where(pairs.c.id==pair.id).values(received=True))
                    if not one(c,thanks,pair=pair.id):
                        add(c,thanks,pair=pair.id,stamp=stamp,body=body)
                        add(c,messages,pair=pair.id,sender=uid,body=f"Открытка «{stamp}»\n{body}")
                        add(c,mail,player=pair.giver,subject="Вам пришла открытка от получателя!")
                return redirect(url_for("gift_letter",token=token))
            edit(c,pairs,pair.id,received=True)
            return redirect(url_for("gift_letter",token=token))
        return render_template("gift.html", mode="letter", pair=pair, tag=tag,
                               clue=one(c,clues,pair=pair.id),card=one(c,thanks,pair=pair.id),stamps=STAMPS)
@app.get("/")
@app.get("/g/<int:gid>")
def home(gid=None):
    with engine.begin() as c:
        uid=session.get("uid")
        me=one(c,users,id=uid) if uid else None
        ctx=dict(me=me,g=None,invite=session.get("invite",""))
        ctx["invited_game"] = one(c,games,code=ctx["invite"]) if ctx["invite"] else None
        if me and not gid:
            ctx["mine"]=c.execute(select(games).join(members,members.c.game==games.c.id).where(members.c.player==uid)).mappings().all()
            steps = {}
            for game in ctx["mine"]:
                link = url_for("home",gid=game.id)
                member = one(c,members,game=game.id,player=uid)
                if not game.drawn:
                    ready = one(c,wishes,member=member.id) or one(c,surprises,member=member.id)
                    if ready:
                        step = ("Перейти к жеребьёвке" if game.owner==uid else "Посмотреть участников",link+"#players")
                    else:
                        step = ("Рассказать, что мне нравится",link+"#preferences")
                else:
                    pair = one(c,pairs,game=game.id,giver=uid)
                    if pair.bought:
                        label = "Посмотреть бирку" if one(c,tags,pair=pair.id) else "Подготовить подарок к вручению"
                        step = (label,url_for("gift_tag",gid=game.id))
                    else:
                        step = ("Открыть мой конверт",link+"?open=1#envelope")
                steps[game.id] = step
            ctx["steps"] = steps
        if gid and me:
            member=one(c,members,game=gid,player=uid)
            if not member: abort(403)
            g=one(c,games,id=gid)
            people=c.execute(select(users.c.id,users.c.name,users.c.avatar).join(members,members.c.player==users.c.id).where(members.c.game==gid)).mappings().all()
            names={p.id:p.name for p in people}
            ctx.update(g=g,m=member,people=people,names=names,w=rows(c,wishes,member=member.id),blocks=rows(c,blocks,game=gid))
            ctx.update(surprise=one(c,surprises,member=member.id), moods=MOODS, interests=INTERESTS)
            if g.drawn:
                out=one(c,pairs,game=gid,giver=uid)
                inc=one(c,pairs,game=gid,receiver=uid)
                ctx["my_mark"] = parcel_mark(c,inc)
                target=one(c,members,game=gid,player=out.receiver)
                ctx["hint"] = one(c,surprises,member=target.id)
                ctx.update(recipient=names[out.receiver],target=target,tw=rows(c,wishes,member=target.id),out=out,inc=inc,chats=conversations(c,out,inc), gid=gid, uid=uid)
                if uid==g.owner:
                    ctx["counts"]=[c.scalar(select(func.count()).select_from(pairs).where(pairs.c.game==gid,flag.is_(True))) for flag in (pairs.c.bought,pairs.c.received)]
        return render_template("home.html",**ctx)
@app.post("/do/<action>")
def act(action):
    gid=request.form.get("gid",type=int)
    uid=session.get("uid")
    try:
        with engine.begin() as c:
            if action in ("login","register"):
                email=field("email",254).lower()
                pw=request.form.get("password","")
                person=one(c,users,email=email)
                if action=="register":
                    need(not person and field("name") and "@" in email and 8<=len(pw)<=256,"Проверьте имя, почту и пароль (от 8 символов). Возможно, почта уже занята.")
                    uid=add(c,users,email=email,password=generate_password_hash(pw),name=field("name",60),avatar=field("avatar",8))
                else:
                    need(person and check_password_hash(person.password,pw),"Проверьте почту и пароль.")
                    uid=person.id
                session["uid"]=uid
                token = session.pop("pending_letter",None)
                if token:
                    return redirect(url_for("gift_letter",token=token))
            elif not uid or not one(c,users,id=uid): abort(403)
            elif action=="logout":
                session.clear()
            elif action=="delete":
                need(check_password_hash(one(c,users,id=uid).password,request.form.get("password","")),"Проверьте пароль.")
                for m in rows(c,members,player=uid):
                    c.execute(delete(wishes).where(wishes.c.member==m.id))
                    c.execute(delete(surprises).where(surprises.c.member==m.id))
                    g=one(c,games,id=m.game)
                    edit(c,members,m.id,avoid="")
                    if not g.drawn:
                        c.execute(delete(blocks).where(blocks.c.game==g.id,(blocks.c.a==uid)|(blocks.c.b==uid)))
                        c.execute(delete(members).where(members.c.id==m.id))
                    if g.owner==uid:
                        successors=[x.player for x in rows(c,members,game=g.id) if x.player!=uid and one(c,users,id=x.player).email]
                        edit(c,games,g.id,owner=next(iter(successors),None))
                c.execute(delete(polls).where(polls.c.message.in_(
                    select(messages.c.id).join(pairs,messages.c.pair==pairs.c.id)
                    .where((pairs.c.giver==uid)|(pairs.c.receiver==uid)))))
                c.execute(delete(messages).where(messages.c.sender==uid))
                c.execute(delete(tags).where(tags.c.pair.in_(select(pairs.c.id).where((pairs.c.giver==uid)|(pairs.c.receiver==uid)))))
                for private_table in (clues,thanks):
                    c.execute(delete(private_table).where(private_table.c.pair.in_(
                        select(pairs.c.id).where((pairs.c.giver==uid)|(pairs.c.receiver==uid)))))
                c.execute(delete(mail).where(mail.c.player==uid))
                edit(c,users,uid,email=None,password="",name="Удалённый участник",avatar="✉")
                session.clear()
            elif action=="create":
                drawday=date.fromisoformat(field("drawday"))
                day=date.fromisoformat(field("day"))
                budget=request.form.get("budget",type=int)
                need(field("title") and budget and 0<budget<=10000000 and day>=drawday,"Проверьте название, бюджет и даты.")
                gid=add(c,games,title=field("title"),owner=uid,code=secrets.token_urlsafe(8),budget=budget,drawday=drawday,day=day)
                add(c,members,game=gid,player=uid)
            elif action=="join":
                game=one(c,games,code=field("code"))
                need(game,"Игра с таким кодом не найдена.")
                gid=game.id
                if not one(c,members,game=gid,player=uid):
                    lock=c.execute(update(games).where(games.c.id==gid,games.c.drawn.is_(False)).values(drawn=False))
                    need(lock.rowcount,"Жеребьёвка уже прошла. Состав игры закрыт.")
                    add(c,members,game=gid,player=uid)
                session.pop("invite",None)
            else:
                g=one(c,games,id=gid)
                m=one(c,members,game=gid,player=uid)
                if not g or not m: abort(403)
                if action=="wish":
                    link=field("link",1500)
                    need(field("title") and (not link or urlsplit(link).scheme in ("https","http") and urlsplit(link).hostname),"Введите название и обычную ссылку на товар.")
                    add(c,wishes,member=m.id,title=field("title"),note=field("note",1000),link=link)
                elif action=="surprise":
                    mood, interest = field("mood"), field("interest")
                    need(mood in MOODS and interest in INTERESTS, "Выберите настроение и увлечение.")
                    values = dict(mood=mood, interest=interest, already=field("already",300))
                    if engine.dialect.name == "postgresql":
                        from sqlalchemy.dialects.postgresql import insert as insert_hint
                    else:
                        from sqlalchemy.dialects.sqlite import insert as insert_hint
                    statement = insert_hint(surprises).values(member=m.id, **values)
                    c.execute(statement.on_conflict_do_update(index_elements=["member"], set_=values))
                    flash("Подсказка для Санты сохранена.")
                elif action=="forget_hint":
                    c.execute(delete(surprises).where(surprises.c.member==m.id))
                    flash("Подсказка удалена.")
                elif action=="avoid": edit(c,members,m.id,avoid=field("avoid",1000))
                elif action in ("block","unblock","draw"):
                    if g.owner!=uid: abort(403)
                    lock=c.execute(update(games).where(games.c.id==gid,games.c.drawn.is_(False)).values(drawn=action=="draw"))
                    need(lock.rowcount,"Жеребьёвка уже проведена.")
                    ids=[x.player for x in rows(c,members,game=gid)]
                    if action=="block":
                        a,b=sorted([request.form.get(k,type=int) or 0 for k in ("a","b")])
                        need(a!=b and a in ids and b in ids,"Выберите двух разных участников.")
                        if not one(c,blocks,game=gid,a=a,b=b): add(c,blocks,game=gid,a=a,b=b)
                    elif action=="unblock":
                        c.execute(delete(blocks).where(blocks.c.game==gid,blocks.c.id==request.form.get("block",type=int)))
                    else:
                        need(len(ids)>=3,"Пригласите хотя бы трёх участников, включая себя.")
                        result=match(ids,{(x.a,x.b) for x in rows(c,blocks,game=gid)})
                        need(result,"С этими исключениями распределить подарки невозможно. Уберите одно из исключений.")
                        for i,j in result:
                            add(c,pairs,game=gid,giver=i,receiver=j)
                            add(c,mail,player=i,subject="Жеребьёвка прошла. Откройте свой конверт!")
                elif action=="poll":
                    pair=one(c,pairs,game=gid,giver=uid)
                    if not pair: abort(403)
                    question, first, second = field("question"), field("first",80), field("second",80)
                    need(question and first and second and first.casefold()!=second.casefold(),
                         "Введите вопрос и два разных варианта ответа.")
                    message=add(c,messages,pair=pair.id,sender=uid,body=question)
                    add(c,polls,message=message,token=secrets.token_urlsafe(18),first=first,second=second)
                    add(c,mail,player=pair.receiver,subject="Тайный Санта прислал вопрос.")
                elif action=="vote":
                    pair=one(c,pairs,game=gid,receiver=uid)
                    if not pair: abort(403)
                    vote=field("answer")
                    need(vote in ("first","second"),"Выберите один из вариантов.")
                    visible=select(messages.c.id).where(messages.c.pair==pair.id)
                    poll=one(c,polls,token=field("token"))
                    if not poll or not one(c,messages,id=poll.message,pair=pair.id): abort(403)
                    changed=c.execute(update(polls).where(polls.c.id==poll.id,polls.c.message.in_(visible),
                                      polls.c.answer.is_(None)).values(answer=vote))
                    if changed.rowcount:
                        add(c,mail,player=pair.giver,subject="Получатель ответил на ваш вопрос.")
                elif action in ("message","bought","received"):
                    outgoing=action=="bought" or action=="message" and field("side")=="out"
                    p=one(c,pairs,game=gid,**({"giver":uid} if outgoing else {"receiver":uid}))
                    if not p: abort(403)
                    if action=="message":
                        need(field("body",2000),"Напишите сообщение.")
                        add(c,messages,pair=p.id,sender=uid,body=field("body",2000))
                        add(c,mail,player=p.receiver if outgoing else p.giver,subject="Вам пришло сообщение в игре.")
                    else: edit(c,pairs,p.id,**{action:True})
                else: abort(404)
    except ValueError as e:
        flash(str(e) if "Invalid isoformat" not in str(e) else "Проверьте даты.")
        if action=="join": gid=None
        if action=="login": return redirect(url_for("home",auth="login"))
    if gid and uid and action in ("wish","avoid","surprise","forget_hint"):
        return redirect(url_for("home",gid=gid,_anchor="preferences"))
    if gid and uid and action in ("block","unblock"):
        return redirect(url_for("home",gid=gid,_anchor="players"))
    if gid and uid and action in ("message","poll","vote"):
        side = "in" if action=="vote" or action=="message" and field("side")=="in" else "out"
        return redirect(url_for("home",gid=gid,_anchor="chat-"+side))
    return redirect(url_for("home",gid=gid) if gid and uid else "/")
