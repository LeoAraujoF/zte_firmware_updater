import copy
import re
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from flask import Flask, Response, jsonify, render_template

import config
import main as updater

app = Flask(__name__)

STEP_LABELS = {
    "startup": "Inicio",
    "ping": "Conectividade",
    "login": "Login",
    "model": "Reconhecimento do equipamento",
    "firmware": "Selecao de firmware",
    "upgrade_page": "Acesso a pagina de upgrade",
    "upload": "Upload",
    "upgrade_start": "Inicio da atualizacao",
    "reboot": "Reboot",
    "reset_login": "Login para reset",
    "reset_page": "Pagina de reset",
    "reset_apply": "Aplicar reset de fabrica",
    "reset_reboot": "Reboot apos reset",
    "wifi_login": "Login para Wi-Fi",
    "wifi_page": "Pagina de Wi-Fi",
    "wifi_apply": "Aplicar SSID/senha",
    "finish": "Finalizacao",
}
STEP_ORDER = list(STEP_LABELS.keys())

RESULT_LINE_PATTERN = re.compile(
    r"^(?P<timestamp>[^|]+)\s+\|\s+"
    r"modelo=(?P<model>[^|]+)\s+\|\s+"
    r"firmware=(?P<firmware>[^|]+)\s+\|\s+"
    r"resultado=(?P<result>[^|]+)\s+\|\s+"
    r"(?P<details>.*)$"
)

state_lock = threading.Lock()
worker_thread: Optional[threading.Thread] = None

runtime_state: Dict[str, Any] = {
    "running": False,
    "result": "IDLE",
    "current_step": "startup",
    "current_message": "Aguardando inicio",
    "model": "-",
    "firmware": "-",
    "started_at": None,
    "finished_at": None,
    "events": [],
    "steps": {step: "pending" for step in STEP_ORDER},
}


def parse_result_files() -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    result_files = sorted(config.LOG_DIR.glob("resultados_*.txt"), reverse=True)

    entries: List[Dict[str, str]] = []
    for result_file in result_files:
        for line in result_file.read_text(encoding="utf-8").splitlines():
            match = RESULT_LINE_PATTERN.match(line.strip())
            if not match:
                continue
            entries.append(
                {
                    "timestamp": match.group("timestamp").strip(),
                    "model": match.group("model").strip(),
                    "firmware": match.group("firmware").strip(),
                    "result": match.group("result").strip(),
                    "details": match.group("details").strip(),
                }
            )

    entries.sort(key=lambda x: x["timestamp"], reverse=True)

    summary: Dict[str, Any] = {
        "total": len(entries),
        "success": 0,
        "failure": 0,
        "by_model": {},
    }

    for entry in entries:
        is_success = entry["result"].upper() == "SUCESSO"
        if is_success:
            summary["success"] += 1
        else:
            summary["failure"] += 1

        model = entry["model"]
        model_stats = summary["by_model"].setdefault(model, {"total": 0, "success": 0, "failure": 0})
        model_stats["total"] += 1
        if is_success:
            model_stats["success"] += 1
        else:
            model_stats["failure"] += 1

    return entries, summary


def build_report_text(entries: List[Dict[str, str]], summary: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("RELATORIO DE ATUALIZACOES ZTE")
    lines.append(f"Gerado em: {datetime.now().isoformat(timespec='seconds')}")
    lines.append("")
    lines.append("RESUMO")
    lines.append(f"Total: {summary['total']}")
    lines.append(f"Sucesso: {summary['success']}")
    lines.append(f"Falha: {summary['failure']}")
    lines.append("")
    lines.append("POR MODELO")

    if summary["by_model"]:
        for model, stats in summary["by_model"].items():
            lines.append(
                f"- {model}: total={stats['total']} | sucesso={stats['success']} | falha={stats['failure']}"
            )
    else:
        lines.append("- Sem dados")

    lines.append("")
    lines.append("DETALHES")
    if entries:
        for entry in entries:
            lines.append(
                f"{entry['timestamp']} | modelo={entry['model']} | firmware={entry['firmware']} "
                f"| resultado={entry['result']} | {entry['details']}"
            )
    else:
        lines.append("Nenhuma execucao registrada ate o momento.")

    return "\n".join(lines)


def reset_runtime_state() -> None:
    runtime_state["running"] = True
    runtime_state["result"] = "RUNNING"
    runtime_state["current_step"] = "startup"
    runtime_state["current_message"] = "Processo iniciado"
    runtime_state["model"] = "-"
    runtime_state["firmware"] = "-"
    runtime_state["started_at"] = datetime.now().isoformat(timespec="seconds")
    runtime_state["finished_at"] = None
    runtime_state["events"] = []
    runtime_state["steps"] = {step: "pending" for step in STEP_ORDER}
    runtime_state["steps"]["startup"] = "running"


def progress_listener(event: Dict[str, Any]) -> None:
    step = event.get("step", "startup")
    step_state = event.get("state", "running")

    with state_lock:
        if step != "startup" and runtime_state["steps"].get("startup") == "running":
            runtime_state["steps"]["startup"] = "done"

        runtime_state["current_step"] = step
        runtime_state["current_message"] = event.get("message", "")

        model = event.get("model")
        if model:
            runtime_state["model"] = model

        firmware = event.get("firmware")
        if firmware:
            runtime_state["firmware"] = firmware

        if step in runtime_state["steps"]:
            runtime_state["steps"][step] = step_state

        runtime_state["events"].append(event)
        runtime_state["events"] = runtime_state["events"][-80:]

        if step == "finish":
            runtime_state["result"] = "SUCESSO" if event.get("result") == "SUCESSO" else "FALHA"


def run_worker() -> None:
    try:
        exit_code = updater.run(progress_callback=progress_listener)
    except Exception as exc:
        with state_lock:
            runtime_state["running"] = False
            runtime_state["finished_at"] = datetime.now().isoformat(timespec="seconds")
            runtime_state["result"] = "FALHA"
            runtime_state["current_message"] = f"Erro inesperado: {exc}"
        return

    with state_lock:
        runtime_state["running"] = False
        runtime_state["finished_at"] = datetime.now().isoformat(timespec="seconds")
        if runtime_state["result"] == "RUNNING":
            runtime_state["result"] = "SUCESSO" if exit_code == 0 else "FALHA"


def step_status_label(state_value: str) -> str:
    if state_value == "done":
        return "Concluido"
    if state_value == "running":
        return "Em andamento"
    if state_value == "error":
        return "Erro"
    return "Pendente"


def status_payload() -> Dict[str, Any]:
    entries, summary = parse_result_files()
    with state_lock:
        snapshot = copy.deepcopy(runtime_state)

    steps = [
        {
            "id": step,
            "label": STEP_LABELS[step],
            "state": snapshot["steps"].get(step, "pending"),
            "state_label": step_status_label(snapshot["steps"].get(step, "pending")),
        }
        for step in STEP_ORDER
    ]

    return {
        "runtime": {
            "running": snapshot["running"],
            "result": snapshot["result"],
            "current_step": snapshot["current_step"],
            "current_message": snapshot["current_message"],
            "model": snapshot["model"],
            "firmware": snapshot["firmware"],
            "started_at": snapshot["started_at"],
            "finished_at": snapshot["finished_at"],
            "events": snapshot["events"],
            "steps": steps,
        },
        "report": {
            "summary": summary,
            "entries": entries[:20],
        },
    }


@app.route("/")
def dashboard() -> str:
    return render_template("dashboard.html")


@app.post("/api/start")
def start_update():
    global worker_thread

    with state_lock:
        if runtime_state["running"]:
            return jsonify({"ok": False, "error": "Atualizacao ja em andamento"}), 409
        reset_runtime_state()

    worker_thread = threading.Thread(target=run_worker, daemon=True)
    worker_thread.start()
    return jsonify({"ok": True, "message": "Atualizacao iniciada"})


@app.get("/api/status")
def api_status():
    return jsonify(status_payload())


@app.get("/api/report")
def api_report():
    entries, summary = parse_result_files()
    report_text = build_report_text(entries, summary)
    return Response(
        report_text,
        mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=relatorio_zte.txt"},
    )


if __name__ == "__main__":
    app.run(host=config.DASHBOARD_HOST, port=config.DASHBOARD_PORT, debug=False)
