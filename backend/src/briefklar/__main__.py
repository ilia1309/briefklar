"""Command line interface: python -m briefklar analyze letter.pdf --lang en"""

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from briefklar.analyze import Origin, analyze_letter
from briefklar.config import APP_NAME, SUPPORTED_LANGUAGES, get_settings
from briefklar.ingest import IngestError, load_letter
from briefklar.llm import LLMError, OllamaBackend
from briefklar.models import LetterAnalysis

app = typer.Typer(help=f"{APP_NAME}: understand official letters.", no_args_is_help=True)
console = Console()


@app.callback()
def main() -> None:
    """Keeps 'analyze' as a named subcommand."""


@app.command()
def analyze(
    paths: Annotated[list[Path], typer.Argument(help="One PDF, or one photo per page.")],
    lang: Annotated[str, typer.Option(help=f"One of: {', '.join(SUPPORTED_LANGUAGES)}")] = "en",
    origin: Annotated[
        Origin, typer.Option(help="de = German letter, world = any other country.")
    ] = Origin.GERMANY,
    model: Annotated[str | None, typer.Option(help="Ollama model (default from config).")] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print raw JSON.")] = False,
) -> None:
    """Explain a letter and draft a reply."""
    settings = get_settings()
    if lang not in SUPPORTED_LANGUAGES:
        raise typer.BadParameter(
            f"choose one of {', '.join(SUPPORTED_LANGUAGES)}", param_hint="--lang"
        )

    try:
        letter = load_letter([p.read_bytes() for p in paths], max_pages=settings.max_pages)
        llm = OllamaBackend.from_settings(settings, model)
        with console.status("Reading the letter (local models can take a minute)..."):
            result = analyze_letter(letter, lang, llm, origin=origin)
    except (IngestError, LLMError, OSError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if as_json:
        print(result.model_dump_json(indent=2))
    else:
        print_analysis(result)


def print_analysis(result: LetterAnalysis) -> None:
    urgency_color = {"low": "green", "medium": "yellow", "high": "red"}[result.urgency.level]
    sender = result.sender
    title = f"{sender.name}: {sender.letter_type}"
    if sender.reference_number:
        title += f" (ref. {sender.reference_number})"

    if result.meta.injection_warning:
        console.print(
            "[bold red]Warning:[/] this letter contains text addressed to AI tools. Real "
            "authorities never do this; it may be a scam. Its claims were ignored."
        )
    console.print(Panel(result.summary, title=title, title_align="left"))
    console.print(
        f"[bold {urgency_color}]Urgency: {result.urgency.level.upper()}[/] {result.urgency.reason}"
    )

    if result.action_items:
        console.print("\n[bold]What you need to do[/bold]")
        for item in result.action_items:
            console.print(f"  [ ] {item.text}")

    if result.dates:
        table = Table(title="Dates", title_justify="left")
        for column in ("Date", "What", "Source in the letter"):
            table.add_column(column)
        for d in result.dates:
            when = f"{d.date:%d.%m.%Y}" if d.date else "no exact date"
            if d.is_estimate:
                when += "\n[yellow]estimate, verify[/yellow]"
            what = d.label + (f"\n[dim]{d.calculation}[/dim]" if d.calculation else "")
            table.add_row(when, what, f'"{d.source_quote}"')
        console.print(table)

    if result.money:
        console.print("\n[bold]Money[/bold]")
        for m in result.money:
            details = ", ".join(
                x
                for x in (
                    m.iban and f"IBAN {m.iban}",
                    m.payment_reference and f"ref. {m.payment_reference}",
                )
                if x
            )
            console.print(
                f"  {m.amount} {m.currency}: {m.purpose}" + (f" ({details})" if details else "")
            )

    if result.reply:
        console.print(
            Panel(
                result.reply.german_text,
                title=f"Draft reply ({result.meta.letter_language})",
                title_align="left",
            )
        )
        console.print(Panel(result.reply.translation, title="Translation", title_align="left"))
        if result.placeholders:
            console.print("Fill in: " + ", ".join(result.placeholders))

    if result.glossary:
        console.print("\n[bold]Glossary[/bold]")
        for term in result.glossary:
            console.print(f"  [bold]{term.term}[/bold]: {term.explanation}")

    meta = result.meta
    console.print(f"\n[dim]{result.disclaimer}[/dim]")
    console.print(
        f"[dim]{meta.model} · {meta.prompt_version} · {meta.latency_s}s · "
        f"{meta.input_tokens}+{meta.output_tokens} tokens · "
        f"{meta.dropped_dates} dates / {meta.dropped_amounts} amounts dropped as unverified[/dim]"
    )


@app.command()
def bot() -> None:
    """Run the Telegram bot (needs TELEGRAM_BOT_TOKEN and a running Ollama)."""
    from briefklar.bot import run_bot  # imported here so the CLI starts fast without it
    from briefklar.log_config import setup_logging

    settings = get_settings()
    setup_logging(settings.log_level)
    run_bot(settings)


if __name__ == "__main__":
    app()
