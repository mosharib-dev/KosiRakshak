import csv
import io
from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fpdf import FPDF
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.constants import ROLE_ADMIN, ROLE_COORDINATOR
from app.database.session import get_db
from app.models import Block, FloodAnalysis, Incident
from app.models.user import User

router = APIRouter(prefix="/api/reports", tags=["reports"])
STAFF = require_roles(ROLE_COORDINATOR, ROLE_ADMIN)
LIMITS = ["Not an official flood warning or forecast.",
          "Community reports cover only places where someone reported; no report does not mean safe.",
          "AI flood areas are model or demo estimates, not verified observations."]


def period(start: date | None = Query(None), end: date | None = Query(None)) -> tuple[date, date]:
    end = end or date.today()
    start = start or end - timedelta(days=90)
    if start > end:
        raise HTTPException(422, "start must be on or before end")
    return start, end


def build(db: Session, start: date, end: date, demo: bool) -> dict:
    # Demo and real records are never mixed in one report.
    rows = db.execute(select(Incident, Block.name).outerjoin(Block, Block.id == Incident.block_id)
                      .where(Incident.is_demo == demo).order_by(Incident.created_at)).all()
    rows = [(i, b or "Unknown") for i, b in rows if start <= (i.incident_date or i.created_at.date()) <= end]
    hours = [(i.resolved_at - i.created_at).total_seconds() / 3600 for i, _ in rows if i.resolved_at]
    reviewed = [i for i, _ in rows if i.status in ("verified", "resolved", "rejected")]
    accepted = [i for i in reviewed if i.status != "rejected"]
    analyses = db.scalars(select(FloodAnalysis).order_by(FloodAnalysis.created_at)).all()
    return {
        "start": start.isoformat(), "end": end.isoformat(), "data_status": "DEMO DATA" if demo else "REPORTED DATA",
        "total": len(rows),
        "by_category": Counter(i.category for i, _ in rows),
        "by_block": Counter(b for _, b in rows),
        "by_month": dict(sorted(Counter((i.incident_date or i.created_at.date()).strftime("%Y-%m") for i, _ in rows).items())),
        "by_status": Counter(i.status for i, _ in rows),
        "verification_rate": round(len(accepted) / len(reviewed), 2) if reviewed else None,
        "avg_resolution_hours": round(sum(hours) / len(hours), 1) if hours else None,
        "verified": [{"reference": i.reference, "title": i.title, "category": i.category, "block": b,
                      "status": i.status} for i, b in rows if i.status in ("verified", "resolved")],
        "analyses": [{"date": a.created_at.date().isoformat(), "mode": a.mode, "model": a.model_version,
                      "area_km2": a.flooded_area_km2} for a in analyses
                     if start <= a.created_at.date() <= end and (a.mode == "demo") == demo],
        "limitations": LIMITS,
    }


def safe_cell(v: str) -> str:
    """Stops spreadsheet formula injection from public text."""
    return "'" + v if v.startswith(("=", "+", "-", "@", "\t", "\r")) else v


def to_pdf(r: dict) -> bytes:
    pdf = FPDF()
    pdf.add_page()

    def line(text: str, size: int = 10, style: str = ""):
        pdf.set_font("Helvetica", style, size)
        # Core fonts are Latin-only; Hindi needs an embedded Unicode font.
        pdf.multi_cell(0, size * 0.55, text.encode("latin-1", "replace").decode("latin-1"),
                       new_x="LMARGIN", new_y="NEXT")

    line(f"KosiRakshak Situation Report ({r['data_status']})", 16, "B")
    line(f"Period: {r['start']} to {r['end']}. Coverage: Supaul pilot region.")
    line("Sources: community incident reports and platform flood analyses.")
    line("Observation summary", 12, "B")
    line(f"Reports: {r['total']}. By category: {dict(r['by_category'])}. By block: {dict(r['by_block'])}.")
    line("AI analyses (estimates)", 12, "B")
    for a in r["analyses"] or []:
        line(f"{a['date']} | {a['mode']} | {a['model'] or 'no model'} | area km2: {a['area_km2']}")
    if not r["analyses"]:
        line("None in this period.")
    line("Verified incidents", 12, "B")
    for i in r["verified"]:
        line(f"{i['reference']} | {i['category']} | {i['block']} | {i['title']}")
    if not r["verified"]:
        line("None in this period.")
    line("Important limitations", 12, "B")
    for x in r["limitations"]:
        line(f"- {x}")
    return bytes(pdf.output())


@router.get("/summary")
def summary(demo: bool = False, p=Depends(period), _: User = Depends(STAFF), db: Session = Depends(get_db)):
    return build(db, *p, demo)


@router.get("/export")
def export(format: str = Query("csv", pattern="^(csv|pdf)$"), demo: bool = False, p=Depends(period),
           _: User = Depends(STAFF), db: Session = Depends(get_db)):
    r = build(db, *p, demo)
    if format == "pdf":
        body, media = to_pdf(r), "application/pdf"
    else:
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["data_status", "reference", "title", "category", "block", "status"])
        for i in r["verified"]:
            w.writerow([r["data_status"], *(safe_cell(v) for v in i.values())])
        body, media = out.getvalue().encode("utf-8-sig"), "text/csv"
    return Response(body, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="kosirakshak-{r["start"]}-{r["end"]}.{format}"'})
