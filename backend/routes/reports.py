# routes/reports.py
import csv
import io
import textwrap
from collections import defaultdict
from datetime import datetime, time

from flask import Response, jsonify, request
from sqlalchemy import func

from ..models.alert import Alert
from ..models.incident import Incident
from ..models.prediction import Prediction
from ..models.resource import Resource
from ..models.shelter import Shelter
from ..models.user import User, db
from .auth import login_required
from .shelters import RESPONDER_TYPES, SHELTER_TYPES


SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _parse_date_param(value, end_of_day=False):
    if not value:
        return None
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None
    return datetime.combine(parsed, time.max if end_of_day else time.min)


def _report_filters():
    return {
        "start_date": _parse_date_param(request.args.get("start_date")),
        "end_date": _parse_date_param(request.args.get("end_date"), end_of_day=True),
        "severity": (request.args.get("severity") or "").strip().lower(),
        "incident_type": (request.args.get("incident_type") or "").strip().lower(),
        "state": (request.args.get("state") or "").strip().lower(),
        "shelter_type": (request.args.get("shelter_type") or "").strip().lower(),
        "search": (request.args.get("search") or "").strip().lower(),
    }


def _apply_incident_filters(query, filters):
    if filters["start_date"]:
        query = query.filter(Incident.reported_at >= filters["start_date"])
    if filters["end_date"]:
        query = query.filter(Incident.reported_at <= filters["end_date"])
    if filters["severity"]:
        query = query.filter(func.lower(Incident.severity) == filters["severity"])
    if filters["incident_type"]:
        query = query.filter(func.lower(Incident.incident_type) == filters["incident_type"])
    if filters["search"]:
        like = f"%{filters['search']}%"
        query = query.filter(
            func.lower(Incident.location_name).like(like)
            | func.lower(Incident.description).like(like)
        )
    return query


def _apply_shelter_filters(query, filters):
    if filters["state"]:
        query = query.filter(func.lower(Shelter.state) == filters["state"])
    if filters["shelter_type"]:
        query = query.filter(func.lower(Shelter.shelter_type) == filters["shelter_type"])
    if filters["search"]:
        like = f"%{filters['search']}%"
        query = query.filter(
            func.lower(Shelter.name).like(like)
            | func.lower(Shelter.district).like(like)
            | func.lower(Shelter.address).like(like)
        )
    return query


def _percentage(numerator, denominator):
    if not denominator:
        return 0
    return round(min(100, max(0, (numerator / denominator) * 100)), 2)


def _sort_rows_for_export(report_name, rows):
    if report_name == "incident-summary":
        return sorted(
            rows,
            key=lambda row: (
                row.get("reported_at") or "",
                -SEVERITY_ORDER.get((row.get("severity") or "").lower(), 99),
            ),
            reverse=True,
        )
    if report_name == "prediction-evaluation":
        return sorted(rows, key=lambda row: row.get("created_at") or "", reverse=True)
    return rows


def _classification_summary(rows):
    severity_counts = defaultdict(int)
    date_counts = defaultdict(int)
    for row in rows:
        if row.get("severity"):
            severity_counts[str(row["severity"]).title()] += 1
        date_value = row.get("reported_at") or row.get("created_at")
        if date_value:
            date_counts[str(date_value)[:10]] += 1
    severity_text = ", ".join(f"{key}: {value}" for key, value in sorted(severity_counts.items())) or "Not applicable"
    date_text = ", ".join(f"{key}: {value}" for key, value in sorted(date_counts.items(), reverse=True)[:8]) or "Not applicable"
    return severity_text, date_text


def _humanise_field(field):
    replacements = {
        "id": "ID",
        "mae": "MAE",
        "pdf": "PDF",
        "csv": "CSV",
    }
    words = str(field or "").replace("_", " ").split()
    return " ".join(replacements.get(word.lower(), word.capitalize()) for word in words)


def _format_label(value):
    words = str(value or "").replace("_", " ").replace("center", "centre").split()
    return " ".join(word.capitalize() for word in words)


def _format_export_value(value, field=None):
    if value is None:
        return ""
    field_name = str(field or "")
    if field_name.endswith("_at") and value:
        try:
            parsed = datetime.fromisoformat(str(value))
            return parsed.strftime("%Y-%m-%d %H:%M")
        except ValueError:
            pass
    if field_name in {"incident_type", "shelter_type", "severity", "status", "alert_type", "model_type"}:
        return _format_label(value)
    if isinstance(value, float):
        return f"{value:.2f}".rstrip("0").rstrip(".")
    text = str(value).replace("\n", " ").strip()
    return " ".join(text.split())


def _table_fields_for_pdf(title, fieldnames):
    lower_title = title.lower()
    if "incident" in lower_title:
        preferred = [
            "incident_type", "location_name", "severity", "victim_count",
            "reported_at", "prediction_count", "alert_count", "description",
        ]
    elif "prediction" in lower_title:
        preferred = [
            "incident_type", "location_name", "severity", "actual_victim_count",
            "predicted_victim_count", "absolute_error", "percent_error", "model_type",
        ]
    elif "resource" in lower_title or "utilisation" in lower_title:
        preferred = [
            "shelter_name", "shelter_type", "state", "district", "capacity",
            "current_occupancy", "occupancy_rate_percent", "resource_total",
        ]
    else:
        preferred = list(fieldnames[:8])
    return [field for field in preferred if field in fieldnames] or list(fieldnames[:8])


def _report_metrics(rows):
    severity_counts = defaultdict(int)
    for row in rows:
        if row.get("severity"):
            severity_counts[str(row["severity"]).lower()] += 1
    return [
        ("Total Records", len(rows)),
        ("High Severity", severity_counts.get("high", 0)),
        ("Medium Severity", severity_counts.get("medium", 0)),
        ("Low Severity", severity_counts.get("low", 0)),
    ]


def _csv_response(filename, title, fieldnames, rows):
    output = io.StringIO()
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    severity_text, date_text = _classification_summary(rows)
    metadata = csv.writer(output)
    metadata.writerow(["Industrial Disaster Response Management System"])
    metadata.writerow([])
    metadata.writerow(["Report Title", title])
    metadata.writerow(["Generated At", generated_at])
    metadata.writerow(["Total Records", len(rows)])
    metadata.writerow(["Classification By Severity", severity_text])
    metadata.writerow(["Classification By Date", date_text])
    metadata.writerow([])
    metadata.writerow(["Report Data"])
    metadata.writerow([])
    writer = csv.writer(output)
    writer.writerow([_humanise_field(field) for field in fieldnames])
    for row in rows:
        writer.writerow([_format_export_value(row.get(field, ""), field) for field in fieldnames])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


def _pdf_response(filename, title, fieldnames, rows):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.patches import Rectangle

    output = io.BytesIO()
    visible_rows = rows or []
    pdf_fields = _table_fields_for_pdf(title, fieldnames)
    columns = [_humanise_field(field) for field in pdf_fields]
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    severity_text, date_text = _classification_summary(visible_rows)
    metrics = _report_metrics(visible_rows)

    rows_per_page = 18

    def cell_value(value):
        text = _format_export_value(value[0], value[1]) if isinstance(value, tuple) else _format_export_value(value)
        text = text.encode("latin-1", "replace").decode("latin-1")
        return textwrap.shorten(text, width=34, placeholder="...") if text else ""

    with PdfPages(output) as pdf:
        if not visible_rows:
            fig, ax = plt.subplots(figsize=(11.69, 8.27))
            ax.axis("off")
            fig.patches.append(Rectangle((0, 0.86), 1, 0.14, transform=fig.transFigure, color="#17324d", zorder=-1))
            fig.text(0.05, 0.935, "Industrial Disaster Response Management System", fontsize=9, color="#dbe7ef", weight="bold")
            fig.text(0.05, 0.895, title, fontsize=19, color="#ffffff", weight="bold")
            fig.text(0.05, 0.78, "No records available for the selected filters.", fontsize=12, color="#182230")
            fig.text(0.05, 0.06, f"Generated {generated_at}", fontsize=8, color="#607086")
            pdf.savefig(fig, bbox_inches="tight")
            plt.close(fig)
        else:
            for page_start in range(0, len(visible_rows), rows_per_page):
                page_rows = visible_rows[page_start:page_start + rows_per_page]
                fig, ax = plt.subplots(figsize=(11.69, 8.27))
                ax.axis("off")
                fig.patches.append(Rectangle((0, 0.86), 1, 0.14, transform=fig.transFigure, color="#17324d", zorder=-1))
                fig.patches.append(Rectangle((0, 0.845), 1, 0.015, transform=fig.transFigure, color="#006d77", zorder=-1))
                fig.text(0.045, 0.94, "Industrial Disaster Response Management System", fontsize=8.5, color="#dbe7ef", weight="bold")
                fig.text(0.045, 0.895, title, fontsize=18, color="#ffffff", weight="bold")
                fig.text(0.70, 0.925, f"Generated: {generated_at}", fontsize=8, color="#dbe7ef")
                fig.text(0.70, 0.895, f"Rows {page_start + 1}-{page_start + len(page_rows)} of {len(visible_rows)}", fontsize=8, color="#dbe7ef")

                card_left = 0.045
                for index, (label, value) in enumerate(metrics):
                    x = card_left + index * 0.225
                    fig.patches.append(Rectangle((x, 0.735), 0.205, 0.075, transform=fig.transFigure, facecolor="#f8fafc", edgecolor="#dbe3ec", linewidth=0.8))
                    fig.text(x + 0.012, 0.785, label.upper(), fontsize=6.5, color="#607086", weight="bold")
                    fig.text(x + 0.012, 0.752, str(value), fontsize=13, color="#17324d", weight="bold")

                fig.text(0.045, 0.695, f"Severity Classification: {severity_text}", fontsize=7.7, color="#607086")
                fig.text(0.045, 0.672, f"Date Classification: {date_text}", fontsize=7.7, color="#607086")
                table = ax.table(
                    cellText=[
                        [cell_value((row.get(field, ""), field)) for field in pdf_fields]
                        for row in page_rows
                    ],
                    colLabels=columns,
                    bbox=[0.035, 0.075, 0.93, 0.55],
                    cellLoc="left",
                )
                table.auto_set_font_size(False)
                table.set_fontsize(6.2)
                for (row_index, col_index), cell in table.get_celld().items():
                    cell.set_edgecolor("#dbe3ec")
                    if row_index == 0:
                        cell.set_facecolor("#17324d")
                        cell.set_text_props(weight="bold", color="#ffffff")
                    else:
                        cell.set_facecolor("#ffffff" if row_index % 2 else "#f8fafc")
                        cell.set_text_props(color="#182230")
                    cell.PAD = 0.025
                fig.text(0.045, 0.035, "Generated by DRS Operations. Exported records follow selected report filters.", fontsize=7, color="#607086")
                fig.text(0.90, 0.035, f"Page {(page_start // rows_per_page) + 1}", fontsize=7, color="#607086")
                pdf.savefig(fig, bbox_inches="tight")
                plt.close(fig)

    return Response(
        output.getvalue(),
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


def _prediction_evaluation_rows(filters=None):
    filters = filters or {}
    rows = []
    predictions = Prediction.query.order_by(Prediction.created_at.desc()).all()
    incident_ids = {prediction.incident_id for prediction in predictions if prediction.incident_id}
    incidents = {
        incident.id: incident
        for incident in Incident.query.filter(Incident.id.in_(incident_ids)).all()
    } if incident_ids else {}

    for prediction in predictions:
        incident = incidents.get(prediction.incident_id)
        if incident:
            if filters.get("start_date") and incident.reported_at and incident.reported_at < filters["start_date"]:
                continue
            if filters.get("end_date") and incident.reported_at and incident.reported_at > filters["end_date"]:
                continue
            if filters.get("severity") and (incident.severity or "").lower() != filters["severity"]:
                continue
            if filters.get("incident_type") and (incident.incident_type or "").lower() != filters["incident_type"]:
                continue
            if filters.get("search"):
                haystack = " ".join([
                    incident.location_name or "",
                    incident.description or "",
                    incident.incident_type or "",
                ]).lower()
                if filters["search"] not in haystack:
                    continue
        elif filters.get("start_date") or filters.get("end_date") or filters.get("severity") or filters.get("incident_type") or filters.get("search"):
            continue

        actual = int(incident.victim_count or 0) if incident else 0
        predicted = int(prediction.predicted_victim_count or 0)
        error = predicted - actual
        abs_error = abs(error)
        percent_error = _percentage(abs_error, actual) if actual > 0 else None

        rows.append({
            "prediction_id": prediction.id,
            "incident_id": prediction.incident_id,
            "incident_type": incident.incident_type if incident else "",
            "location_name": incident.location_name if incident else "",
            "severity": incident.severity if incident else "",
            "actual_victim_count": actual,
            "predicted_victim_count": predicted,
            "error": error,
            "absolute_error": abs_error,
            "percent_error": percent_error,
            "confidence_score": prediction.confidence_score,
            "model_type": prediction.model_type,
            "created_at": prediction.created_at.isoformat() if prediction.created_at else None,
            "evaluation_note": "Uses current incident victim_count as final/actual value; update incident record when verified outcome changes.",
        })

    return rows


def _incident_summary_rows(filters=None):
    filters = filters or {}
    rows = []
    query = _apply_incident_filters(Incident.query, filters)
    for incident in query.order_by(Incident.reported_at.desc()).all():
        prediction_count = Prediction.query.filter_by(incident_id=incident.id).count()
        alert_count = Alert.query.filter_by(location_name=incident.location_name).count()
        rows.append({
            "incident_id": incident.id,
            "incident_type": incident.incident_type,
            "location_name": incident.location_name,
            "severity": incident.severity,
            "victim_count": incident.victim_count,
            "latitude": incident.latitude,
            "longitude": incident.longitude,
            "reported_at": incident.reported_at.isoformat() if incident.reported_at else None,
            "resolved_at": incident.resolved_at.isoformat() if incident.resolved_at else None,
            "prediction_count": prediction_count,
            "alert_count": alert_count,
            "description": incident.description,
        })
    return rows


def _resource_utilization_rows(filters=None):
    filters = filters or {}
    resources_by_shelter = defaultdict(lambda: defaultdict(int))
    for resource in Resource.query.all():
        resources_by_shelter[resource.shelter_id][resource.resource_type] += resource.quantity or 0

    rows = []
    query = _apply_shelter_filters(Shelter.query.filter(Shelter.shelter_type.in_(SHELTER_TYPES)), filters)
    for shelter in query.order_by(Shelter.state, Shelter.district, Shelter.name).all():
        occupancy_rate = _percentage(shelter.current_occupancy or 0, shelter.capacity or 0)
        resource_total = sum(resources_by_shelter[shelter.id].values())
        rows.append({
            "shelter_id": shelter.id,
            "shelter_name": shelter.name,
            "shelter_type": "public_hall" if shelter.shelter_type in ("community_center", "community_centre") else shelter.shelter_type,
            "state": shelter.state,
            "district": shelter.district,
            "capacity": shelter.capacity,
            "current_occupancy": shelter.current_occupancy,
            "available_space": (shelter.capacity or 0) - (shelter.current_occupancy or 0),
            "occupancy_rate_percent": occupancy_rate,
            "resource_total": resource_total,
            "medical_kit": resources_by_shelter[shelter.id].get("medical_kit", 0),
            "vehicle": resources_by_shelter[shelter.id].get("vehicle", 0),
            "personnel": resources_by_shelter[shelter.id].get("personnel", 0),
            "food_water": resources_by_shelter[shelter.id].get("food_water", 0),
            "source": shelter.source,
        })
    return rows


def _data_quality_summary():
    shelter_names = [
        name for (name,) in db.session.query(Shelter.name)
        .filter(Shelter.shelter_type.in_(SHELTER_TYPES), Shelter.name.isnot(None))
        .all()
    ]
    duplicate_shelter_names = len(shelter_names) - len(set(name.strip().lower() for name in shelter_names if name))

    checks = [
        {
            "label": "Shelters with missing coordinates",
            "value": Shelter.query.filter(Shelter.shelter_type.in_(SHELTER_TYPES), (Shelter.latitude.is_(None)) | (Shelter.longitude.is_(None))).count(),
            "status": "needs_fix",
        },
        {
            "label": "Shelters with missing state",
            "value": Shelter.query.filter(Shelter.shelter_type.in_(SHELTER_TYPES), (Shelter.state.is_(None)) | (Shelter.state == "")).count(),
            "status": "needs_fix",
        },
        {
            "label": "Shelters with missing district",
            "value": Shelter.query.filter(Shelter.shelter_type.in_(SHELTER_TYPES), (Shelter.district.is_(None)) | (Shelter.district == "")).count(),
            "status": "needs_fix",
        },
        {
            "label": "Duplicate shelter names",
            "value": duplicate_shelter_names,
            "status": "needs_review",
        },
        {
            "label": "Incidents with missing coordinates",
            "value": Incident.query.filter((Incident.latitude.is_(None)) | (Incident.longitude.is_(None))).count(),
            "status": "needs_fix",
        },
        {
            "label": "Registered users without phone number",
            "value": User.query.filter((User.phone_number.is_(None)) | (User.phone_number == "")).count(),
            "status": "needs_fix",
        },
    ]

    return {
        "summary": {
            "shelter_count": Shelter.query.filter(Shelter.shelter_type.in_(SHELTER_TYPES)).count(),
            "emergency_responder_count": Shelter.query.filter(Shelter.shelter_type.in_(RESPONDER_TYPES)).count(),
            "incident_count": Incident.query.count(),
            "alert_count": Alert.query.count(),
            "registered_user_count": User.query.count(),
            "users_with_phone": User.query.filter(User.phone_number.isnot(None), User.phone_number != "").count(),
        },
        "checks": checks,
        "cleaning_note": "Use this as the demo data-cleaning checklist: shelter candidates must be verified separately from emergency responders before final submission.",
    }


def _report_export_payload(report_name, filters):
    if report_name == "prediction-evaluation":
        rows = _sort_rows_for_export(report_name, _prediction_evaluation_rows(filters))
        fields = [
            "prediction_id", "incident_id", "incident_type", "location_name", "severity",
            "actual_victim_count", "predicted_victim_count", "error", "absolute_error",
            "percent_error", "confidence_score", "model_type", "created_at", "evaluation_note",
        ]
        return "prediction_evaluation", "Prediction Evaluation", fields, rows

    if report_name == "incident-summary":
        rows = _sort_rows_for_export(report_name, _incident_summary_rows(filters))
        fields = [
            "incident_id", "incident_type", "location_name", "severity", "victim_count",
            "latitude", "longitude", "reported_at", "resolved_at", "prediction_count",
            "alert_count", "description",
        ]
        return "incident_summary", "Incident Summary", fields, rows

    if report_name == "resource-utilization":
        rows = _resource_utilization_rows(filters)
        fields = [
            "shelter_id", "shelter_name", "shelter_type", "state", "district",
            "capacity", "current_occupancy", "available_space", "occupancy_rate_percent",
            "resource_total", "medical_kit", "vehicle", "personnel", "food_water", "source",
        ]
        return "resource_utilisation", "Shelter Resource Utilisation", fields, rows

    return None


def register_report_routes(app):

    @app.route("/api/reports/prediction-evaluation", methods=["GET"])
    @login_required
    def prediction_evaluation_report():
        filters = _report_filters()
        rows = _prediction_evaluation_rows(filters)
        mae = round(sum(row["absolute_error"] for row in rows) / len(rows), 2) if rows else None
        evaluated_with_actual = [row for row in rows if row["actual_victim_count"] > 0]
        mae_verified = (
            round(sum(row["absolute_error"] for row in evaluated_with_actual) / len(evaluated_with_actual), 2)
            if evaluated_with_actual else None
        )

        return jsonify({
            "summary": {
                "prediction_count": len(rows),
                "mae_all_records": mae,
                "records_with_actual_victims": len(evaluated_with_actual),
                "mae_records_with_actual_victims": mae_verified,
            },
            "filters": {key: request.args.get(key) for key in request.args.keys()},
            "rows": rows,
        })

    @app.route("/api/reports/incident-summary", methods=["GET"])
    @login_required
    def incident_summary_report():
        filters = _report_filters()
        rows = _incident_summary_rows(filters)
        by_type = dict(
            _apply_incident_filters(
                Incident.query.with_entities(Incident.incident_type, func.count(Incident.id)),
                filters,
            )
            .group_by(Incident.incident_type)
            .all()
        )
        return jsonify({
            "summary": {
                "incident_count": len(rows),
                "by_type": by_type,
            },
            "filters": {key: request.args.get(key) for key in request.args.keys()},
            "rows": rows,
        })

    @app.route("/api/reports/resource-utilization", methods=["GET"])
    @login_required
    def resource_utilization_report():
        filters = _report_filters()
        rows = _resource_utilization_rows(filters)
        return jsonify({
            "summary": {
                "shelter_count": len(rows),
                "total_capacity": sum(row["capacity"] or 0 for row in rows),
                "total_occupancy": sum(row["current_occupancy"] or 0 for row in rows),
                "total_resources": sum(row["resource_total"] or 0 for row in rows),
            },
            "filters": {key: request.args.get(key) for key in request.args.keys()},
            "rows": rows,
        })

    @app.route("/api/reports/data-quality", methods=["GET"])
    @login_required
    def data_quality_report():
        return jsonify(_data_quality_summary())

    @app.route("/api/reports/export/<report_name>.csv", methods=["GET"])
    @login_required
    def export_report_csv(report_name):
        filters = _report_filters()
        payload = _report_export_payload(report_name, filters)
        if not payload:
            return jsonify({"error": "Unknown report name"}), 404

        filename, title, fields, rows = payload
        return _csv_response(f"{filename}.csv", title, fields, rows)

    @app.route("/api/reports/export/<report_name>.pdf", methods=["GET"])
    @login_required
    def export_report_pdf(report_name):
        filters = _report_filters()
        payload = _report_export_payload(report_name, filters)
        if not payload:
            return jsonify({"error": "Unknown report name"}), 404

        filename, title, fields, rows = payload
        return _pdf_response(f"{filename}.pdf", title, fields, rows)
