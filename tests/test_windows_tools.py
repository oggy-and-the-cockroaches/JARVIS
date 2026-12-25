"""Unit tests for Windows API tool modules (with mocked OS backends)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from jarvis.config import SafetyMode
from jarvis.memory.store import MemoryStore
from jarvis.safety.gate import SafetyGate
from jarvis.tools import register_all_tools
from jarvis.tools.registry import ToolRegistry
from jarvis.tools import win_audio, win_files_shell, win_power_desktop, win_uia, win_vision, win_windows


class TestWindowsTools(unittest.TestCase):
    def test_register_all_tools_registers_expected_count(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            registry = ToolRegistry(SafetyGate(mode=SafetyMode.MODERATE))
            register_all_tools(registry, memory_store=MemoryStore(Path(tmp) / "memory.json"))
            names = {s["name"] for s in registry.schemas()}
            self.assertEqual(len(names), 42)
            self.assertIn("mouse_move", names)
            self.assertIn("mouse_scroll", names)
            self.assertIn("mouse_drag", names)
            self.assertIn("open_url", names)
            self.assertIn("list_windows", names)
            self.assertIn("set_volume", names)
            self.assertIn("set_app_volume", names)
            self.assertIn("get_system_status", names)
            self.assertIn("inspect_active_ui", names)
            self.assertIn("run_powershell", names)
            self.assertIn("capture_screen", names)
            self.assertIn("toggle_dark_mode", names)
            self.assertIn("virtual_desktop", names)
            self.assertIn("remember_fact", names)
            self.assertIn("run_routine", names)

    def test_audio_set_volume_clamps_range(self) -> None:
        mock_vol = MagicMock()
        with patch.object(win_audio, "_get_endpoint_volume", return_value=mock_vol):
            res_high = win_audio.set_volume(150)
            res_low = win_audio.set_volume(-10)

        self.assertEqual(res_high, {"ok": True, "volume": 100})
        self.assertEqual(res_low, {"ok": True, "volume": 0})
        mock_vol.SetMasterVolumeLevelScalar.assert_any_call(1.0, None)
        mock_vol.SetMasterVolumeLevelScalar.assert_any_call(0.0, None)

    def test_media_control_invalid_action(self) -> None:
        res = win_audio.media_control("rewind_fast")
        self.assertFalse(res["ok"])

    def test_virtual_desktop_invalid_action(self) -> None:
        res = win_power_desktop.virtual_desktop("teleport")
        self.assertFalse(res["ok"])

    def test_set_app_volume_matches_session(self) -> None:
        fake_session = MagicMock()
        fake_session.Process.name.return_value = "Spotify.exe"
        with patch.object(win_audio, "_get_audio_sessions", return_value=[fake_session]):
            res = win_audio.set_app_volume("spotify", 45)
        self.assertTrue(res["ok"])
        self.assertEqual(res["volume"], 45)
        fake_session.SimpleAudioVolume.SetMasterVolume.assert_called_once_with(0.45, None)

    def test_press_hotkey_rejects_unknown_key(self) -> None:
        res = win_uia.press_hotkey(["ctrl", "unknown_key_xyz"])
        self.assertFalse(res["ok"])

    def test_mouse_click_rejects_unknown_button(self) -> None:
        res = win_uia.mouse_click(100, 100, button="invalid")
        self.assertFalse(res["ok"])

    def test_mouse_click_maps_screenshot_coordinates(self) -> None:
        with patch.object(
            win_vision,
            "_LAST_CAPTURE",
            {
                "origin_x": 100,
                "origin_y": 50,
                "scale_x": 1.5,
                "scale_y": 1.5,
            },
        ), patch.object(win_uia, "_move_cursor_physical") as mock_move, patch.object(
            win_uia, "_send_mouse_flags"
        ) as mock_send:
            res = win_uia.mouse_click(200, 100, button="middle", coordinate_space="screenshot")

        self.assertTrue(res["ok"])
        self.assertEqual((res["x"], res["y"]), (400, 200))
        mock_move.assert_called_once_with(400, 200)
        self.assertEqual(mock_send.call_count, 2)

    def test_mouse_scroll_and_drag(self) -> None:
        res_bad = win_uia.mouse_scroll(3, direction="diagonal")
        self.assertFalse(res_bad["ok"])

        with patch.object(win_uia, "_move_cursor_physical"), patch.object(
            win_uia, "_send_mouse_flags"
        ) as mock_send:
            res_scroll = win_uia.mouse_scroll(2, direction="down")
            self.assertTrue(res_scroll["ok"])
            self.assertEqual(mock_send.call_count, 2)

        with patch.object(win_uia, "_move_cursor_physical"), patch.object(
            win_uia, "_send_mouse_flags"
        ) as mock_send, patch("jarvis.tools.win_uia.ctypes.windll.user32.SetCursorPos"):
            res_drag = win_uia.mouse_drag(10, 10, 50, 50, duration_ms=60)
            self.assertTrue(res_drag["ok"])
            self.assertEqual(mock_send.call_count, 2)

    def test_vk_map_includes_function_and_apps_keys(self) -> None:
        self.assertIn("f10", win_uia.VK_MAP)
        self.assertIn("apps", win_uia.VK_MAP)

    def test_open_url_prepends_https_and_calls_webbrowser(self) -> None:
        with patch.object(win_windows.webbrowser, "open", return_value=True) as mock_open:
            res = win_windows.open_url("youtube.com")
        self.assertTrue(res["ok"])
        self.assertEqual(res["opened_url"], "https://youtube.com")
        mock_open.assert_called_once_with("https://youtube.com", new=2)

    def test_search_and_move_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            sample = base / "hello.txt"
            sample.write_text("jarvis test", encoding="utf-8")

            found = win_files_shell.search_files(str(base), "*.txt")
            self.assertTrue(found["ok"])
            self.assertEqual(found["count"], 1)

            dest = base / "sub" / "hello_moved.txt"
            moved = win_files_shell.move_or_organize_file(str(sample), str(dest))
            self.assertTrue(moved["ok"])
            self.assertTrue(dest.exists())


if __name__ == "__main__":
    unittest.main()
