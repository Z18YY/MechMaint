from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .control import ControlMode
from .local_config import load_local_config, local_config_path
from .loop import AgentLoop
from .model_config import load_model_config, validate_complete_model_entries
from .onboarding import collect_doctor_report, doctor_table, run_onboarding
from .rag import RagService


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    root = Path(args.root).expanduser().resolve() if args.root else Path(__file__).parent.parent
    console = Console()
    command = args.command or "chat"

    if command == "init":
        return 0 if run_onboarding(root, console=console) else 1
    if command == "chat":
        loop = AgentLoop(root=root, verbose=False)
        loop.run()
        return 0
    if command == "web":
        from .webui import run_webui

        open_browser = None
        if args.open:
            open_browser = True
        if args.no_open:
            open_browser = False
        run_webui(
            root=root,
            host=args.host,
            port=args.port,
            open_browser=open_browser,
        )
        return 0
    if command == "status":
        print_status(root, console)
        return 0
    if command == "doctor":
        checks = collect_doctor_report(root)
        console.print(doctor_table(checks))
        if args.dev:
            return run_dev_check(root, console)
        return 0
    if command == "rag":
        return run_rag_command(root, args, console)
    parser.print_help()
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mechdiag-agent",
        description="MechDiag-Agent CLI",
    )
    parser.add_argument("--root", help="Project root, defaults to the installed package root")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("init", help="Open the terminal configuration wizard")
    subparsers.add_parser("chat", help="Start the CLI chat loop")
    subparsers.add_parser("status", help="Show local configuration and runtime status")
    doctor = subparsers.add_parser("doctor", help="Check local setup and suggest fixes")
    doctor.add_argument("--dev", action="store_true", help="Run the full local development check")

    web = subparsers.add_parser("web", help="Start the WebUI server")
    web.add_argument("--host", default=None)
    web.add_argument("--port", default=None, type=int)
    web.add_argument("--open", action="store_true", help="Open browser after starting")
    web.add_argument("--no-open", action="store_true", help="Do not open browser")
    rag = subparsers.add_parser("rag", help="Manage the local RAG knowledge base")
    rag_sub = rag.add_subparsers(dest="rag_command")
    rag_sub.add_parser("status", help="Show RAG source and index status")
    ingest = rag_sub.add_parser("ingest", help="Build the knowledge index from knowledge/*.jsonl")
    ingest.add_argument("--rebuild", action="store_true", help="Rebuild indexes from scratch")
    ingest.add_argument("--source", default=None, help="Knowledge source directory")
    search = rag_sub.add_parser("search", help="Run a local knowledge search")
    search.add_argument("query")
    search.add_argument("--top-k", type=int, default=5)
    return parser


def run_rag_command(root: Path, args: argparse.Namespace, console: Console) -> int:
    service = RagService(root)
    action = args.rag_command or "status"
    if action == "status":
        print_rag_status(service, console)
        return 0
    if action == "ingest":
        result = service.ingest_knowledge_dir(args.source, rebuild=bool(args.rebuild))
        console.print(Panel(
            "\n".join([
                f"source: {result.source}",
                f"files: {result.files_read}",
                f"records: {result.records_read}",
                f"bad lines: {result.bad_lines}",
                f"chunks/indexed: {result.chunks_added}",
                f"keyword documents: {result.keyword_indexed}",
                f"semantic enabled: {result.semantic_enabled}",
            ]),
            title="RAG Ingest",
            border_style="cyan",
        ))
        if not result.semantic_enabled:
            console.print("[yellow]Semantic embedding is not enabled; keyword retrieval is available.[/yellow]")
        return 0
    if action == "search":
        result = service.search(args.query, top_k=args.top_k)
        console.print_json(data=result.to_dict())
        return 0
    raise SystemExit(2)


def print_rag_status(service: RagService, console: Console) -> None:
    payload = service.status()
    table = Table.grid(padding=(0, 2))
    table.add_column(style="bold cyan")
    table.add_column()
    sources = payload["sources"]
    index = payload["index"]
    embedding = payload["embedding"]
    table.add_row("Source", str(sources["root"]))
    table.add_row("Files", str(len(sources["files"])))
    table.add_row("Records", str(sources["totalRecords"]))
    table.add_row("Bad lines", str(sources["badLines"]))
    table.add_row("Retrieval", str(index["retrievalMode"]))
    table.add_row("Keyword index", "ready" if index["keywordReady"] else "not ready")
    table.add_row("Semantic index", "ready" if index["semanticReady"] else "not ready")
    table.add_row("Embedding", f"{embedding['provider']} / {embedding['model']}")
    console.print(Panel(table, title="RAG Status", border_style="cyan"))

    categories = Table(title="Knowledge Categories")
    categories.add_column("Category")
    categories.add_column("Records", justify="right")
    categories.add_column("Files")
    for item in sources["categories"]:
        categories.add_row(str(item["label"]), str(item["records"]), ", ".join(item["files"]))
    console.print(categories)


def run_dev_check(root: Path, console: Console) -> int:
    script = root / "scripts" / "check.sh"
    if not script.exists():
        console.print("[red]Missing scripts/check.sh[/red]")
        return 1
    result = subprocess.run([str(script)], cwd=str(root), check=False)  # noqa: S603 - local repo check script.
    return int(result.returncode)


def print_status(root: Path, console: Console) -> None:
    root = Path(root).resolve()
    table = Table.grid(padding=(0, 2))
    table.add_column(style="bold cyan")
    table.add_column()
    config = load_model_config(root, create=False)
    entry = config.active_entry()
    local = load_local_config(root)
    control_mode = _control_mode(root)

    if entry:
        table.add_row("Provider", entry.provider)
        table.add_row("Entry", entry.name)
        table.add_row("Main model", entry.main_model_id)
        table.add_row("Secondary", entry.secondary_model_id or "-")
    else:
        table.add_row("Provider", "-")
        table.add_row("Entry", "未配置")
        table.add_row("Main model", "-")
        table.add_row("Secondary", "-")
    table.add_row("Control mode", control_mode)
    table.add_row("WebUI", f"http://{local.webui.host}:{local.webui.port}")
    table.add_row("Local config", str(local_config_path(root)))
    table.add_row("Model config", str(root / "model_config.json"))

    try:
        validate_complete_model_entries(config.raw)
        config_state = "[green]complete[/green]"
    except Exception as exc:
        config_state = f"[yellow]{exc}[/yellow]"
    table.add_row("Model status", config_state)
    console.print(Panel(table, title="MechDiag-Agent Status", border_style="cyan"))


def _control_mode(root: Path) -> str:
    try:
        from .control.store import ControlStore

        return ControlStore(root).load().mode
    except Exception:
        return ControlMode.ASK_BEFORE_EDIT.value


if __name__ == "__main__":
    raise SystemExit(main())
