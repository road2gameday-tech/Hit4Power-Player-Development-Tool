import os
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import FastAPI, Request, Form, UploadFile, File, Depends, BackgroundTasks
from fastapi.responses import RedirectResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from starlette.datastructures import URL
from starlette import status
from starlette.responses import Response
from fastapi import HTTPException

from sqlalchemy.orm import Session

from .database import Base, engine, SessionLocal
from .models import Instructor, Player, PlayerMetric, Note, Drill, PlayerDrill, Star, AGE_GROUPS
from .utils import hash_password, verify_password, generate_login_code
from .seed import ensure_default_instructor

# --- setup ---
app = FastAPI()
app.add_middleware(SessionMiddleware, secret_key=os.getenv("SECRET_KEY", "dev-secret-change-me"))

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")
templates.env.globals["now"] = datetime.utcnow

# db init
Base.metadata.create_all(bind=engine)
with SessionLocal() as db:
    ensure_default_instructor(db)

# --- dependencies ---
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def current_instructor(request: Request, db: Session = Depends(get_db)) -> Optional[Instructor]:
    if request.session.get("role") == "instructor":
        return db.get(Instructor, request.session.get("instructor_id"))
    return None

def require_instructor(request: Request, db: Session = Depends(get_db)) -> Instructor:
    inst = current_instructor(request, db)
    if not inst:
        raise HTTPException(status_code=302, detail="Login required")
    return inst

def current_player(request: Request, db: Session = Depends(get_db)) -> Optional[Player]:
    if request.session.get("role") == "player":
        return db.get(Player, request.session.get("player_id"))
    return None

# --- helpers ---
def flash(request: Request, message: str, category: str = "success"):
    msgs = request.session.get("_flashes", [])
    msgs.append((category, message))
    request.session["_flashes"] = msgs

def consume_flashes(request: Request):
    msgs = request.session.pop("_flashes", [])
    return msgs

templates.env.globals["get_flashed_messages"] = lambda with_categories=False: consume_flashes

def save_upload(file: UploadFile, folder: str) -> str:
    os.makedirs(folder, exist_ok=True)
    filename = f"{int(datetime.utcnow().timestamp())}_{file.filename}".replace(' ', '_')
    path = os.path.join(folder, filename)
    with open(path, 'wb') as f:
        f.write(file.file.read())
    return path

# --- routes ---
@app.get("/", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)):
    my_count = None
    if request.session.get('role') == 'instructor':
        inst = db.get(Instructor, request.session.get('instructor_id'))
        my_count = db.query(Star).filter(Star.instructor_id == inst.id).count()
        return RedirectResponse(url=request.url_for('instructor_clients'))
    if request.session.get('role') == 'player':
        return RedirectResponse(url=request.url_for('player_dashboard'))
    return templates.TemplateResponse("login.html", {"request": request, "title": "Login", "my_count": my_count})

# --- auth ---
@app.post("/login/instructor")
def login_instructor(request: Request, email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    inst = db.query(Instructor).filter(Instructor.email == email).first()
    if not inst or not verify_password(password, inst.password_hash):
        flash(request, "Invalid credentials.", "error")
        return RedirectResponse(request.url_for("home"), status_code=303)
    request.session.clear()
    request.session["role"] = "instructor"
    request.session["instructor_id"] = inst.id
    return RedirectResponse(request.url_for("instructor_clients"), status_code=303)

@app.post("/login/player")
def login_player(request: Request, code: str = Form(...), db: Session = Depends(get_db)):
    p = db.query(Player).filter(Player.login_code == code.strip()).first()
    if not p:
        flash(request, "Invalid code.", "error")
        return RedirectResponse(request.url_for("home"), status_code=303)
    request.session.clear()
    request.session["role"] = "player"
    request.session["player_id"] = p.id
    return RedirectResponse(request.url_for("player_dashboard"), status_code=303)

@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)

# --- instructor: clients ---
@app.get("/instructor/clients", response_class=HTMLResponse, name="instructor_clients")
def instructor_clients(request: Request, db: Session = Depends(get_db), inst: Instructor = Depends(require_instructor)):
    # compute grouped players
    grouped = {g: [] for g in AGE_GROUPS}
    stars = {s.player_id for s in db.query(Star).filter(Star.instructor_id == inst.id).all()}

    players = db.query(Player).order_by(Player.last_name.asc()).all()
    for p in players:
        # sessions = number of metric records
        sessions = db.query(PlayerMetric).filter(PlayerMetric.player_id == p.id).count()
        grouped[p.age_group].append({
            "id": p.id, "name": f"{p.first_name} {p.last_name}", "sessions": sessions, "starred": p.id in stars
        })
    my_count = len(stars)
    return templates.TemplateResponse("instructor_clients.html", {"request": request, "grouped": grouped, "age_groups": AGE_GROUPS, "my_count": my_count})

@app.get("/instructor/clients/my", response_class=HTMLResponse, name="my_clients")
def my_clients(request: Request, db: Session = Depends(get_db), inst: Instructor = Depends(require_instructor)):
    stars = db.query(Star).filter(Star.instructor_id == inst.id).all()
    player_ids = [s.player_id for s in stars]
    grouped = {g: [] for g in AGE_GROUPS}
    for p in db.query(Player).filter(Player.id.in_(player_ids)).order_by(Player.last_name.asc()).all():
        sessions = db.query(PlayerMetric).filter(PlayerMetric.player_id == p.id).count()
        grouped[p.age_group].append({"id": p.id, "name": f"{p.first_name} {p.last_name}", "sessions": sessions, "starred": True})
    return templates.TemplateResponse("instructor_clients.html", {"request": request, "grouped": grouped, "age_groups": AGE_GROUPS, "my_count": len(stars)})

@app.post("/toggle_star")
def toggle_star(request: Request, data: Dict[str, int], db: Session = Depends(get_db), inst: Instructor = Depends(require_instructor)):
    pid = int(data.get("player_id"))
    existing = db.query(Star).filter(Star.instructor_id == inst.id, Star.player_id == pid).first()
    if existing:
        db.delete(existing); db.commit()
        starred = False
    else:
        s = Star(instructor_id=inst.id, player_id=pid)
        db.add(s); db.commit()
        starred = True
    my_count = db.query(Star).filter(Star.instructor_id == inst.id).count()
    return JSONResponse({"ok": True, "starred": starred, "my_count": my_count})

# --- create player & bulk CSV ---
@app.post("/players/create")
def create_player(
    request: Request,
    first_name: str = Form(...),
    last_name: str = Form(...),
    age_group: str = Form(...),
    email: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    photo: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    inst: Instructor = Depends(require_instructor),
):
    if age_group not in AGE_GROUPS:
        flash(request, "Invalid age group.", "error")
        return RedirectResponse(request.url_for("instructor_clients"), status_code=303)

    code = generate_login_code(6)
    while db.query(Player).filter(Player.login_code == code).first():
        code = generate_login_code(6)

    photo_path = None
    if photo and photo.filename:
        photo_path = save_upload(photo, "static/uploads")

    p = Player(first_name=first_name.strip(), last_name=last_name.strip(), age_group=age_group, email=email, phone=phone, login_code=code, photo_path=photo_path)
    db.add(p); db.commit()

    flash(request, f"Player created. Login code: <strong>{code}</strong>", "success")
    return RedirectResponse(request.url_for("instructor_clients"), status_code=303)

@app.post("/players/bulk_import")
def bulk_import(request: Request, csv_file: UploadFile = File(...), db: Session = Depends(get_db), inst: Instructor = Depends(require_instructor)):
    content = csv_file.file.read().decode("utf-8", errors="ignore").splitlines()
    import csv as _csv
    reader = _csv.DictReader(content)
    added = 0
    for row in reader:
        try:
            fn = row.get("first_name","").strip(); ln = row.get("last_name","").strip(); ag = row.get("age_group","").strip()
            if not fn or not ln or ag not in AGE_GROUPS: continue
            code = generate_login_code(6)
            p = Player(first_name=fn, last_name=ln, email=row.get("email") or None, phone=row.get("phone") or None, age_group=ag, login_code=code)
            db.add(p); added += 1
        except Exception:
            continue
    db.commit()
    flash(request, f"Imported {added} players.", "success")
    return RedirectResponse(request.url_for("instructor_clients"), status_code=303)

# --- instructor: player detail ---
@app.get("/instructor/player/{player_id}", response_class=HTMLResponse, name="instructor_player")
def instructor_player(request: Request, player_id: int, db: Session = Depends(get_db), inst: Instructor = Depends(require_instructor)):
    p = db.get(Player, player_id)
    if not p: raise HTTPException(404, "Player not found")
    sessions = db.query(PlayerMetric).filter(PlayerMetric.player_id == p.id).count()
    metrics = db.query(PlayerMetric).filter(PlayerMetric.player_id == p.id).order_by(PlayerMetric.date.asc()).all()
    ev_labels = [m.date.strftime("%b %d") for m in metrics][-20:]
    ev_values = [round(m.exit_velocity or 0, 2) for m in metrics][-20:]
    notes = db.query(Note).filter(Note.player_id == p.id).order_by(Note.created_at.desc()).all()
    drills = db.query(Drill).order_by(Drill.created_at.desc()).all()
    assignments = db.query(PlayerDrill).filter(PlayerDrill.player_id == p.id).order_by(PlayerDrill.assigned_at.desc()).all()
    player_photo = p.photo_path if p.photo_path else "static/img/logo.png"
    return templates.TemplateResponse("instructor_player.html", {
        "request": request, "player": p, "sessions": sessions, "ev_data": {"labels": ev_labels, "values": ev_values},
        "notes": notes, "drills": drills, "assignments": assignments, "player_photo": "/" + player_photo
    })

@app.post("/metrics/{player_id}/update")
def update_metrics(request: Request, player_id: int,
                   exit_velocity: float = Form(...), spin_rate: float = Form(...), launch_angle: float = Form(...),
                   db: Session = Depends(get_db), inst: Instructor = Depends(require_instructor)):
    p = db.get(Player, player_id)
    if not p: raise HTTPException(404, "Player not found")
    m = PlayerMetric(player_id=p.id, exit_velocity=exit_velocity, spin_rate=spin_rate, launch_angle=launch_angle)
    db.add(m); db.commit()
    flash(request, "Metrics saved.", "success")
    return RedirectResponse(request.url_for("instructor_player", player_id=p.id), status_code=303)

@app.post("/notes/{player_id}/add")
def add_note(request: Request, player_id: int, background_tasks: BackgroundTasks, content: str = Form(...), share: Optional[str] = Form(None), text: Optional[str] = Form(None),
             db: Session = Depends(get_db), inst: Instructor = Depends(require_instructor)):
    p = db.get(Player, player_id)
    if not p: raise HTTPException(404, "Player not found")
    n = Note(player_id=p.id, instructor_id=inst.id, content=content.strip(), shared_with_player=bool(share))
    db.add(n); db.commit()

    # optional text via Twilio
    if text and p.phone and os.getenv("TWILIO_ACCOUNT_SID") and os.getenv("TWILIO_AUTH_TOKEN") and os.getenv("TWILIO_FROM_NUMBER"):
        from twilio.rest import Client
        client = Client(os.getenv("TWILIO_ACCOUNT_SID"), os.getenv("TWILIO_AUTH_TOKEN"))
        msg = f"Coach Note from {inst.name}: {content.strip()}"
        background_tasks.add_task(client.messages.create, to=p.phone, from_=os.getenv("TWILIO_FROM_NUMBER"), body=msg)

    flash(request, "Note saved.", "success")
    return RedirectResponse(request.url_for("instructor_player", player_id=p.id), status_code=303)

# --- drills management ---
@app.get("/drills", response_class=HTMLResponse, name="drills")
def drills_page(request: Request, db: Session = Depends(get_db), inst: Instructor = Depends(require_instructor)):
    drills = db.query(Drill).order_by(Drill.created_at.desc()).all()
    my_count = db.query(Star).filter(Star.instructor_id == inst.id).count()
    return templates.TemplateResponse("drills.html", {"request": request, "drills": drills, "my_count": my_count})

@app.post("/drills/add/url")
def add_drill_url(request: Request, title: str = Form(...), video_url: str = Form(...), description: Optional[str] = Form(None),
                  db: Session = Depends(get_db), inst: Instructor = Depends(require_instructor)):
    d = Drill(title=title.strip(), video_url=video_url.strip(), description=(description or "").strip())
    db.add(d); db.commit()
    flash(request, "URL drill added.", "success")
    return RedirectResponse(request.url_for("drills"), status_code=303)

@app.post("/drills/add/file")
def add_drill_file(request: Request, title: str = Form(...), file: UploadFile = File(...), description: Optional[str] = Form(None),
                   db: Session = Depends(get_db), inst: Instructor = Depends(require_instructor)):
    path = save_upload(file, "static/drills")
    d = Drill(title=title.strip(), file_path=path, description=(description or "").strip())
    db.add(d); db.commit()
    flash(request, "File drill uploaded.", "success")
    return RedirectResponse(request.url_for("drills"), status_code=303)

@app.post("/drills/assign/{player_id}")
def assign_drill(request: Request, player_id: int, drill_id: int = Form(...), db: Session = Depends(get_db), inst: Instructor = Depends(require_instructor)):
    p = db.get(Player, player_id); d = db.get(Drill, drill_id)
    if not p or not d: raise HTTPException(404, "Not found")
    if not db.query(PlayerDrill).filter(PlayerDrill.player_id == p.id, PlayerDrill.drill_id == d.id).first():
        db.add(PlayerDrill(player_id=p.id, drill_id=d.id)); db.commit()
    flash(request, "Drill assigned.", "success")
    return RedirectResponse(request.url_for("instructor_player", player_id=p.id), status_code=303)

# --- player dashboard ---
@app.get("/player/dashboard", response_class=HTMLResponse, name="player_dashboard")
def player_dashboard(request: Request, db: Session = Depends(get_db), player: Player = Depends(current_player)):
    if not player:
        return RedirectResponse("/", status_code=303)
    metrics = db.query(PlayerMetric).filter(PlayerMetric.player_id == player.id).order_by(PlayerMetric.date.asc()).all()
    latest = metrics[-1] if metrics else PlayerMetric(exit_velocity=0, spin_rate=0, launch_angle=0, date=datetime.utcnow())
    ev_labels = [m.date.strftime("%b %d") for m in metrics][-20:]
    ev_values = [round(m.exit_velocity or 0, 2) for m in metrics][-20:]
    assignments = db.query(PlayerDrill).filter(PlayerDrill.player_id == player.id).order_by(PlayerDrill.assigned_at.desc()).all()
    notes = db.query(Note).filter(Note.player_id == player.id, Note.shared_with_player == True).order_by(Note.created_at.desc()).all()
    player_photo = player.photo_path if player.photo_path else "static/img/logo.png"
    # my_count is None for base.html
    return templates.TemplateResponse("player_dashboard.html", {
        "request": request, "player": player, "latest": latest, "ev_data": {"labels": ev_labels, "values": ev_values},
        "assignments": assignments, "notes": notes, "player_photo": "/" + player_photo, "my_count": None
    })

# Jinja filter to expose flashes
@templates.environmentfilter
def get_flashed_messages(env, with_categories=False):
    return []

