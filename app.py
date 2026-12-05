import json
import os
import re
from datetime import datetime, timedelta
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, jsonify, request, session, redirect, url_for, render_template
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-only-change-this-secret")
database_url = os.getenv("DATABASE_URL", "sqlite:///salonflow.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("COOKIE_SECURE", "false").lower() == "true"

db = SQLAlchemy(app)


def slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").strip().lower()).strip("-")
    return slug or "unidade"


class Company(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(140), nullable=False)
    slug = db.Column(db.String(100), unique=True, nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)
    plan_type = db.Column(db.String(20), default="paid", nullable=False)  # "trial" | "paid"
    trial_days = db.Column(db.Integer, nullable=True)
    trial_expires_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

class Unit(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=False, index=True)
    name = db.Column(db.String(140), nullable=False)
    slug = db.Column(db.String(120), unique=True, nullable=False)
    city = db.Column(db.String(100), default="")
    active = db.Column(db.Boolean, default=True, nullable=False)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=False, index=True)
    unit_id = db.Column(db.Integer, db.ForeignKey("unit.id"), nullable=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(30), default="manager", nullable=False)  # "super_admin" | "manager"
    active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    last_login_at = db.Column(db.DateTime, nullable=True)


class Client(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=False, index=True)
    name = db.Column(db.String(140), nullable=False)
    phone = db.Column(db.String(40), nullable=False)
    email = db.Column(db.String(180), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class Professional(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=False, index=True)
    unit_id = db.Column(db.Integer, db.ForeignKey("unit.id"), nullable=False, index=True)
    name = db.Column(db.String(140), nullable=False)
    specialty = db.Column(db.String(140), default="")
    active = db.Column(db.Boolean, default=True, nullable=False)


class Service(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=False, index=True)
    unit_id = db.Column(db.Integer, db.ForeignKey("unit.id"), nullable=False, index=True)
    name = db.Column(db.String(140), nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False, default=60)
    price_cents = db.Column(db.Integer, nullable=False, default=0)
    active = db.Column(db.Boolean, default=True, nullable=False)


class Appointment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=False, index=True)
    unit_id = db.Column(db.Integer, db.ForeignKey("unit.id"), nullable=False, index=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False, index=True)
    professional_id = db.Column(db.Integer, db.ForeignKey("professional.id"), nullable=False, index=True)
    service_id = db.Column(db.Integer, db.ForeignKey("service.id"), nullable=False)
    start_at = db.Column(db.DateTime, nullable=False, index=True)
    end_at = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(30), nullable=False, default="pending", index=True)
    notes = db.Column(db.String(500), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    client = db.relationship("Client")
    professional = db.relationship("Professional")
    service = db.relationship("Service")


class CompanySetting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), unique=True, nullable=False, index=True)
    business_phone = db.Column(db.String(40), default="")
    open_hour = db.Column(db.String(10), default="08:00")
    close_hour = db.Column(db.String(10), default="20:00")
    slot_minutes = db.Column(db.Integer, default=30)
    share_catalog_across_units = db.Column(db.Boolean, default=False, nullable=False)
    allow_overbooking = db.Column(db.Boolean, default=False, nullable=False)
    plan_name = db.Column(db.String(60), default="Assinatura Base")
    included_units = db.Column(db.Integer, default=2)


def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return db.session.get(User, user_id)


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user or not user.active:
            return jsonify({"error": "Autenticação necessária."}), 401
        return fn(*args, **kwargs)
    return wrapper

SUPER_ADMIN_EMAILS = {
    e.strip().lower()
    for e in os.getenv("SUPER_ADMIN_EMAILS", "").split(",")
    if e.strip()
}


def is_super_admin(user=None):
    u = user or current_user()
    if not u or not u.active:
        return False
    if (u.role or "").lower() == "super_admin":
        return True
    if (u.email or "").strip().lower() in SUPER_ADMIN_EMAILS:
        return True
    return False


def super_admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user or not user.active:
            return jsonify({"error": "Autenticação necessária."}), 401
        if not is_super_admin(user):
            return jsonify({"error": "Acesso restrito ao Super Admin."}), 403
        return fn(*args, **kwargs)
    return wrapper
# === FIM DO BLOCO B ===


def scoped_query(model):
    """Toda consulta administrativa é limitada à empresa da sessão."""
    user = current_user()
    return model.query.filter_by(company_id=user.company_id)

def scoped_query(model):
    """Toda consulta administrativa é limitada à empresa da sessão."""
    user = current_user()
    return model.query.filter_by(company_id=user.company_id)


def get_or_create_settings(company_id):
    settings = CompanySetting.query.filter_by(company_id=company_id).first()
    if not settings:
        settings = CompanySetting(company_id=company_id)
        db.session.add(settings)
        db.session.commit()
    return settings


def parse_local_datetime(value):
    return datetime.fromisoformat(value)


def appointment_dict(a):
    return {
        "id": a.id,
        "unit_id": a.unit_id,
        "client": a.client.name,
        "phone": a.client.phone,
        "service": a.service.name,
        "professional": a.professional.name,
        "start_at": a.start_at.isoformat(timespec="minutes"),
        "end_at": a.end_at.isoformat(timespec="minutes"),
        "status": a.status,
        "price": a.service.price_cents / 100,
    }


def has_conflict(professional_id, start_at, end_at, ignore_id=None):
    q = Appointment.query.filter(
        Appointment.professional_id == professional_id,
        Appointment.status != "cancelled",
        Appointment.start_at < end_at,
        Appointment.end_at > start_at,
    )
    if ignore_id:
        q = q.filter(Appointment.id != ignore_id)
    return q.first() is not None


@app.get("/")
def home():
    if not current_user():
        return redirect(url_for("login_page"))
    return render_template("index.html")


@app.get("/login")
def login_page():
    if current_user():
        return redirect(url_for("home"))
    return render_template("login.html")

@app.get("/cliente.html")
@app.get("/cliente")
@app.get("/agendar")
def public_booking_page():
    return render_template("cliente.html")


@app.get("/api/health")
def health():
    return jsonify({"status": "ok", "service": "SalonFlow API"})


@app.post("/api/login")
def api_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    user = User.query.filter_by(email=email, active=True).first()
    if not user or not check_password_hash(user.password_hash, password):
        return jsonify({"error": "E-mail ou senha inválidos."}), 401

    company = db.session.get(Company, user.company_id)
    if not is_super_admin(user):
        if not company or not company.active:
            return jsonify({"error": "Empresa suspensa ou inativa. Fale com o suporte."}), 403
        if company.plan_type == "trial" and company.trial_expires_at and datetime.utcnow() > company.trial_expires_at:
            return jsonify({"error": "Seu período de teste gratuito expirou. Fale com o administrador para ativar sua assinatura."}), 403

    user.last_login_at = datetime.utcnow()
    db.session.commit()

    session.clear()
    session["user_id"] = user.id
    return jsonify({
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": "super_admin" if is_super_admin(user) else user.role,
        "is_super_admin": is_super_admin(user),
    })


@app.post("/api/logout")
@login_required
def api_logout():
    session.clear()
    return jsonify({"ok": True})


@app.get("/register")
def register_page():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    if not is_super_admin(user):
        return redirect(url_for("home"))
    return redirect(url_for("super_admin_page"))


@app.post("/api/register")
@super_admin_required
def api_register():
    return _create_company_and_admin(request.get_json(silent=True) or {})

@app.get("/super-admin")
def super_admin_page():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    if not is_super_admin(user):
        return redirect(url_for("home"))
    return render_template("super_admin.html")


def _create_company_and_admin(data):
    company_name = (data.get("company_name") or "").strip()
    raw_slug = (data.get("company_slug") or company_name).strip().lower()
    company_slug = slugify(raw_slug)
    unit_name = (data.get("unit_name") or "Unidade Matriz").strip()
    unit_slug = slugify((data.get("unit_slug") or f"{company_slug}-matriz").strip().lower())
    user_name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    plan_mode = (data.get("plan_mode") or "paid").strip().lower()  # "trial_7" | "trial_15" | "paid"

    if not company_name or not company_slug or not user_name or not email or not password:
        return jsonify({"error": "Preencha todos os campos obrigatórios."}), 400

    if Company.query.filter_by(slug=company_slug).first():
        return jsonify({"error": "Este identificador (slug) de empresa já está em uso."}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({"error": "Este e-mail já está cadastrado no sistema."}), 400

    now_utc = datetime.utcnow()
    plan_type = "paid"
    trial_days = None
    trial_expires_at = None
    plan_label = "Assinatura Base"

    if plan_mode in ("trial_7", "7", "7d"):
        plan_type = "trial"
        trial_days = 7
        trial_expires_at = now_utc + timedelta(days=7)
        plan_label = "Teste Grátis (7 dias)"
    elif plan_mode in ("trial_15", "15", "15d"):
        plan_type = "trial"
        trial_days = 15
        trial_expires_at = now_utc + timedelta(days=15)
        plan_label = "Teste Grátis (15 dias)"

    try:
        company = Company(
            name=company_name,
            slug=company_slug,
            active=True,
            plan_type=plan_type,
            trial_days=trial_days,
            trial_expires_at=trial_expires_at,
        )
        db.session.add(company)
        db.session.flush()

        unit = Unit(
            company_id=company.id,
            name=unit_name,
            slug=unit_slug,
            city=(data.get("city") or "").strip(),
            active=True,
        )
        db.session.add(unit)
        db.session.flush()

        user = User(
            company_id=company.id,
            unit_id=unit.id,
            name=user_name,
            email=email,
            password_hash=generate_password_hash(password),
            role="manager",
            active=True,
        )
        db.session.add(user)
        db.session.add(CompanySetting(company_id=company.id, plan_name=plan_label))
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Empresa e conta criadas com sucesso!",
            "company": {
                "id": company.id,
                "name": company.name,
                "slug": company.slug,
                "plan_type": company.plan_type,
                "trial_expires_at": company.trial_expires_at.isoformat() if company.trial_expires_at else None,
            },
        }), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": f"Erro interno ao registrar: {str(e)}"}), 500


@app.get("/api/super-admin/overview")
@super_admin_required
def api_super_admin_overview():
    now_utc = datetime.utcnow()
    companies = Company.query.order_by(Company.id.desc()).all()
    rows = []
    trial_count = 0
    paid_count = 0
    expired_or_inactive_count = 0

    for c in companies:
        manager = User.query.filter_by(company_id=c.id).order_by(User.id.asc()).first()
        is_expired = bool(c.plan_type == "trial" and c.trial_expires_at and now_utc > c.trial_expires_at)
        days_left = None
        if c.plan_type == "trial" and c.trial_expires_at:
            days_left = max(0, int((c.trial_expires_at - now_utc).total_seconds() // 86400))

        if not c.active or is_expired:
            status_label = "Suspensa" if not c.active else "Trial expirado"
            expired_or_inactive_count += 1
        elif c.plan_type == "trial":
            status_label = f"Trial ({days_left}d restantes)"
            trial_count += 1
        else:
            status_label = "Assinatura ativa"
            paid_count += 1

        rows.append({
            "id": c.id,
            "name": c.name,
            "slug": c.slug,
            "active": c.active,
            "plan_type": c.plan_type,
            "trial_days": c.trial_days,
            "trial_expires_at": c.trial_expires_at.strftime("%d/%m/%Y %H:%M") if c.trial_expires_at else "—",
            "status_label": status_label,
            "is_expired": is_expired,
            "manager_name": manager.name if manager else "—",
            "manager_email": manager.email if manager else "—",
            "last_login_at": manager.last_login_at.strftime("%d/%m/%Y %H:%M") if (manager and manager.last_login_at) else "Nunca acessou",
        })

    return jsonify({
        "summary": {
            "total_companies": len(companies),
            "trial_count": trial_count,
            "paid_count": paid_count,
            "expired_or_inactive_count": expired_or_inactive_count,
        },
        "companies": rows,
    })


@app.post("/api/super-admin/companies")
@super_admin_required
def api_super_admin_create_company():
    return _create_company_and_admin(request.get_json(silent=True) or {})


@app.patch("/api/super-admin/companies/<int:company_id>")
@super_admin_required
def api_super_admin_update_company(company_id):
    company = db.session.get(Company, company_id)
    if not company:
        return jsonify({"error": "Empresa não encontrada."}), 404

    data = request.get_json(silent=True) or {}
    action = (data.get("action") or "").strip().lower()
    now_utc = datetime.utcnow()
    settings = get_or_create_settings(company.id)

    if action == "activate_paid":
        company.active = True
        company.plan_type = "paid"
        company.trial_days = None
        company.trial_expires_at = None
        settings.plan_name = "Assinatura Ativa"
    elif action == "extend_7":
        base = company.trial_expires_at if (company.trial_expires_at and company.trial_expires_at > now_utc) else now_utc
        company.active = True
        company.plan_type = "trial"
        company.trial_days = 7
        company.trial_expires_at = base + timedelta(days=7)
        settings.plan_name = "Teste Grátis (7 dias)"
    elif action == "extend_15":
        base = company.trial_expires_at if (company.trial_expires_at and company.trial_expires_at > now_utc) else now_utc
        company.active = True
        company.plan_type = "trial"
        company.trial_days = 15
        company.trial_expires_at = base + timedelta(days=15)
        settings.plan_name = "Teste Grátis (15 dias)"
    elif action == "toggle_active":
        company.active = not company.active
    else:
        return jsonify({"error": "Ação inválida."}), 400

    db.session.commit()
    return jsonify({"ok": True})

@app.get("/api/me")
@login_required
def api_me():
    user = current_user()
    return jsonify({
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "unit_id": user.unit_id,
        "is_super_admin": is_super_admin(user),
    })

@app.get("/api/dashboard")
@login_required
def api_dashboard():
    user = current_user()
    company = db.session.get(Company, user.company_id)
    current_unit = db.session.get(Unit, user.unit_id) if user.unit_id else None
    if not current_unit:
        current_unit = scoped_query(Unit).filter_by(active=True).order_by(Unit.id.asc()).first()

    now = datetime.now()
    today = now.date()
    start = datetime.combine(today, datetime.min.time())
    end = start + timedelta(days=1)

    q = scoped_query(Appointment).filter(Appointment.start_at >= start, Appointment.start_at < end)
    if current_unit:
        q = q.filter_by(unit_id=current_unit.id)
    appointments = q.order_by(Appointment.start_at.asc()).all()

    non_cancelled = [a for a in appointments if a.status != "cancelled"]

    # Em atendimento / profissionais ocupados:
    # conta status 'in_progress' OU agendamentos dentro da janela de horário ativa (start_at <= now < end_at)
    in_progress_list = []
    occupied_pro_ids = set()
    for a in non_cancelled:
        if a.status == "completed":
            continue
        duration_mins = (a.service.duration_minutes if a.service and a.service.duration_minutes else 30)
        end_at = a.start_at + timedelta(minutes=duration_mins)
        is_active_now = (a.status == "in_progress") or (a.start_at <= now < end_at)
        if is_active_now:
            in_progress_list.append(a)
            if a.professional_id:
                occupied_pro_ids.add(a.professional_id)

    active_count = len(in_progress_list)
    occupied_pros = len(occupied_pro_ids)

    # Confirmações pendentes:
    # 1) Hoje com antecedência >= 5h (ainda não iniciados/finalizados/cancelados)
    # 2) Dias seguintes (futuros, não finalizados/cancelados)
    five_hours_ahead = now + timedelta(hours=5)
    ignored_statuses = {"completed", "in_progress", "cancelled"}

    today_pending_5h = sum(
        1 for a in appointments
        if a.status not in ignored_statuses and a.start_at >= five_hours_ahead
    )

    future_q = scoped_query(Appointment).filter(
        Appointment.start_at >= end,
        Appointment.status.notin_(list(ignored_statuses)),
    )
    if current_unit:
        future_q = future_q.filter_by(unit_id=current_unit.id)
    future_pending_count = future_q.count()

    pending_count = today_pending_5h + future_pending_count

    revenue_completed = sum(a.service.price_cents for a in appointments if a.status == "completed") / 100
    revenue_forecast = sum(a.service.price_cents for a in non_cancelled) / 100
    appointments_today_count = len(non_cancelled)

    # Mesmo dia da semana passada (7 dias atrás) para comparação real
    last_week_start = start - timedelta(days=7)
    last_week_end = last_week_start + timedelta(days=1)
    lw_q = scoped_query(Appointment).filter(
        Appointment.start_at >= last_week_start,
        Appointment.start_at < last_week_end,
        Appointment.status != "cancelled",
    )
    if current_unit:
        lw_q = lw_q.filter_by(unit_id=current_unit.id)
    lw_appointments = lw_q.all()
    lw_count = len(lw_appointments)
    lw_revenue = sum(a.service.price_cents for a in lw_appointments) / 100

    def calc_delta(curr_val, prev_val):
        if prev_val <= 0:
            if curr_val > 0:
                return {"percent": None, "direction": "new", "label": "Novo vs. semana passada"}
            return {"percent": 0, "direction": "flat", "label": "0% vs. semana passada"}
        diff_pct = round(((curr_val - prev_val) / prev_val) * 100, 1)
        if diff_pct == int(diff_pct):
            diff_pct = int(diff_pct)
        if diff_pct > 0:
            direction = "up"
            arrow = "↗"
            sign = "+"
        elif diff_pct < 0:
            direction = "down"
            arrow = "↘"
            sign = ""
        else:
            direction = "flat"
            arrow = "→"
            sign = ""
        return {
            "percent": diff_pct,
            "direction": direction,
            "label": f"{arrow} {sign}{str(diff_pct).replace('.', ',')}% vs. semana passada",
        }

    appointments_delta = calc_delta(appointments_today_count, lw_count)
    revenue_delta = calc_delta(revenue_forecast, lw_revenue)

    # Série dos últimos 7 dias (hoje - 6 dias até hoje) para os mini gráficos
    series_start = start - timedelta(days=6)
    series_q = scoped_query(Appointment).filter(
        Appointment.start_at >= series_start,
        Appointment.start_at < end,
        Appointment.status != "cancelled",
    )
    if current_unit:
        series_q = series_q.filter_by(unit_id=current_unit.id)
    series_appointments = series_q.all()

    counts_by_day = { (today - timedelta(days=offset)): 0 for offset in range(6, -1, -1) }
    revenue_by_day = { (today - timedelta(days=offset)): 0.0 for offset in range(6, -1, -1) }
    for a in series_appointments:
        d_key = a.start_at.date()
        if d_key in counts_by_day:
            counts_by_day[d_key] += 1
            revenue_by_day[d_key] += (a.service.price_cents or 0) / 100

    ordered_days = sorted(counts_by_day.keys())
    appointments_series = [counts_by_day[d] for d in ordered_days]
    revenue_series = [round(revenue_by_day[d], 2) for d in ordered_days]

    pro_q = scoped_query(Professional).filter_by(active=True)
    if current_unit:
        pro_q = pro_q.filter_by(unit_id=current_unit.id)
    total_pros = pro_q.count()
    capacity_percent = min(100, int(round((occupied_pros / total_pros) * 100))) if total_pros > 0 else 0

    seven_days_ago = start - timedelta(days=7)
    recent_q = scoped_query(Appointment).filter(
        Appointment.start_at >= seven_days_ago,
        Appointment.status != "cancelled",
    )
    if current_unit:
        recent_q = recent_q.filter_by(unit_id=current_unit.id)
    recent_appointments = recent_q.all()

    service_counts = {}
    for a in recent_appointments:
        s_name = a.service.name if a.service else "Serviço"
        service_counts[s_name] = service_counts.get(s_name, 0) + 1

    total_recent = sum(service_counts.values())
    top_services = []
    if total_recent > 0:
        ranked = sorted(service_counts.items(), key=lambda x: x[1], reverse=True)[:4]
        for s_name, count in ranked:
            pct = int(round((count / total_recent) * 100))
            top_services.append({"name": s_name, "count": count, "percent": pct})

    return jsonify({
        "appointments_today": appointments_today_count,
        "appointments_delta": appointments_delta,
        "appointments_series": appointments_series,
        "in_progress": active_count,
        "occupied_professionals": occupied_pros,
        "occupied_professional_ids": list(occupied_pro_ids),
        "total_professionals": total_pros,
        "capacity_percent": capacity_percent,
        "pending": pending_count,
        "pending_today_5h": today_pending_5h,
        "pending_future": future_pending_count,
        "revenue_completed": revenue_completed,
        "revenue_forecast": revenue_forecast,
        "revenue_delta": revenue_delta,
        "revenue_series": revenue_series,
        "appointments": [appointment_dict(a) for a in appointments],
        "top_services": top_services,
        "company": company.name if company else "",
        "unit": current_unit.name if current_unit else "Unidade Matriz",
        "unit_id": current_unit.id if current_unit else user.unit_id,
    })

@app.get("/api/professionals")
@login_required
def api_professionals():
    user = current_user()
    settings = get_or_create_settings(user.company_id)
    q = scoped_query(Professional).filter_by(active=True)
    unit_id = request.args.get("unit_id", type=int) or user.unit_id
    if unit_id and not settings.share_catalog_across_units:
        q = q.filter_by(unit_id=unit_id)
    pros = q.all()
    return jsonify([{
        "id": p.id,
        "unit_id": p.unit_id,
        "name": p.name,
        "specialty": p.specialty,
        "active": p.active
    } for p in pros])


@app.get("/api/appointments")
@login_required
def api_appointments():
    user = current_user()
    q = scoped_query(Appointment)
    unit_id = request.args.get("unit_id", type=int) or user.unit_id
    if unit_id:
        q = q.filter_by(unit_id=unit_id)
    date_value = request.args.get("date")
    if date_value:
        day = datetime.fromisoformat(date_value).date()
        start = datetime.combine(day, datetime.min.time())
        q = q.filter(Appointment.start_at >= start, Appointment.start_at < start + timedelta(days=1))
    return jsonify([appointment_dict(a) for a in q.order_by(Appointment.start_at.asc()).all()])


@app.post("/api/appointments")
@login_required
def api_create_appointment():
    user = current_user()
    settings = get_or_create_settings(user.company_id)
    data = request.get_json(silent=True) or {}
    required = ["client_name", "phone", "service_id", "professional_id", "start_at"]
    if any(not data.get(k) for k in required):
        return jsonify({"error": "Preencha cliente, telefone, serviço, profissional e horário."}), 400

    service = scoped_query(Service).filter_by(id=data["service_id"], active=True).first()
    professional = scoped_query(Professional).filter_by(id=data["professional_id"], active=True).first()
    if not service or not professional:
        return jsonify({"error": "Serviço ou profissional não encontrado nesta empresa."}), 404

    unit_id = data.get("unit_id") or user.unit_id or service.unit_id

    start_at = parse_local_datetime(data["start_at"])
    end_at = start_at + timedelta(minutes=service.duration_minutes)
    if not settings.allow_overbooking and has_conflict(professional.id, start_at, end_at):
        return jsonify({"error": "Este profissional já possui um atendimento nesse intervalo."}), 409

    client = Client.query.filter_by(company_id=user.company_id, phone=data["phone"]).first()
    if not client:
        client = Client(company_id=user.company_id, name=data["client_name"], phone=data["phone"])
        db.session.add(client)
        db.session.flush()

    appointment = Appointment(
        company_id=user.company_id,
        unit_id=unit_id,
        client_id=client.id,
        professional_id=professional.id,
        service_id=service.id,
        start_at=start_at,
        end_at=end_at,
        status="confirmed",
        notes=data.get("notes", "")
    )
    db.session.add(appointment)
    db.session.commit()
    return jsonify(appointment_dict(appointment)), 201


@app.patch("/api/appointments/<int:appointment_id>")
@login_required
def api_update_appointment(appointment_id):
    user = current_user()
    settings = get_or_create_settings(user.company_id)
    appointment = scoped_query(Appointment).filter_by(id=appointment_id).first()
    if not appointment:
        return jsonify({"error": "Agendamento não encontrado."}), 404
    data = request.get_json(silent=True) or {}
    new_status = data.get("status")
    allowed = {"requested", "pending", "confirmed", "arrived", "in_progress", "waiting", "completed", "cancelled"}
    if new_status:
        if new_status not in allowed:
            return jsonify({"error": "Status inválido."}), 400
        appointment.status = new_status
    if data.get("start_at"):
        start_at = parse_local_datetime(data["start_at"])
        end_at = start_at + timedelta(minutes=appointment.service.duration_minutes)
        if not settings.allow_overbooking and has_conflict(appointment.professional_id, start_at, end_at, ignore_id=appointment.id):
            return jsonify({"error": "O novo horário conflita com outro atendimento."}), 409
        appointment.start_at, appointment.end_at = start_at, end_at
    db.session.commit()
    return jsonify(appointment_dict(appointment))


@app.get("/api/services")
@login_required
def api_get_services():
    user = current_user()
    settings = get_or_create_settings(user.company_id)
    q = scoped_query(Service).filter_by(active=True)
    unit_id = request.args.get("unit_id", type=int) or user.unit_id
    if unit_id and not settings.share_catalog_across_units:
        q = q.filter_by(unit_id=unit_id)
    return jsonify([{
        "id": s.id,
        "unit_id": s.unit_id,
        "name": s.name,
        "duration_minutes": s.duration_minutes,
        "price": s.price_cents / 100
    } for s in q.all()])


@app.post("/api/services")
@login_required
def api_create_service():
    user = current_user()
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    duration = int(data.get("duration_minutes", 60))
    price = int(float(data.get("price", 0)) * 100)
    if not name:
        return jsonify({"error": "Nome do serviço é obrigatório."}), 400
    service = Service(
        company_id=user.company_id,
        unit_id=user.unit_id,
        name=name,
        duration_minutes=duration,
        price_cents=price,
        active=True
    )
    db.session.add(service)
    db.session.commit()
    return jsonify({"id": service.id, "name": service.name}), 201

@app.delete("/api/services/<int:service_id>")
@login_required
def api_delete_service(service_id):
    service = scoped_query(Service).filter_by(id=service_id).first()
    if not service:
        return jsonify({"error": "Serviço não encontrado."}), 404

    has_appointments = scoped_query(Appointment).filter_by(service_id=service.id).first() is not None
    if has_appointments:
        service.active = False
        db.session.commit()
        return jsonify({"ok": True, "archived": True, "message": "Serviço arquivado para preservar histórico de agendamentos."})

    db.session.delete(service)
    db.session.commit()
    return jsonify({"ok": True, "deleted": True})


@app.delete("/api/professionals/<int:professional_id>")
@login_required
def api_delete_professional(professional_id):
    pro = scoped_query(Professional).filter_by(id=professional_id).first()
    if not pro:
        return jsonify({"error": "Profissional não encontrado."}), 404

    has_appointments = scoped_query(Appointment).filter_by(professional_id=pro.id).first() is not None
    if has_appointments:
        pro.active = False
        db.session.commit()
        return jsonify({"ok": True, "archived": True, "message": "Profissional inativado para preservar histórico de atendimentos."})

    db.session.delete(pro)
    db.session.commit()
    return jsonify({"ok": True, "deleted": True})

@app.get("/api/clients")
@login_required
def api_get_clients():
    return jsonify([{
        "id": c.id,
        "name": c.name,
        "phone": c.phone,
        "email": c.email
    } for c in scoped_query(Client).order_by(Client.name.asc()).all()])


@app.post("/api/clients")
@login_required
def api_create_client():
    user = current_user()
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    email = (data.get("email") or "").strip().lower()

    if not name or not phone:
        return jsonify({"error": "Nome e telefone são obrigatórios para contato."}), 400

    existing = Client.query.filter_by(company_id=user.company_id, phone=phone).first()
    if existing:
        return jsonify({"error": "Já existe um cliente cadastrado com este telefone."}), 400

    client = Client(company_id=user.company_id, name=name, phone=phone, email=email)
    db.session.add(client)
    db.session.commit()
    return jsonify({"id": client.id, "name": client.name, "phone": client.phone}), 201


@app.get("/api/admin/catalog")
@login_required
def api_admin_catalog():
    user = current_user()
    settings = get_or_create_settings(user.company_id)
    s_q = Service.query.filter_by(company_id=user.company_id, active=True)
    p_q = Professional.query.filter_by(company_id=user.company_id, active=True)
    if user.unit_id and not settings.share_catalog_across_units:
        s_q = s_q.filter_by(unit_id=user.unit_id)
        p_q = p_q.filter_by(unit_id=user.unit_id)
    services = s_q.all()
    professionals = p_q.all()
    return jsonify({
        "services": [{"id": s.id, "name": s.name, "duration_minutes": s.duration_minutes, "price": s.price_cents / 100} for s in services],
        "professionals": [{"id": p.id, "name": p.name, "specialty": p.specialty} for p in professionals]
    })


@app.post("/api/professionals")
@login_required
def api_create_professional():
    user = current_user()
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    specialty = (data.get("specialty") or "").strip()
    if not name:
        return jsonify({"error": "Nome do profissional é obrigatório."}), 400
    prof = Professional(
        company_id=user.company_id,
        unit_id=user.unit_id,
        name=name,
        specialty=specialty,
        active=True
    )
    db.session.add(prof)
    db.session.commit()
    return jsonify({"id": prof.id, "name": prof.name}), 201


@app.get("/api/units")
@login_required
def api_get_units():
    user = current_user()
    units = scoped_query(Unit).filter_by(active=True).order_by(Unit.id.asc()).all()
    return jsonify([{
        "id": u.id,
        "name": u.name,
        "slug": u.slug,
        "city": u.city,
        "active": u.active,
        "is_current": (user.unit_id == u.id),
    } for u in units])


@app.post("/api/units")
@login_required
def api_create_unit():
    user = current_user()
    settings = get_or_create_settings(user.company_id)
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    city = (data.get("city") or "").strip()
    raw_slug = (data.get("slug") or "").strip().lower()

    if not name:
        return jsonify({"error": "Nome da unidade é obrigatório."}), 400

    # Plano base inclui 2 unidades (1 Matriz + 1 Filial). A partir da 3ª exige liberação/pagamento.
    included_units = max(2, int(settings.included_units or 2))
    active_units = scoped_query(Unit).filter_by(active=True).count()
    if active_units >= included_units:
        return jsonify({
            "error": (
                f"Limite do plano atingido: sua assinatura inclui até {included_units} unidades "
                f"(1 Matriz + 1 Filial). Para liberar uma 2ª filial (3ª unidade), contrate um pacote adicional."
            ),
            "upgrade_required": True,
            "included_units": included_units,
            "active_units": active_units,
        }), 402

    base_slug = slugify(raw_slug or f"{user.company_id}-{name}")
    slug = base_slug
    counter = 1
    while Unit.query.filter_by(slug=slug).first():
        counter += 1
        slug = f"{base_slug}-{counter}"

    unit = Unit(company_id=user.company_id, name=name, slug=slug, city=city, active=True)
    db.session.add(unit)
    db.session.flush()

    if not user.unit_id:
        user.unit_id = unit.id

    db.session.commit()
    return jsonify({
        "id": unit.id,
        "name": unit.name,
        "slug": unit.slug,
        "city": unit.city,
        "is_current": (user.unit_id == unit.id),
    }), 201


@app.patch("/api/units/<int:unit_id>/select")
@login_required
def api_select_unit(unit_id):
    user = current_user()
    unit = scoped_query(Unit).filter_by(id=unit_id, active=True).first()
    if not unit:
        return jsonify({"error": "Unidade não encontrada nesta empresa."}), 404
    user.unit_id = unit.id
    db.session.commit()
    return jsonify({"id": unit.id, "name": unit.name, "unit": unit.name})

@app.get("/api/settings")
@login_required
def api_get_settings():
    user = current_user()
    company = db.session.get(Company, user.company_id)
    settings = get_or_create_settings(user.company_id)
    included_units = max(2, int(settings.included_units or 2))
    total_units = scoped_query(Unit).filter_by(active=True).count()
    return jsonify({
        "company": {
            "id": company.id,
            "name": company.name,
            "slug": company.slug,
        },
        "preferences": {
            "business_phone": settings.business_phone,
            "open_hour": settings.open_hour,
            "close_hour": settings.close_hour,
            "slot_minutes": settings.slot_minutes,
            "share_catalog_across_units": settings.share_catalog_across_units,
            "allow_overbooking": settings.allow_overbooking,
        },
        "subscription": {
            "plan_name": settings.plan_name,
            "included_units": included_units,
            "active_units": total_units,
            "extra_units": max(0, total_units - included_units),
        },
        "user": {
            "name": user.name,
            "email": user.email,
            "role": user.role,
        }
    })

@app.patch("/api/settings")
@login_required
def api_update_settings():
    user = current_user()
    company = db.session.get(Company, user.company_id)
    settings = get_or_create_settings(user.company_id)
    data = request.get_json(silent=True) or {}

    if "company_name" in data:
        new_company_name = (data.get("company_name") or "").strip()
        if not new_company_name:
            return jsonify({"error": "O nome da empresa não pode ficar vazio."}), 400
        company.name = new_company_name

    if "business_phone" in data:
        settings.business_phone = (data.get("business_phone") or "").strip()
    if "open_hour" in data:
        settings.open_hour = (data.get("open_hour") or "08:00").strip()
    if "close_hour" in data:
        settings.close_hour = (data.get("close_hour") or "20:00").strip()
    if "slot_minutes" in data:
        settings.slot_minutes = max(10, int(data.get("slot_minutes") or 30))
    if "share_catalog_across_units" in data:
        settings.share_catalog_across_units = bool(data.get("share_catalog_across_units"))
    if "allow_overbooking" in data:
        settings.allow_overbooking = bool(data.get("allow_overbooking"))

    if "user_name" in data:
        new_user_name = (data.get("user_name") or "").strip()
        if new_user_name:
            user.name = new_user_name

    new_password = (data.get("new_password") or "").strip()
    if new_password:
        if len(new_password) < 6:
            return jsonify({"error": "A nova senha deve ter pelo menos 6 caracteres."}), 400
        user.password_hash = generate_password_hash(new_password)

    db.session.commit()
    return jsonify({
        "ok": True,
        "company_name": company.name,
        "user_name": user.name,
    })

@app.get("/api/public/busy-slots")
def api_public_busy_slots():
    unit_slug = request.args.get("unit", "").strip()
    date_str = request.args.get("date", "").strip()
    professional_id = request.args.get("professional_id", type=int)

    if not date_str:
        return jsonify({"error": "Parâmetro date é obrigatório."}), 400

    if unit_slug:
        unit = Unit.query.filter_by(slug=unit_slug, active=True).first()
    else:
        unit = (
            Unit.query.filter_by(slug="studio-lumiere-centro", active=True).first()
            or Unit.query.filter_by(active=True).order_by(Unit.id.asc()).first()
        )
    if not unit:
        return jsonify({"error": "Unidade não encontrada."}), 404

    day_start = datetime.strptime(f"{date_str} 00:00:00", "%Y-%m-%d %H:%M:%S")
    day_end = day_start + timedelta(days=1)

    query = Appointment.query.filter(
        Appointment.company_id == unit.company_id,
        Appointment.unit_id == unit.id,
        Appointment.start_at >= day_start,
        Appointment.start_at < day_end,
        Appointment.status != "cancelled",
    )
    if professional_id:
        query = query.filter(Appointment.professional_id == professional_id)

    busy = []
    for appt in query.all():
        start_dt = appt.start_at
        end_dt = appt.end_at or (start_dt + timedelta(minutes=30))
        busy.append({
            "start": start_dt.strftime("%H:%M"),
            "end": end_dt.strftime("%H:%M"),
            "start_minutes": start_dt.hour * 60 + start_dt.minute,
            "end_minutes": end_dt.hour * 60 + end_dt.minute,
            "professional_id": appt.professional_id,
        })

    return jsonify({"date": date_str, "busy_slots": busy})

@app.get("/api/public/catalog")
def api_public_catalog():
    unit_slug = request.args.get("unit", "").strip()
    if unit_slug:
        unit = Unit.query.filter_by(slug=unit_slug, active=True).first()
    else:
        unit = Unit.query.filter_by(slug="studio-lumiere-centro", active=True).first() or Unit.query.filter_by(active=True).order_by(Unit.id.asc()).first()
    if not unit:
        return jsonify({"error": "Unidade não encontrada."}), 404
    company = db.session.get(Company, unit.company_id)
    services = Service.query.filter_by(company_id=unit.company_id, unit_id=unit.id, active=True).all()
    professionals = Professional.query.filter_by(company_id=unit.company_id, unit_id=unit.id, active=True).all()
    return jsonify({
        "company_name": company.name if company else "",
        "unit_name": unit.name,
        "unit_slug": unit.slug,
        "unit": {"name": unit.name, "slug": unit.slug},
        "services": [{"id": s.id, "name": s.name, "duration_minutes": s.duration_minutes,
                      "price": s.price_cents / 100} for s in services],
        "professionals": [{"id": p.id, "name": p.name, "specialty": p.specialty} for p in professionals],
    })

@app.post("/api/public/bookings")
def api_public_booking():
    data = request.get_json(silent=True) or {}
    required = ["unit_slug", "client_name", "phone", "service_id", "start_at"]
    if any(not str(data.get(k) or "").strip() for k in required):
        return jsonify({"error": "Preencha os dados obrigatórios do agendamento."}), 400

    unit = Unit.query.filter_by(slug=data["unit_slug"], active=True).first()
    if not unit:
        return jsonify({"error": "Unidade não encontrada."}), 404

    service = Service.query.filter_by(
        id=data["service_id"], company_id=unit.company_id,
        unit_id=unit.id, active=True
    ).first()
    if not service:
        return jsonify({"error": "Serviço indisponível nesta unidade."}), 404

    professional_id = data.get("professional_id")
    if professional_id:
        professional = Professional.query.filter_by(
            id=professional_id, company_id=unit.company_id,
            unit_id=unit.id, active=True
        ).first()
    else:
        professional = Professional.query.filter_by(
            company_id=unit.company_id, unit_id=unit.id,
            active=True
        ).first()
    if not professional:
        return jsonify({"error": "Não há profissional disponível para este serviço."}), 409

    start_at = parse_local_datetime(data["start_at"])
    end_at = start_at + timedelta(minutes=service.duration_minutes)
    if has_conflict(professional.id, start_at, end_at):
        return jsonify({"error": "Este horário acabou de ficar indisponível. Escolha outro."}), 409

    client_name = str(data["client_name"]).strip()
    phone_raw = str(data["phone"]).strip()
    phone_digits = "".join(ch for ch in phone_raw if ch.isdigit()) or phone_raw
    email = str(data.get("email") or "").strip().lower() or None

    # Procura cliente pelo telefone (ou dígitos) E mesmo nome (case-insensitive)
    existing_clients = Client.query.filter_by(company_id=unit.company_id).all()
    client = next(
        (
            c for c in existing_clients
            if ("".join(ch for ch in (c.phone or "") if ch.isdigit()) == phone_digits)
            and (c.name or "").strip().lower() == client_name.lower()
        ),
        None
    )

    if not client:
        client = Client(
            company_id=unit.company_id,
            name=client_name,
            phone=phone_raw,
            email=email
        )
        db.session.add(client)
        db.session.flush()
    else:
        if email and not client.email:
            client.email = email
        if phone_raw and not client.phone:
            client.phone = phone_raw

    appointment = Appointment(
        company_id=unit.company_id,
        unit_id=unit.id,
        client_id=client.id,
        professional_id=professional.id,
        service_id=service.id,
        start_at=start_at,
        end_at=end_at,
        status="requested"
    )
    db.session.add(appointment)
    db.session.commit()

    return jsonify({
        "message": "Solicitação de agendamento recebida.",
        "appointment": appointment_dict(appointment),
        "confirmation_status": "requested"
    }), 201

def seed_demo():
    if Company.query.filter_by(slug="studio-lumiere").first():
        return
    company = Company(name="Studio Lumière", slug="studio-lumiere")
    db.session.add(company)
    db.session.flush()
    unit = Unit(company_id=company.id, name="Unidade Centro", slug="studio-lumiere-centro", city="Uberlândia")
    db.session.add(unit)
    db.session.flush()
    admin = User(company_id=company.id, unit_id=unit.id, name="Mariana Costa",
                 email="admin@salonflow.test",
                 password_hash=generate_password_hash("SalonFlow@2026"), role="manager")
    db.session.add(admin)
    db.session.add(CompanySetting(company_id=company.id))
    pros = [
        Professional(company_id=company.id, unit_id=unit.id, name="Camila Rocha", specialty="Especialista em cor"),
        Professional(company_id=company.id, unit_id=unit.id, name="Pedro Alves", specialty="Barbeiro"),
        Professional(company_id=company.id, unit_id=unit.id, name="Júlia Mendes", specialty="Cabeleireira"),
        Professional(company_id=company.id, unit_id=unit.id, name="Lucas Freitas", specialty="Assistente"),
    ]
    db.session.add_all(pros)
    services = [
        Service(company_id=company.id, unit_id=unit.id, name="Corte feminino", duration_minutes=45, price_cents=9500),
        Service(company_id=company.id, unit_id=unit.id, name="Escova", duration_minutes=40, price_cents=7500),
        Service(company_id=company.id, unit_id=unit.id, name="Coloração", duration_minutes=120, price_cents=28000),
        Service(company_id=company.id, unit_id=unit.id, name="Hidratação", duration_minutes=50, price_cents=13000),
        Service(company_id=company.id, unit_id=unit.id, name="Barba + cabelo", duration_minutes=60, price_cents=11000),
    ]
    db.session.add_all(services)
    db.session.flush()
    sample_clients = [
        ("Ana Ferreira", "34999990001"), ("João Lima", "34999990002"),
        ("Beatriz Martins", "34999990003"), ("Carolina Ribeiro", "34999990004"),
        ("Fernanda Costa", "34999990005"), ("Rafael Moreira", "34999990006"),
    ]
    clients = []
    for name, phone in sample_clients:
        c = Client(company_id=company.id, name=name, phone=phone)
        db.session.add(c)
        clients.append(c)
    db.session.flush()
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    sample = [
        (0, 0, 0, 9, 30, "in_progress"),
        (1, 4, 1, 10, 0, "confirmed"),
        (2, 2, 0, 10, 30, "pending"),
        (3, 1, 2, 11, 0, "confirmed"),
        (4, 3, 2, 8, 30, "completed"),
    ]
    for client_idx, service_idx, pro_idx, hour, minute, status in sample:
        start = today.replace(hour=hour, minute=minute)
        service = services[service_idx]
        db.session.add(Appointment(company_id=company.id, unit_id=unit.id,
            client_id=clients[client_idx].id, professional_id=pros[pro_idx].id,
            service_id=service.id, start_at=start,
            end_at=start + timedelta(minutes=service.duration_minutes), status=status))
    db.session.commit()


with app.app_context():
    db.create_all()
    # seed_demo()


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "false").lower() == "true", port=int(os.getenv("PORT", 5000)))