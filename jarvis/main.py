"""Main CLI, Voice, and HUD/Tray entrypoint for JARVIS v1."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from rich.console import Console
from rich.panel import Panel

from jarvis.brain.gemini_brain import DEFAULT_SYSTEM_PROMPT, GeminiBrain
from jarvis.config import Settings
from jarvis.memory.store import MemoryStore
from jarvis.safety.gate import SafetyGate
from jarvis.tools import register_all_tools
from jarvis.tools.registry import ToolRegistry


def build_runtime(settings: Settings) -> tuple[GeminiBrain, ToolRegistry]:
    """Wire together SafetyGate, MemoryStore, ToolRegistry, and GeminiBrain."""
    gate = SafetyGate(mode=settings.safety_mode)
    memory = MemoryStore()
    registry = ToolRegistry(safety_gate=gate)
    register_all_tools(registry, memory_store=memory)

    facts = memory.get_all_facts()
    sys_prompt = DEFAULT_SYSTEM_PROMPT
    if facts:
        fact_lines = "\n".join(f"- {k}: {v}" for k, v in facts.items())
        sys_prompt = f"{DEFAULT_SYSTEM_PROMPT}\n\nRemembered user facts/preferences:\n{fact_lines}"

    brain = GeminiBrain(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
        system_prompt=sys_prompt,
        on_turn=lambda prompt, turn: memory.log_interaction(
            user_input=prompt,
            assistant_reply=turn.text,
            system_prompt=sys_prompt,
            model=settings.gemini_model,
            tool_calls=[
                {"name": tc.name, "arguments": tc.arguments, "result": tc.result}
                for tc in turn.tool_calls
            ],
        ),
    )
    return brain, registry


def run_loop(
    mode: str,
    settings: Settings,
    hands_free: bool = True,
    push_to_talk: bool = False,
) -> int:
    """Run interactive CLI, Voice, or Floating HUD/Tray mode."""
    console = Console()
    if not settings.gemini_api_key:
        console.print("[bold yellow]No GEMINI_API_KEY found.[/bold yellow]")
        try:
            entered = console.input("Paste your Gemini API key (saved locally to .env): ").strip()
        except (KeyboardInterrupt, EOFError):
            entered = ""
        if not entered:
            console.print("[bold red]Missing GEMINI_API_KEY.[/bold red] Set it in .env and try again.")
            return 1
        env_target = (
            Path(sys.executable).resolve().parent / ".env"
            if getattr(sys, "frozen", False)
            else Path(".env")
        )
        env_target.write_text(
            f"GEMINI_API_KEY={entered}\nGEMINI_MODEL={settings.gemini_model}\n"
            f"JARVIS_SAFETY_MODE={settings.safety_mode.value}\n",
            encoding="utf-8",
        )
        settings.gemini_api_key = entered
        console.print(f"[green]Saved API key to {env_target}[/green]\n")

    brain, registry = build_runtime(settings)
    schemas = registry.schemas()

    if mode == "hud":
        from jarvis.ui.hud import JarvisHUD
        from jarvis.voice.stt import VoiceListener
        from jarvis.voice.tts import VoiceSpeaker

        listener = VoiceListener(
            model_size=settings.whisper_model,
            gemini_api_key=settings.gemini_api_key,
            gemini_model=settings.gemini_model,
        )
        speaker = (
            VoiceSpeaker(voice=settings.tts_voice) if settings.voice_enabled else None
        )
        hud = JarvisHUD(brain=brain, registry=registry, voice_listener=listener, voice_speaker=speaker)
        console.print("[bold cyan]JARVIS HUD & System Tray launched.[/bold cyan] Press [bold]Alt+Space[/bold] to toggle.")
        hud.run()
        return 0

    speaker = None
    listener = None
    if mode == "voice":
        from jarvis.voice.stt import VoiceListener, extract_wake_command
        from jarvis.voice.tts import VoiceSpeaker

        listener = VoiceListener(
            model_size=settings.whisper_model,
            gemini_api_key=settings.gemini_api_key,
            gemini_model=settings.gemini_model,
        )
        speaker = VoiceSpeaker(voice=settings.tts_voice)

    console.print(
        Panel.fit(
            f"[bold cyan]JARVIS v1[/bold cyan] | Mode: [green]{mode}[/green] | "
            f"Safety: [yellow]{settings.safety_mode.value}[/yellow] | Tools: {len(schemas)}",
            title="Online",
        )
    )
    console.print("Type [bold]exit[/bold] or [bold]quit[/bold] to stop, [bold]reset[/bold] to clear memory.\n")

    active_voice = True
    standby_phrases = {"go to sleep", "standby", "stop listening", "sleep jarvis"}
    pending_voice_text: str | None = None

    if mode == "voice" and hands_free and not push_to_talk:
        console.print("[bold green]Voice active[/bold green] — speak anytime (you can interrupt while I'm speaking; say [bold]exit[/bold] to quit).\n")

    while True:
        try:
            if mode == "voice" and listener is not None:
                if pending_voice_text is not None:
                    user_text = pending_voice_text
                    pending_voice_text = None
                elif push_to_talk or not hands_free:
                    user_text = listener.listen_push_to_talk()
                elif not active_voice:
                    console.print("[dim]Standby — say 'Hey Jarvis' to resume...[/dim]")
                    raw = listener.listen_vad(max_seconds=8.0)
                    if not raw:
                        continue
                    cmd = extract_wake_command(raw)
                    if cmd is None:
                        continue
                    active_voice = True
                    console.print("[bold green]JARVIS resumed.[/bold green]")
                    if not cmd:
                        if speaker is not None and settings.voice_enabled:
                            speaker.speak_async("Yes? I'm listening.")
                        continue
                    user_text = cmd
                else:
                    raw = listener.listen_vad(max_seconds=15.0)
                    if not raw:
                        continue
                    stripped = extract_wake_command(raw)
                    user_text = stripped if stripped is not None else raw
                    if user_text.lower().strip(".!? ") in standby_phrases:
                        active_voice = False
                        console.print("[dim]Standing by. Say 'Hey Jarvis' to resume.[/dim]")
                        if speaker is not None and settings.voice_enabled:
                            speaker.speak_async("Standing by.")
                        continue

                if user_text:
                    console.print(f"[bold blue]You (voice):[/bold blue] {user_text}")
            else:
                user_text = console.input("[bold blue]You:[/bold blue] ").strip()
        except (KeyboardInterrupt, EOFError):
            if speaker is not None:
                speaker.stop()
            console.print("\nShutting down JARVIS.")
            break

        if not user_text:
            continue
        if user_text.lower() in {"exit", "quit"}:
            if speaker is not None:
                speaker.stop()
            console.print("Goodbye.")
            break
        if user_text.lower() == "reset":
            brain.reset()
            console.print("[dim]Conversation memory cleared.[/dim]")
            continue

        try:
            result = brain.chat(user_text, schemas, registry.execute)
        except Exception as exc:
            console.print(f"[bold red]Error:[/bold red] {exc}\n")
            continue
        for tc in result.tool_calls:
            res = tc.result or {}
            if res.get("denied"):
                status = "[red]DENIED[/red]"
            elif res.get("ok") is False:
                status = f"[red]ERR[/red] ({res.get('error', 'failed')})"
            else:
                status = "[green]OK[/green]"
            console.print(f"  [dim]tool[/dim] {tc.name}({tc.arguments}) -> {status}")

        console.print(f"[bold cyan]JARVIS:[/bold cyan] {result.text}\n")
        if mode == "voice" and speaker is not None and settings.voice_enabled:
            speaker.speak_async(result.text)
            if listener is not None and hands_free and not push_to_talk:
                while speaker.is_speaking():
                    interrupt = listener.listen_vad(
                        energy_threshold=0.04,
                        silence_seconds=0.8,
                        max_seconds=4.0,
                    )
                    if interrupt:
                        speaker.stop()
                        stripped = extract_wake_command(interrupt)
                        pending_voice_text = stripped if stripped is not None else interrupt
                        break

    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI argument parser and entrypoint."""
    parser = argparse.ArgumentParser(prog="jarvis", description="JARVIS v1 Windows AI Control System")
    parser.add_argument("--mode", choices=["cli", "voice", "hud"], default="cli")
    parser.add_argument(
        "--hands-free",
        action="store_true",
        default=True,
        help="Default in voice mode: say 'Hey Jarvis' once to activate, then speak naturally.",
    )
    parser.add_argument(
        "--push-to-talk",
        action="store_true",
        help="In voice mode, press Enter to start/stop recording instead of wake-word + VAD.",
    )
    args = parser.parse_args(argv)
    settings = Settings.load()
    return run_loop(args.mode, settings, hands_free=args.hands_free, push_to_talk=args.push_to_talk)


if __name__ == "__main__":
    raise SystemExit(main())
