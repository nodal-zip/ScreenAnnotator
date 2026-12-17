"""Storage, configuration, real favicon fetcher with deduplication, and PNG saving."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
from PIL import Image
from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtGui import QImage, QPixmap

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"
CAPTURES_DIR = APP_DIR / "Captures"
FAVICONS_DIR = APP_DIR / "favicons"
LOG_PATH = APP_DIR / "app.log"

PRODUCT_ICON_OVERRIDES: dict[str, str] = {
    "lens.google.com": "https://www.gstatic.com/images/branding/product/2x/lens_48dp.png",
}

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,image/avif,image/webp,image/png,*/*;q=0.8",
}

DEFAULT_SITES: list[dict[str, str]] = [
    {"name": "Gemini", "url": "https://gemini.google.com"},
    {"name": "Google AI Mode", "url": "https://www.google.com/search?udm=50"},
    {"name": "Google Lens", "url": "https://lens.google.com"},
    {"name": "ChatGPT", "url": "https://chatgpt.com"},
]

DEFAULT_CONFIG: dict[str, Any] = {
    "hotkey": "ctrl+shift+a",
    "auto_save": True,
    "theme": "light",
    "fill_mode": "none",
    "last_tool": "pen",
    "last_brush": "pen",
    "last_shape": "rect",
    "last_color": "#DC2626",
    "last_width": 4,
    "recent_colors": ["#18181B", "#DC2626", "#2563EB", "#16A34A", "#D97706", "#7C3AED"],
    "sites": DEFAULT_SITES,
}


def ensure_directories() -> None:
    """Ensure Captures and favicons directories exist."""
    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    FAVICONS_DIR.mkdir(parents=True, exist_ok=True)


class ConfigManager:
    """Loads, validates, and persists config.json."""

    def __init__(self, path: Path = CONFIG_PATH) -> None:
        self.path = path
        self._lock = threading.Lock()
        self.data: dict[str, Any] = self.load()

    def load(self) -> dict[str, Any]:
        """Load configuration from disk, merging with defaults."""
        ensure_directories()
        with self._lock:
            if not self.path.exists():
                config = json.loads(json.dumps(DEFAULT_CONFIG))
                self._write_unlocked(config)
                return config
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    raise ValueError("Invalid config root")
            except Exception:
                config = json.loads(json.dumps(DEFAULT_CONFIG))
                self._write_unlocked(config)
                return config

            merged = json.loads(json.dumps(DEFAULT_CONFIG))
            for key, val in raw.items():
                if key == "sites" and isinstance(val, list):
                    valid_sites: list[dict[str, str]] = []
                    for s in val:
                        if not isinstance(s, dict) or not s.get("url"):
                            continue
                        entry: dict[str, str] = {
                            "name": str(s.get("name", "")),
                            "url": str(s["url"]),
                        }
                        if s.get("icon_path"):
                            entry["icon_path"] = str(s["icon_path"])
                        valid_sites.append(entry)
                    merged["sites"] = valid_sites
                else:
                    merged[key] = val

            if merged.get("hotkey", "").lower() in ("f10", ""):
                merged["hotkey"] = "ctrl+shift+a"
            return merged

    def _write_unlocked(self, config: dict[str, Any]) -> None:
        tmp_path = self.path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
        tmp_path.replace(self.path)

    def save(self) -> None:
        """Persist current configuration to disk."""
        with self._lock:
            self._write_unlocked(self.data)

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value
        self.save()


def extract_domain(url: str) -> str:
    """Extract normalized domain from a URL."""
    parsed = urlparse(url if "://" in url else f"https://{url}")
    host = parsed.netloc or parsed.path.split("/")[0]
    return host.lower().strip()


def _site_cache_path(url: str) -> Path:
    domain = extract_domain(url) or "site"
    safe = re.sub(r"[^a-zA-Z0-9._-]", "_", domain)
    url_hash = hashlib.sha1(url.encode("utf-8")).hexdigest()[:8]
    return FAVICONS_DIR / f"{safe}_{url_hash}.png"


def get_cached_favicon(url: str) -> Path | None:
    """Return cached favicon path if it exists and is non-empty."""
    path = _site_cache_path(url)
    if path.exists() and path.stat().st_size > 0:
        return path
    return None


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def image_visual_signature(path: Path) -> tuple[int, ...] | None:
    """Return an 8x8 downsampled RGB signature for perceptual duplicate detection."""
    try:
        with Image.open(path) as im:
            rgba = im.convert("RGBA")
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            composited = Image.alpha_composite(bg, rgba).convert("RGB")
            small = composited.resize((8, 8), Image.Resampling.BILINEAR)
            return tuple(int(c) for px in small.getdata() for c in px)
    except Exception:
        return None


def signatures_similar(sig_a: tuple[int, ...], sig_b: tuple[int, ...], threshold: float = 22.0) -> bool:
    if len(sig_a) != len(sig_b):
        return False
    mean_diff = sum(abs(a - b) for a, b in zip(sig_a, sig_b)) / len(sig_a)
    return mean_diff <= threshold


def save_custom_favicon(source_file: str, label: str) -> str:
    """Copy a user-selected icon file into favicons/ and return its path string."""
    ensure_directories()
    src = Path(source_file)
    ext = src.suffix.lower() or ".png"
    safe_stem = re.sub(r"[^a-zA-Z0-9._-]", "_", label or src.stem)[:32]
    dest = FAVICONS_DIR / f"custom_{safe_stem}_{int(time.time())}{ext}"
    shutil.copy2(src, dest)
    return str(dest)


def _extract_icon_urls_from_html(base_url: str, html: str) -> list[str]:
    """Find apple-touch-icon and icon link hrefs from page HTML."""
    candidates: list[tuple[int, str]] = []
    for match in re.finditer(r"<link\b[^>]*>", html, flags=re.IGNORECASE):
        tag = match.group(0)
        rel_m = re.search(r"""rel\s*=\s*["']([^"']+)["']""", tag, flags=re.IGNORECASE)
        href_m = re.search(r"""href\s*=\s*["']([^"']+)["']""", tag, flags=re.IGNORECASE)
        if not rel_m or not href_m:
            continue
        rel = rel_m.group(1).lower()
        href = href_m.group(1).strip()
        if not href or href.startswith("data:"):
            continue
        if "apple-touch-icon" in rel:
            candidates.append((0, urljoin(base_url, href)))
        elif "icon" in rel:
            prio = 1 if ".png" in href.lower() else 2
            candidates.append((prio, urljoin(base_url, href)))
    candidates.sort(key=lambda x: x[0])
    return [u for _, u in candidates]


class _FaviconDownloadThread(QThread):
    """Background QThread that fetches real favicons with HTML parsing + fallbacks."""

    downloaded = Signal(str, str)  # (url, local_png_path)

    def __init__(self, url: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.url = url

    def _try_image_url(self, icon_url: str) -> QImage | None:
        try:
            resp = requests.get(icon_url, headers=BROWSER_HEADERS, timeout=3.5)
            if resp.status_code == 200 and resp.content:
                img = QImage.fromData(resp.content)
                if not img.isNull() and img.width() >= 16 and img.height() >= 16:
                    return img
        except Exception:
            pass
        return None

    def run(self) -> None:
        domain = extract_domain(self.url)
        if not domain:
            return

        # 0. Official high-res product icon override (e.g. Google Lens)
        override_url = PRODUCT_ICON_OVERRIDES.get(domain)
        if override_url:
            img = self._try_image_url(override_url)
            if img is not None:
                dest = _site_cache_path(self.url)
                img.save(str(dest), "PNG")
                self.downloaded.emit(self.url, str(dest))
                return

        # 1. Try HTML <link rel="apple-touch-icon" / "icon">
        try:
            page_resp = requests.get(self.url, headers=BROWSER_HEADERS, timeout=3.5)
            if page_resp.status_code == 200 and page_resp.text:
                for icon_url in _extract_icon_urls_from_html(page_resp.url, page_resp.text)[:4]:
                    img = self._try_image_url(icon_url)
                    if img is not None:
                        dest = _site_cache_path(self.url)
                        img.save(str(dest), "PNG")
                        self.downloaded.emit(self.url, str(dest))
                        return
        except Exception:
            pass

        # 2. Fallback to Google s2 (sz=128) and DuckDuckGo ip3
        fallbacks = [
            f"https://www.google.com/s2/favicons?domain={domain}&sz=128",
            f"https://icons.duckduckgo.com/ip3/{domain}.ico",
        ]
        for fb_url in fallbacks:
            img = self._try_image_url(fb_url)
            if img is not None:
                dest = _site_cache_path(self.url)
                img.save(str(dest), "PNG")
                self.downloaded.emit(self.url, str(dest))
                return


class FaviconFetcher(QObject):
    """Fetches and deduplicates website favicons asynchronously using QThread."""

    favicon_ready = Signal(str, str)  # (site_url, local_png_path)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._in_flight: set[str] = set()
        self._threads: list[_FaviconDownloadThread] = []

    def fetch_async(self, url: str) -> None:
        """Fetch favicon for url if not already cached."""
        ensure_directories()
        cached = get_cached_favicon(url)
        if cached is not None:
            self.favicon_ready.emit(url, str(cached))
            return

        if not url or url in self._in_flight:
            return

        self._in_flight.add(url)
        worker = _FaviconDownloadThread(url, self)
        worker.downloaded.connect(self.favicon_ready.emit)
        worker.finished.connect(lambda u=url, w=worker: self._on_finished(u, w))
        self._threads.append(worker)
        worker.start()

    def _on_finished(self, url: str, worker: _FaviconDownloadThread) -> None:
        self._in_flight.discard(url)
        if worker in self._threads:
            self._threads.remove(worker)
        worker.deleteLater()


def save_capture(image: QImage | QPixmap) -> Path:
    """Save a QImage or QPixmap as a timestamped PNG in Captures/."""
    ensure_directories()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = CAPTURES_DIR / f"capture_{stamp}.png"
    counter = 1
    while dest.exists():
        dest = CAPTURES_DIR / f"capture_{stamp}_{counter}.png"
        counter += 1
    image.save(str(dest), "PNG")
    return dest
