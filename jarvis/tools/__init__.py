"""Windows API tool modules and registration helper."""

from jarvis.memory.store import MemoryStore
from jarvis.tools.registry import ToolRegistry
from jarvis.tools.win_audio import register_audio_tools
from jarvis.tools.win_files_shell import register_files_shell_tools
from jarvis.tools.win_memory_routines import register_memory_routine_tools
from jarvis.tools.win_power_desktop import register_power_desktop_tools
from jarvis.tools.win_system import register_system_tools
from jarvis.tools.win_uia import register_uia_tools
from jarvis.tools.win_vision import register_vision_tools
from jarvis.tools.win_windows import register_window_tools


def register_all_tools(
    registry: ToolRegistry,
    memory_store: MemoryStore | None = None,
) -> ToolRegistry:
    """Register all Windows API control modules on the given ToolRegistry."""
    register_window_tools(registry)
    register_audio_tools(registry)
    register_system_tools(registry)
    register_uia_tools(registry)
    register_files_shell_tools(registry)
    register_vision_tools(registry)
    register_power_desktop_tools(registry)
    register_memory_routine_tools(registry, memory_store or MemoryStore())
    return registry
