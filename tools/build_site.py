#!/usr/bin/env python3
"""Build the static Catputer project showcase.

The builder copies a small, explicit public allowlist into ``build/site`` and
writes a static HTML page. The optional USB installer loads pinned ESP Web
Tools on request. Missing renders/audio never become placeholder downloads.
Screenshots and the scene animation come from ``tools/export_media.py`` and
remain labeled as desktop evidence until the physical ADV has been tested.
"""

from __future__ import annotations

import argparse
import datetime as datetime_module
import hashlib
import html
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any, Iterable
from urllib.parse import quote, urlsplit
import zipfile
try:
    from .build_full_image import BOOTLOADER_OFFSET, build_full_image
    from .build_release import music_profile, read_version
except ImportError:
    from build_full_image import BOOTLOADER_OFFSET, build_full_image
    from build_release import music_profile, read_version


ROOT = Path(__file__).resolve().parents[1]
MEDIA_ROOT = ROOT / "docs/media"
OUTPUT_ROOT = ROOT / "build/site"
REPOSITORY_URL = "https://github.com/m0rg0t/catputer"
ESP_WEB_TOOLS_URL = "https://cdn.jsdelivr.net/npm/esp-web-tools@10.4.0/dist/web/install-button.js"

PUBLIC_DOCS = (
    "README.md",
    "docs/INSTALL.md",
    "docs/INSTALL_FULL.md",
    "docs/VERIFICATION.md",
    "docs/THIRD_PARTY.md",
    "docs/EXPERIENCE.md",
    "docs/DELIVERY.md",
    "docs/ARCHITECTURE.md",
    "docs/MUSIC_ENGINE.md",
)
AUDIO_SPECS = (
    ("cozy", "Cozy"),
    ("rainy", "Rainy"),
    ("night", "Night"),
    ("sunny", "Sunny"),
)
ENGINES = (
    ("synth", "Synth"),
    ("hybrid", "Hybrid"),
)
# The live player is published only when tools/build_web.py produced all of it.
PLAYER_FILES = ("catputer.wasm", "worklet.js", "player.js")
PLAYER_MOODS = ("Cozy", "Rainy", "Night", "Sunny")
PLAYER_PARTS = ("Keys", "Bass", "Lead", "Kick", "Snare", "Hat", "Rim")
# A release is copied only when it uses one of these explicitly reviewed names.
# No arbitrary file under dist can enter the public output.
def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(128 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_revision() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "uncommitted"
    return result.stdout.strip() or "uncommitted"


def ensure_inside(path: Path, parent: Path) -> Path:
    path = path.resolve()
    parent = parent.resolve()
    try:
        path.relative_to(parent)
    except ValueError as error:
        raise ValueError(f"path escapes allowed root: {path}") from error
    return path


def copy_allowed(source: Path, destination: Path, source_root: Path) -> str:
    source = ensure_inside(source, source_root)
    if not source.is_file():
        raise FileNotFoundError(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return destination.relative_to(OUTPUT_ROOT).as_posix()


def read_manifest(media_root: Path) -> dict[str, Any]:
    path = ensure_inside(media_root / "media-manifest.json", media_root)
    if not path.is_file():
        raise FileNotFoundError(f"{path} is missing; run tools/export_media.py first")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"invalid media manifest {path}: {error}") from error
    if manifest.get("schema_version") != 1:
        raise ValueError(f"unsupported media manifest schema in {path}")
    screens = manifest.get("screens")
    if not isinstance(screens, list) or not screens:
        raise ValueError("media manifest has no screenshots")
    return manifest


def public_screens(media_root: Path, output_root: Path, manifest: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for raw in manifest["screens"]:
        if not raw.get("public", True):
            continue
        identifier = str(raw.get("id", ""))
        native = str(raw.get("native_png", ""))
        scaled = str(raw.get("scaled_png", ""))
        if not identifier or not native or not scaled:
            raise ValueError("public screenshot entry has missing paths")
        native_source = ensure_inside(media_root / native, media_root)
        scaled_source = ensure_inside(media_root / scaled, media_root)
        if sha256_file(native_source) != raw.get("native_sha256") or sha256_file(scaled_source) != raw.get("scaled_sha256"):
            raise ValueError(f"screenshot hash mismatch: {identifier}; export media again")
        native_output = output_root / "media" / native
        scaled_output = output_root / "media" / scaled
        copy_allowed(native_source, native_output, media_root)
        copy_allowed(scaled_source, scaled_output, media_root)
        result.append(
            {
                "id": identifier,
                "label": str(raw.get("label", identifier.title())),
                "native": native_output.relative_to(output_root).as_posix(),
                "scaled": scaled_output.relative_to(output_root).as_posix(),
                "desktop_render": bool(raw.get("desktop_render", True)),
                "hardware_verified": bool(raw.get("hardware_verified", False)),
                "source_sha256": raw.get("source_sha256"),
            }
        )
    if not result:
        raise ValueError("media manifest has no public screenshots")
    return result


def copy_common_media(media_root: Path, output_root: Path, manifest: dict[str, Any]) -> dict[str, str]:
    contact = str(manifest.get("contact_sheet", {}).get("path", "contact-sheet.png"))
    animation = str(manifest.get("animation", {}).get("gif", "scene.gif"))
    contact_source = ensure_inside(media_root / contact, media_root)
    animation_source = ensure_inside(media_root / animation, media_root)
    if sha256_file(contact_source) != manifest["contact_sheet"].get("sha256") or sha256_file(animation_source) != manifest["animation"].get("sha256"):
        raise ValueError("contact sheet or animation hash mismatch; export media again")
    copied = {
        "contact_sheet": copy_allowed(contact_source, output_root / "media" / contact, media_root),
        "animation": copy_allowed(animation_source, output_root / "media" / animation, media_root),
    }
    if "day_animation" in manifest:
        daytime = manifest["day_animation"]
        day_source = ensure_inside(media_root / str(daytime["gif"]), media_root)
        if sha256_file(day_source) != daytime.get("sha256"):
            raise ValueError("daytime animation hash mismatch; export media again")
        copied["day_animation"] = copy_allowed(day_source, output_root / "media" / day_source.name, media_root)
    # Do not copy the source manifest verbatim: it includes private/scripted
    # scenarios.  A filtered manifest is written after all public assets are
    # selected.
    return copied


def find_field(value: Any, keys: tuple[str, ...]) -> str | None:
    if isinstance(value, dict):
        for key in keys:
            if key in value and value[key] not in (None, ""):
                return str(value[key])
        for child in value.values():
            found = find_field(child, keys)
            if found is not None:
                return found
    elif isinstance(value, list):
        for child in value:
            found = find_field(child, keys)
            if found is not None:
                return found
    return None


def parse_favorite_seed(value: Any) -> str | None:
    if isinstance(value, dict):
        favorite_code = value.get("favorite_code")
        if isinstance(favorite_code, str):
            legacy = re.fullmatch(r"lofi[1-3]-[0-9a-fA-F]{16}-[0-2]-[0-1]-[0-9]{1,3}-[0-9]{1,3}(?:-[0-9]{1,3})?", favorite_code)
            current = re.fullmatch(r"lofi[4-7]-[0-9a-fA-F]{16}-[0-3]-[0-1]-[0-9]{1,3}-[0-9]{1,3}-[0-9]{1,3}-[0-3]-[0-5]-[0-5]-[0-2]", favorite_code)
            if legacy or current:
                parts = favorite_code.split("-")
                if parts[0] == "lofi4" and int(parts[2]) > 2:
                    return None
                tempo_ok = (len(parts) == 6 or 40 <= int(parts[6]) <= 180
                            or (current and int(parts[6]) == 0))
                if int(parts[4]) <= 100 and int(parts[5]) <= 100 and tempo_ok:
                    return parts[1].upper()
        for child in value.values():
            found = parse_favorite_seed(child)
            if found is not None:
                return found
    elif isinstance(value, list):
        for child in value:
            found = parse_favorite_seed(child)
            if found is not None:
                return found
    return None


def read_audio_metadata(root: Path, mood: str, engine: str) -> dict[str, Any] | None:
    candidates = (
        root / "build/audio" / f"{mood}-{engine}.json",
        root / "build/audio" / f"{mood}-{engine}.meta.json",
        root / "build/audio" / f"{mood}.json",
        root / "build/audio/audio-manifest.json",
        root / "build/audio/manifest.json",
    )
    for candidate in candidates:
        if not candidate.is_file():
            continue
        try:
            return json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
    return None


def audio_seed(root: Path, mood: str, engine: str) -> str | None:
    metadata = read_audio_metadata(root, mood, engine)
    if metadata is None:
        return None
    favorite_seed = parse_favorite_seed(metadata)
    if favorite_seed is not None:
        return favorite_seed
    value = find_field(metadata, ("matched_seed", "music_seed", "session_seed", "seed"))
    return value.upper() if value is not None else None


def copy_audio(root: Path, output_root: Path) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for mood, mood_label in AUDIO_SPECS:
        pair: dict[str, Any] = {"mood": mood, "label": mood_label, "engines": []}
        for engine, engine_label in ENGINES:
            source = root / "build/audio" / f"{mood}-{engine}.mp3"
            entry: dict[str, Any] = {
                "engine": engine,
                "label": engine_label,
                "source": source.relative_to(root).as_posix(),
                "available": source.is_file(),
                "seed": audio_seed(root, mood, engine),
            }
            metadata = read_audio_metadata(root, mood, engine)
            if source.is_file():
                metadata_path = root / "build/audio" / f"{mood}-{engine}.json"
                if not metadata_path.is_file():
                    raise ValueError(f"Missing per-engine audio metadata: {metadata_path}")
                metadata = json.loads(metadata_path.read_text())
                current_schema = music_profile(root)["generation_schema"]
                if (metadata.get("version") != read_version(root)
                    or metadata.get("generation_schema") != current_schema
                    or metadata.get("mood", "").lower() != mood
                    or metadata.get("engine", "").lower() != engine
                    or parse_favorite_seed(metadata) is None
                    or not str(metadata.get("favorite_code", "")).startswith(f"lofi{current_schema}-")
                    or metadata.get("sample_rate") != 32000
                    or type(metadata.get("frames")) is not int or metadata["frames"] <= 0
                    or metadata.get("mp3_sha256") != sha256_file(source)
                    or not metadata.get("score_hash")):
                    raise ValueError(f"Stale or unbound audio demo: {source}; run tools/render_audio.py")
            entry["favorite_code"] = find_field(metadata, ("favorite_code",)) if metadata is not None else None
            entry["score_hash"] = find_field(metadata, ("score_hash",)) if metadata is not None else None
            entry["generation_schema"] = find_field(metadata, ("generation_schema",)) if metadata is not None else None
            for field in ("meter", "meter_mode", "keys_tone", "lead_tone", "bass_tone"):
                entry[field] = metadata.get(field) if metadata is not None else None
            entry["frames"] = metadata.get("frames") if metadata is not None else None
            entry["sample_rate"] = metadata.get("sample_rate") if metadata is not None else None
            if source.is_file():
                entry["sha256"] = sha256_file(source)
                output = output_root / "audio" / f"{source.stem}-{entry['sha256'][:12]}{source.suffix}"
                entry["path"] = copy_allowed(source, output, root)
                entry["bytes"] = source.stat().st_size
            pair["engines"].append(entry)
        pair["both_available"] = all(entry["available"] for entry in pair["engines"])
        seeds = [entry["seed"] for entry in pair["engines"]]
        score_hashes = [entry["score_hash"] for entry in pair["engines"]]
        pair["matched_seed"] = (
            seeds[0]
            if pair["both_available"]
            and seeds[0] is not None
            and seeds[0] == seeds[1]
            and score_hashes[0] is not None
            and score_hashes[0] == score_hashes[1]
            and pair["engines"][0]["generation_schema"] == pair["engines"][1]["generation_schema"]
            and pair["engines"][0]["frames"] == pair["engines"][1]["frames"]
            and pair["engines"][0]["sample_rate"] == pair["engines"][1]["sample_rate"]
            else None
        )
        pair["matched_score_hash"] = (
            score_hashes[0]
            if pair["matched_seed"] is not None
            else None
        )
        if pair["both_available"] and pair["matched_seed"] is None:
            raise ValueError(f"Audio pair does not share a seed, score and duration: {mood}")
        result.append(pair)
    return result


def copy_docs(root: Path, output_root: Path) -> list[str]:
    copied: list[str] = []
    revision = git_revision()
    for relative in PUBLIC_DOCS:
        source = ensure_inside(root / relative, root)
        if not source.is_file():
            continue
        destination = output_root / "source" / relative
        copied.append(copy_allowed(source, destination, root))
        # Keep links usable without publishing the rest of the source tree.
        # These selected documents use ordinary inline Markdown links/images.
        def repository_link(match: re.Match[str]) -> str:
            prefix, target, suffix = match.groups()
            parts = urlsplit(target)
            if parts.scheme or parts.netloc or not parts.path:
                return match.group(0)
            linked = ensure_inside(source.parent / parts.path, root)
            if not linked.is_file():
                raise ValueError(f"broken document link in {relative}: {target}")
            path = quote(linked.relative_to(root).as_posix())
            base = (f"https://raw.githubusercontent.com/m0rg0t/catputer/{revision}"
                    if prefix.startswith("!") else f"{REPOSITORY_URL}/blob/{revision}")
            fragment = f"#{parts.fragment}" if parts.fragment else ""
            return f"{prefix}{base}/{path}{fragment}{suffix}"
        destination.write_text(
            re.sub(r"(!?\[[^\]\n]*\]\()([^()\s]+)(\))", repository_link,
                   source.read_text(encoding="utf-8")), encoding="utf-8")
    return copied


def release_name(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value or value.startswith("/") or "\\" in value:
        raise ValueError(f"invalid release {field}")
    path = Path(value)
    if any(part in ("", ".", "..") for part in path.parts) or path.as_posix() != value:
        raise ValueError(f"unsafe release {field}: {value!r}")
    return value


def release_file_record(source: Path, destination: Path, source_root: Path, name: str) -> dict[str, Any]:
    return {
        "name": name,
        "path": copy_allowed(source, destination, source_root),
        "sha256": sha256_file(source),
        "bytes": source.stat().st_size,
    }


def copy_release(root: Path, output_root: Path) -> list[dict[str, Any]]:
    """Copy only a validated release selected by dist/latest.json.

    A same-named BIN in ``dist`` is not enough evidence for a download.  The
    canonical latest manifest identifies the version directory and archive;
    every file it declares is checked against both the directory and the ZIP
    before any public copy is made.
    """
    dist = root / "dist"
    latest_path = dist / "latest.json"
    if not latest_path.is_file():
        return []
    try:
        latest = json.loads(latest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"invalid dist/latest.json: {error}") from error
    directory_name = release_name(latest.get("directory"), "directory")
    archive_name = release_name(latest.get("archive"), "archive")
    files = latest.get("files")
    if not isinstance(files, dict) or not files:
        raise ValueError("dist/latest.json has no canonical files map")
    directory = ensure_inside(dist / directory_name, dist)
    archive = ensure_inside(dist / archive_name, dist)
    if not directory.is_dir() or not archive.is_file():
        raise ValueError("dist/latest.json points to a missing release directory or archive")
    expected_archive_sha = latest.get("archive_sha256")
    if not isinstance(expected_archive_sha, str) or sha256_file(archive) != expected_archive_sha:
        raise ValueError("release archive SHA-256 does not match dist/latest.json")

    declared: list[tuple[str, Path, bytes]] = []
    for raw_name, raw_info in files.items():
        name = release_name(raw_name, "file name")
        if not isinstance(raw_info, dict):
            raise ValueError(f"release file record is not an object: {name}")
        source = ensure_inside(directory / name, directory)
        if not source.is_file():
            raise ValueError(f"release manifest file is missing: {name}")
        data = source.read_bytes()
        if raw_info.get("bytes") != len(data) or raw_info.get("sha256") != hashlib.sha256(data).hexdigest():
            raise ValueError(f"release manifest hash/size mismatch: {name}")
        declared.append((name, source, data))

    try:
        with zipfile.ZipFile(archive) as package:
            expected = set(files) | {"manifest.json", "SHA256SUMS"}
            if len(package.namelist()) != len(expected) or set(package.namelist()) != expected:
                raise ValueError("release archive has unexpected or duplicate files")
            for name, _source, data in declared:
                try:
                    packed = package.read(name)
                except KeyError as error:
                    raise ValueError(f"release archive is missing {name}") from error
                if packed != data:
                    raise ValueError(f"release archive content mismatch: {name}")
    except zipfile.BadZipFile as error:
        raise ValueError(f"invalid release archive: {archive}") from error

    result = [
        release_file_record(latest_path, output_root / "downloads" / "latest.json", dist, "latest.json"),
        release_file_record(archive, output_root / "downloads" / archive_name, dist, archive_name),
    ]
    for name, source, _data in declared:
        if name.lower().endswith(".bin"):
            result.append(
                release_file_record(
                    source,
                    output_root / "downloads" / directory_name / name,
                    dist,
                    f"{directory_name}/{name}",
                )
            )
    return result


def copy_player(root: Path, output_root: Path) -> list[str]:
    """Publish the WebAssembly player if a complete build exists, else nothing."""
    source_root = root / "build/web"
    sources = [source_root / name for name in PLAYER_FILES]
    if not all(source.is_file() for source in sources):
        return []
    return [copy_allowed(source, output_root / "player" / source.name, root) for source in sources]


def publish_web_installer(root: Path, output_root: Path) -> dict[str, str]:
    archive, full_image = build_full_image(root)
    filename = f"{archive.stem}.bin"
    source = ensure_inside(archive.with_suffix("") / filename, root / "dist")
    sha256 = sha256_file(source)
    if sha256 != full_image["files"][filename]["sha256"]:
        raise ValueError("Standalone firmware SHA-256 mismatch")

    directory = output_root / "firmware" / sha256[:16]
    image_path = directory / filename
    copy_allowed(source, image_path, root / "dist")
    manifest_path = directory / "manifest.json"
    manifest_path.write_text(json.dumps({
        "name": "Catputer Standalone",
        "version": full_image["version"],
        "new_install_prompt_erase": True,
        "new_install_improv_wait_time": 0,
        "builds": [{"chipFamily": "ESP32-S3", "parts": [{"path": filename, "offset": BOOTLOADER_OFFSET}]}],
    }, indent=2) + "\n", encoding="utf-8")
    return {
        "manifest": manifest_path.relative_to(output_root).as_posix(),
        "image": image_path.relative_to(output_root).as_posix(),
        "sha256": sha256,
        "version": full_image["version"],
    }


def render_web_installer(installer: dict[str, str], revision: str) -> str:
    return f"""<article class="panel" id="web-install">
      <h3>Install over USB</h3>
      <p>Standalone firmware {html.escape(installer['version'])} for M5Stack Cardputer ADV. The browser installation still needs a hardware test.</p>
      <p class="install-warning"><strong>This replaces the current firmware and launcher.</strong>
        Installed apps and data in internal flash may be lost. To keep M5Apps, use the SD installation.</p>
      <ol>
        <li>Open this page in desktop Chrome or Edge.</li>
        <li>Switch the Cardputer ADV off. Hold <strong>G0</strong>, connect a USB-C data cable to your computer, then release G0.</li>
        <li>Select <strong>Connect and install</strong>, choose the device port and follow the prompts.
          Leave <strong>Erase device</strong> unchecked. Restart the device if Catputer does not start automatically.</li>
      </ol>
      <div id="usb-controls" hidden>
        <label class="usb-consent"><input type="checkbox" id="allow-standalone" autocomplete="off"> I want to replace the firmware on my Cardputer ADV.</label>
        <esp-web-install-button manifest="{html.escape(installer['manifest'])}">
          <button class="button primary" type="button" slot="activate" disabled>Connect and install</button>
        </esp-web-install-button>
      </div>
      <p id="usb-status" role="status" hidden></p>
      <noscript><p>Enable JavaScript for USB installation, or use the full image below.</p></noscript>
      <p><a href="{html.escape(installer['image'])}" download>Download full image</a> ·
        <a href="{REPOSITORY_URL}/blob/{revision}/docs/INSTALL_FULL.md">Manual install and recovery</a></p>
      <details class="firmware-hash"><summary>Full image SHA-256</summary><code>{installer['sha256']}</code></details>
      <script type="module">
        const controls = document.querySelector('#usb-controls');
        const consent = document.querySelector('#allow-standalone');
        const connect = controls.querySelector('button');
        const status = document.querySelector('#usb-status');

        function showStatus(text) {{
          status.textContent = text;
          status.hidden = !text;
        }}

        if (!window.isSecureContext || !('serial' in navigator) || /Android|iPhone|iPad/.test(navigator.userAgent)) {{
          showStatus('USB installation requires desktop Chrome or Edge on HTTPS or localhost.');
        }} else {{
          controls.hidden = false;
          consent.checked = false;
          consent.addEventListener('change', async () => {{
            connect.disabled = true;
            if (!consent.checked) return;
            if (!customElements.get('esp-web-install-button')) {{
              showStatus('Loading USB installer…');
              try {{
                await import('{ESP_WEB_TOOLS_URL}');
              }} catch {{
                showStatus('The USB installer could not load. Reload the page or use the full image below.');
                return;
              }}
            }}
            showStatus('');
            connect.disabled = !consent.checked;
          }});
        }}
      </script>
    </article>"""


def render_player(player_files: list[str]) -> str:
    if not player_files:
        return ""
    moods = "".join(
        f'<button class="button" type="button" data-mood="{index}" aria-pressed="false">{name}</button>'
        for index, name in enumerate(PLAYER_MOODS)
    )
    levels = "".join(
        f'<div class="live-level"><i data-live="level"></i>{name}</div>' for name in PLAYER_PARTS
    )
    return (
        '<section id="live"><div class="wrap"><div class="section-intro"><div><div class="eyebrow">Live in your browser</div>'
        '<h2>Let it compose right now.</h2></div><p>This runs the same composer and mixer as the device, compiled to WebAssembly. '
        'Every session is new and nothing is prerecorded. It is browser audio, not a recording of the Cardputer speaker.</p></div>'
        '<div class="live" id="live-player" data-base="player/">'
        '<div class="live-row"><button class="button primary" type="button" data-live="play">Play</button>'
        '<button class="button" type="button" data-live="next" disabled>Next session</button></div>'
        f'<div class="live-row" role="group" aria-label="Mood">{moods}</div>'
        f'<div class="live-row live-levels" aria-hidden="true">{levels}</div>'
        '<p class="live-status" data-live="status" aria-live="polite">Press Play to start. Mood and next-session changes arrive at the next bar.</p>'
        '</div></div></section>'
    )


def evidence_badge() -> str:
    return '<span class="badge">DESKTOP RENDER · HARDWARE UNVERIFIED</span>'


def render_gallery(screens: list[dict[str, Any]]) -> str:
    cards: list[str] = []
    for screen in screens:
        label = html.escape(screen["label"])
        native = html.escape(screen["native"])
        scaled = html.escape(screen["scaled"])
        cards.append(
            "<figure class=\"shot\">"
            f"<a href=\"{scaled}\" data-shot data-label=\"{label}\"><img loading=\"lazy\" src=\"{native}\" alt=\"{label} desktop render at 240 by 135 pixels\"></a>"
            f"<figcaption><strong>{label}</strong><span>240×135 · desktop render · hardware unverified</span></figcaption>"
            "</figure>"
        )
    return "\n".join(cards)


def render_audio(audio_pairs: list[dict[str, Any]]) -> str:
    sections: list[str] = []
    for pair in audio_pairs:
        cards: list[str] = []
        if pair["matched_seed"] is not None and pair.get("matched_score_hash") is not None:
            seed_note = (
                f"Matched seed {html.escape(str(pair['matched_seed']))} · "
                f"event hash {html.escape(str(pair['matched_score_hash']))}"
            )
        elif pair["both_available"]:
            seed_note = "A/B pair · seed metadata unavailable"
        else:
            seed_note = "Matched-seed A/B slots · optional host renders"
        for engine in pair["engines"]:
            label = html.escape(engine["label"])
            if engine["available"]:
                path = html.escape(engine["path"])
                duration = engine["frames"] / engine["sample_rate"]
                duration_label = f'{int(duration) // 60}:{int(duration) % 60:02d}'
                details = " · ".join(str(engine[field]) for field in ("meter", "keys_tone", "lead_tone", "bass_tone") if engine.get(field))
                control = f'<p class="muted">{html.escape(details)}</p>'
                control += f'<audio class="audio-hidden" preload="none" src="{path}" data-duration="{duration}"></audio><button class="button play-audio" type="button" aria-label="Play {html.escape(pair["label"])} {label}">Play</button> <span class="audio-time" aria-live="off">0:00 / {duration_label}</span><p><a href="{path}" download>Download MP3</a> · host render</p>'
            else:
                control = '<span class="missing">Optional MP3 not present in this checkout</span>'
            cards.append(
                f'<div class="audio-card"><div class="audio-label">{label}</div>{control}</div>'
            )
        sections.append(
            f'<article class="audio-pair"><div class="pair-head"><h3>{html.escape(pair["label"])} mood</h3><span>{seed_note}</span></div><div class="audio-grid">{"".join(cards)}</div></article>'
        )
    return "\n".join(sections)


def render_releases(releases: list[dict[str, Any]]) -> str:
    if not releases:
        return '<p class="muted">No release files are present. Build and verify a device package before adding a download.</p>'
    items: list[str] = []
    for release in releases:
        name = html.escape(release["name"])
        path = html.escape(release["path"])
        items.append(f'<a class="download" href="{path}"><strong>{name}</strong><span>{release["bytes"]:,} bytes · SHA-256 {html.escape(release["sha256"][:12])}…</span></a>')
    return "".join(items)


STYLE = r"""
:root { color-scheme: dark; --ink:#08101c; --panel:#101d2c; --panel2:#17283b; --line:#2e4961; --cream:#f6dfb2; --muted:#9bb0c2; --cyan:#70c0c1; --gold:#f2b857; --orange:#d77e4b; --leaf:#84b790; }
* { box-sizing:border-box; }
html { scroll-behavior:smooth; }
body { margin:0; background:radial-gradient(circle at 80% -10%, #213b4e 0, transparent 34rem), var(--ink); color:var(--cream); font:16px/1.55 ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }
a { color:var(--cyan); text-decoration:none; }
a:hover { color:#b0e4da; }
.wrap { max-width:1160px; margin:auto; padding:0 24px; }
header { position:sticky; top:0; z-index:4; background:rgba(8,16,28,.9); border-bottom:1px solid rgba(112,192,193,.22); backdrop-filter:blur(14px); }
nav { min-height:60px; display:flex; align-items:center; justify-content:space-between; gap:20px; }
.wordmark { letter-spacing:.15em; text-transform:uppercase; font-size:.82rem; color:var(--gold); }
nav ul { display:flex; gap:18px; list-style:none; padding:0; margin:0; font-size:.82rem; }
main { overflow:hidden; }
.hero { display:grid; grid-template-columns:1.05fr .95fr; gap:34px; align-items:center; padding:74px 0 52px; }
.eyebrow { color:var(--cyan); text-transform:uppercase; letter-spacing:.17em; font-size:.72rem; font-weight:700; }
h1 { font-size:clamp(2.5rem,7vw,5.4rem); line-height:.96; letter-spacing:-.07em; margin:14px 0 20px; max-width:8ch; }
h2 { font-size:clamp(1.8rem,4vw,3rem); line-height:1.06; letter-spacing:-.04em; margin:0 0 14px; }
h3 { margin:0; font-size:1rem; }
.lead { color:#c2d0d6; font-size:1.1rem; max-width:38rem; }
.badge { display:inline-flex; border:1px solid rgba(242,184,87,.55); background:rgba(242,184,87,.09); color:var(--gold); padding:6px 10px; border-radius:999px; font-size:.68rem; letter-spacing:.1em; font-weight:700; }
.hero-actions { display:flex; gap:10px; flex-wrap:wrap; margin-top:24px; }
.button { display:inline-flex; align-items:center; justify-content:center; border:1px solid var(--line); border-radius:8px; padding:10px 15px; color:var(--cream); background:var(--panel); font-weight:700; font-size:.88rem; }
.button.primary { background:var(--orange); border-color:var(--orange); color:#1a1010; }
.hero-frame { border:1px solid var(--line); padding:10px; background:#0b1624; box-shadow:12px 12px 0 rgba(17,34,50,.72); }
.hero-frame img { display:block; width:100%; image-rendering:pixelated; }
.caption { color:var(--muted); font-size:.75rem; margin:10px 2px 0; }
section { padding:72px 0; border-top:1px solid rgba(112,192,193,.15); }
.section-intro { display:flex; align-items:end; justify-content:space-between; gap:20px; margin-bottom:22px; }
.section-intro p { color:var(--muted); max-width:42rem; margin:0; }
.media-strip { display:grid; grid-template-columns:1.25fr .75fr; gap:18px; }
.scene-loops { display:grid; align-content:start; gap:18px; }
.media-card { border:1px solid var(--line); background:rgba(16,29,44,.84); padding:12px; }
.media-card img { width:100%; display:block; image-rendering:pixelated; }
.media-card .caption { margin-bottom:0; }
.gallery { display:grid; grid-template-columns:repeat(3,1fr); gap:14px; }
.shot { margin:0; background:var(--panel); border:1px solid var(--line); padding:8px; }
.shot a { display:block; background:#08101c; }
.shot img { width:100%; aspect-ratio:16/9; display:block; image-rendering:pixelated; }
.shot figcaption { display:flex; justify-content:space-between; gap:8px; padding:8px 2px 2px; font-size:.78rem; }
.shot figcaption span { color:var(--muted); text-align:right; font-size:.68rem; }
.audio-pair { border:1px solid var(--line); background:rgba(16,29,44,.74); padding:16px; margin:12px 0; }
.pair-head { display:flex; justify-content:space-between; align-items:baseline; gap:12px; margin-bottom:12px; }
.pair-head span, .audio-card small { color:var(--muted); font-size:.73rem; }
.audio-grid { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
.audio-card { background:var(--panel2); padding:12px; min-height:84px; }
.audio-label { color:var(--gold); font-weight:700; margin-bottom:8px; }
audio.audio-hidden { display:none; }
.audio-time {font-variant-numeric:tabular-nums;color:var(--muted);font-size:.8rem;}
.audio-card p {margin:8px 0 0;font-size:.8rem;}
.live { border:1px solid var(--line); background:rgba(16,29,44,.74); padding:18px; }
.live-row { display:flex; flex-wrap:wrap; gap:10px; align-items:center; }
.live-row + .live-row { margin-top:14px; }
.live button[aria-pressed="true"] { background:var(--gold); border-color:var(--gold); color:#1a1010; }
.live button:disabled { opacity:.5; }
.live-status { color:var(--muted); font-size:.85rem; font-variant-numeric:tabular-nums; min-height:1.4em; overflow-wrap:anywhere; }
.live-levels { display:flex; gap:8px; align-items:flex-end; height:56px; }
.live-level { flex:1; max-width:44px; text-align:center; font-size:.62rem; color:var(--muted); }
.live-level i { display:block; height:40px; background:var(--cyan); transform:scaleY(.04); transform-origin:bottom; transition:transform .1s linear; }
@media (prefers-reduced-motion:reduce) { .live-level i { transition:none; } }
.missing { display:block; color:var(--muted); font-size:.78rem; padding:8px 0; }
.controls { display:grid; grid-template-columns:repeat(2,1fr); gap:12px; }
.control { display:grid; grid-template-columns:58px 1fr; gap:14px; align-items:center; background:var(--panel); border:1px solid var(--line); padding:13px; }
kbd { display:inline-flex; justify-content:center; min-width:42px; padding:7px 5px; border:1px solid #527089; background:#0b1726; color:var(--gold); font-weight:800; border-radius:5px; font-size:.8rem; }
.control span { color:#c6d2d5; font-size:.9rem; }
.columns { display:grid; grid-template-columns:1fr 1fr; gap:18px; }
.panel { border:1px solid var(--line); background:rgba(16,29,44,.76); padding:20px; }
.panel p { color:var(--muted); }
.panel ol { margin:14px 0 0; padding-left:20px; color:#c9d2d5; }
.panel li + li { margin-top:8px; }
#install { scroll-margin-top:85px; }
.panel .install-warning { border-left:3px solid var(--orange); padding-left:12px; color:var(--cream); }
.usb-consent { display:flex; align-items:baseline; gap:8px; margin:16px 0 10px; color:#c9d2d5; }
.usb-consent input { accent-color:var(--orange); }
#web-install button:disabled { opacity:.5; }
.firmware-hash { font-size:.85rem; overflow-wrap:anywhere; }
.build-details { margin-top:18px; }
.downloads { display:grid; gap:8px; margin-top:12px; }
.download { display:flex; justify-content:space-between; gap:18px; border:1px solid var(--line); background:var(--panel2); padding:11px 13px; color:var(--cream); }
.download span { color:var(--muted); font-size:.72rem; }
.muted { color:var(--muted); }
footer { border-top:1px solid rgba(112,192,193,.18); color:var(--muted); padding:32px 0 48px; font-size:.8rem; }
dialog { border:1px solid var(--line); background:var(--ink); color:var(--cream); padding:10px; max-width:min(94vw,760px); }
dialog::backdrop { background:rgba(0,0,0,.76); }
dialog img { display:block; width:100%; image-rendering:pixelated; }
dialog button { margin-top:8px; background:var(--panel2); color:var(--cream); border:1px solid var(--line); border-radius:5px; padding:7px 10px; }
@media (max-width:820px) { .hero,.media-strip,.columns { grid-template-columns:1fr; } .gallery { grid-template-columns:repeat(2,1fr); } }
@media (max-width:540px) { .wrap { padding:0 15px; } nav { flex-wrap:wrap; gap:8px 12px; padding:12px 0; } nav ul { gap:9px; font-size:.7rem; } .hero { padding-top:48px; } .gallery,.controls,.audio-grid { grid-template-columns:1fr; } .shot figcaption { display:block; } .shot figcaption span { display:block; text-align:left; margin-top:3px; } .pair-head { display:block; } }
"""


def render_index(
    output_root: Path,
    manifest: dict[str, Any],
    screens: list[dict[str, Any]],
    copied_media: dict[str, str],
    audio_pairs: list[dict[str, Any]],
    releases: list[dict[str, Any]],
    copied_docs: list[str],
    player_files: list[str] | None = None,
    web_installer: dict[str, str] | None = None,
) -> str:
    hero = screens[0]
    hero_image = html.escape(hero["native"])
    contact = html.escape(copied_media["contact_sheet"])
    animation = html.escape(copied_media["animation"])
    day_animation = html.escape(copied_media.get("day_animation", ""))
    day_card = f'<div class="media-card"><img src="{day_animation}" alt="Sunny daytime room animated by the shared renderer"><p class="caption">Sunny day · 12 FPS native renderer capture · no rain.</p></div>' if day_animation else ''
    revision = html.escape(str(manifest.get("source_revision", "uncommitted")))
    generated = html.escape(str(manifest.get("generated_utc", "unknown")))
    public_manifest = {
        "schema_version": 1,
        "site_source_revision": revision,
        "media_generated_utc": generated,
        "hardware_verified": False,
        "screens": screens,
        "contact_sheet": copied_media["contact_sheet"],
        "animation": copied_media["animation"],
        "day_animation": copied_media.get("day_animation"),
        "audio": audio_pairs,
        "release_files": releases,
    }
    (output_root / "media" / "media-manifest.json").write_text(
        json.dumps(public_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    gallery = render_gallery(screens)
    audio_html = render_audio(audio_pairs)
    player_html = render_player(player_files or [])
    player_nav = '<li><a href="#live">Live</a></li>' if player_html else ''
    player_script = '<script src="player/player.js" defer></script>' if player_html else ''
    release_html = render_releases(releases)
    source_revision = git_revision()
    installer_html = render_web_installer(web_installer, source_revision) if web_installer else ''
    installer_link = '<a class="button" href="#install">Install on Cardputer ADV</a>' if web_installer else ''
    install_layout = ' class="columns"' if web_installer else ''
    docs_html = " · ".join(
        f'<a href="{REPOSITORY_URL}/blob/{source_revision}/{html.escape(path.removeprefix("source/"))}">{html.escape(Path(path).name)}</a>' for path in copied_docs
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Catputer · Offline lofi radio for Cardputer ADV</title>
  <meta name="description" content="An offline lofi radio and original pixel-art room for the M5Stack Cardputer ADV.">
  <style>{STYLE}</style>
</head>
<body>
  <header><div class="wrap"><nav><a class="wordmark" href="#top">Catputer</a><ul><li><a href="#scene">Scene</a></li>{player_nav}<li><a href="#audio">Audio</a></li><li><a href="#controls">Controls</a></li><li><a href="#install">Install</a></li><li><a href="https://github.com/m0rg0t/catputer">GitHub</a></li></ul></nav></div></header>
  <main id="top">
    <div class="wrap"><section class="hero" style="border-top:0">
      <div><div class="eyebrow">Cardputer ADV · offline radio</div><h1>A small room for slow days and long nights.</h1><p class="lead">Catputer composes a quiet stream on the device while an original pixel-art cat reads beside the window. Four moods bring warm daylight or a rainy night to the built-in 240 × 135 room. No network or SD card is needed to play.</p>{evidence_badge()}<div class="hero-actions"><a class="button primary" href="#scene">See the room</a><a class="button" href="#controls">Learn the keys</a>{installer_link}</div></div>
      <div class="hero-frame"><img src="{hero_image}" alt="{html.escape(hero['label'])} desktop render at 240 by 135 pixels"><div class="caption">{html.escape(hero['label'])} · native renderer capture · 240×135 · physical display unverified</div></div>
    </section></div>
    <section id="scene"><div class="wrap"><div class="section-intro"><div><div class="eyebrow">Shared renderer evidence</div><h2>Rain, light, and a cat with a pulse.</h2></div><p>The screenshots use the same drawing code compiled for the native preview. They are desktop renders, shown at the device’s native size and an integer nearest-neighbour scale.</p></div>
      <p class="muted">Cozy and Night keep the night room. Rainy brings daylight with rain; Sunny brings clear skies and brighter major-key music. The room changes when the new mood becomes audible.</p>
      <div class="media-strip"><article class="media-card"><img src="{contact}" alt="Labeled contact sheet of public native renderer scenarios"><p class="caption">Public scenario contact sheet · scripted states from the native renderer · hardware unverified.</p></article><div class="scene-loops"><article class="media-card"><img src="{animation}" alt="Animated night room GIF from the shared renderer"><p class="caption">Night room · 12 FPS native renderer capture.</p></article>{day_card}</div></div>
      <details style="margin-top:18px"><summary>Explore all {len(screens)} screen states</summary><div class="gallery">{gallery}</div></details>
    </div></section>
    {player_html}
    <section id="audio"><div class="wrap"><div class="section-intro"><div><div class="eyebrow">Matched listening tests</div><h2>Two engines, one mood.</h2></div><p>Hear the same composition through two instrument engines. Choose a mood, play a sample, then compare its warmth and rhythm with the other version.</p></div>{audio_html}</div></section>
    <section id="controls"><div class="wrap"><div class="section-intro"><div><div class="eyebrow">Keyboard map</div><h2>Quiet controls stay close.</h2></div><p>Essential actions are one key away, with menus using Enter/Esc and comma, period, slash navigation.</p></div><div class="controls">
      <div class="control"><kbd>SPACE</kbd><span>Play or pause with a short fade.</span></div><div class="control"><kbd>- / =</kbd><span>Volume 0–300%; stronger upper range with controlled peaks.</span></div><div class="control"><kbd>N</kbd><span>Request the next session at the next musical boundary.</span></div><div class="control"><kbd>R</kbd><span>Play a fresh seed with random instruments, mood, engine and meter.</span></div><div class="control"><kbd>M</kbd><span>Choose a mood.</span></div><div class="control"><kbd>F</kbd><span>Toggle the current session favorite.</span></div><div class="control"><kbd>L</kbd><span>Open favorite sessions.</span></div><div class="control"><kbd>V</kbd><span>Toggle the clean scene view.</span></div><div class="control"><kbd>S</kbd><span>Set BPM, volume, sleep timer, automatic dimming and motion.</span></div><div class="control"><kbd>I</kbd><span>Choose mood-based or manual instruments and set the meter.</span></div><div class="control"><kbd>E</kbd><span>Compare synth and hybrid engines.</span></div><div class="control"><kbd>H</kbd><span>Open the on-device key guide.</span></div><div class="control"><kbd>ENTER / ESC</kbd><span>Confirm a menu choice or go back.</span></div>
    </div><p class="muted">S → SLEEP: Off / 30 / 60 / 90 minutes, with a final 30-second fade to pause. S → AUTO DIM: Off / 30 / 60 / 120 seconds. The first keypress wakes the screen without changing playback.</p></div></section>
    <section id="install"><div class="wrap">
      <div class="section-intro"><h2>Install Catputer</h2><p>Development firmware for M5Stack Cardputer ADV. The original Cardputer remains untested.</p></div>
      <div{install_layout}>{installer_html}<article class="panel"><h3>Install with M5Apps</h3><p>To keep your launcher and installed apps, copy the app BIN onto your SD card and open <strong>M5Apps → Installer → SD</strong>.</p><p><a href="{REPOSITORY_URL}/blob/{source_revision}/docs/INSTALL.md">M5Apps installation guide</a></p><div class="downloads">{release_html}</div></article></div>
      <details class="panel build-details"><summary>Build the desktop preview</summary><ol><li>Build the C++17 native target using the README commands.</li><li>Run the native renderer to create <code>build/screens/*.ppm</code> and <code>build/animation/*.ppm</code>.</li><li>Run <code>python tools/export_media.py</code> with Pillow to create the public PNG/GIF evidence.</li><li>Run <code>python tools/build_site.py</code> to regenerate this page.</li></ol><p>Source revision <code>{revision}</code><br>Media evidence generated <code>{generated}</code></p></details>
    </div></section>
    <section><div class="wrap"><div class="section-intro"><div><div class="eyebrow">Source notes</div><h2>Made to be explored.</h2></div><p>Original room and cat artwork was created with imagegen, then adapted to the LCD palette. Every scene shown here is captured from the shared renderer. This showcase uses local assets without external fonts or tracking scripts.</p></div><div class="panel"><p>Selected project documents: {docs_html or '<span class="muted">none copied</span>'}</p><p class="muted">The native captures are not a hardware certification. Current results and remaining device checks are in VERIFICATION.md.</p></div></div></section>
  </main>
  <footer><div class="wrap">Catputer · an offline lofi radio for Cardputer ADV · <a href="https://github.com/m0rg0t/catputer">Explore the source on GitHub</a></div></footer>
  <dialog id="lightbox"><img alt=""><button type="button">Close</button></dialog>
  <script>
    const box = document.querySelector('#lightbox');
    const image = box.querySelector('img');
    document.querySelectorAll('[data-shot]').forEach(link => link.addEventListener('click', event => {{
      event.preventDefault(); image.src = link.href; image.alt = link.dataset.label || 'Renderer screenshot'; box.showModal();
    }}));
    const formatTime = seconds => `${{Math.floor(seconds / 60)}}:${{String(Math.floor(seconds % 60)).padStart(2, '0')}}`;
    document.querySelectorAll('.audio-card').forEach(card => {{
      const player = card.querySelector('audio'), button = card.querySelector('.play-audio');
      if (!player || !button) return;
      const playLabel = button.getAttribute('aria-label');
      button.addEventListener('click', async () => {{
        if (!player.paused) {{ player.pause(); return; }}
        try {{ await player.play(); }} catch (error) {{ button.textContent = 'Use MP3 download'; }}
      }});
      player.addEventListener('play', () => {{ document.querySelectorAll('audio').forEach(other => {{ if (other !== player) other.pause(); }}); button.textContent = 'Pause'; button.setAttribute('aria-label', playLabel.replace('Play ', 'Pause ')); }});
      player.addEventListener('pause', () => {{ button.textContent = 'Play'; button.setAttribute('aria-label', playLabel); }});
      player.addEventListener('timeupdate', () => card.querySelector('.audio-time').textContent = `${{formatTime(player.currentTime)}} / ${{formatTime(Number.isFinite(player.duration) ? player.duration : Number(player.dataset.duration))}}`);
    }});
    box.querySelector('button').addEventListener('click', () => box.close());
    box.addEventListener('click', event => {{ if (event.target === box) box.close(); }});
  </script>
  {player_script}
</body>
</html>
"""


def build_site(media_root: Path, output_root: Path, *, with_web_installer: bool = False) -> dict[str, Any]:
    media_root = media_root.resolve()
    output_root = output_root.resolve()
    build_root = (ROOT / "build").resolve()
    if not output_root.is_relative_to(build_root) or output_root == build_root:
        raise ValueError("site output must be a dedicated directory beneath project build/")
    if output_root.exists() and any(output_root.iterdir()) and not (output_root / "site-manifest.json").is_file():
        raise ValueError("refusing to replace an existing directory without a site manifest")
    manifest = read_manifest(media_root)
    if output_root.exists():
        shutil.rmtree(output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    screens = public_screens(media_root, output_root, manifest)
    copied_media = copy_common_media(media_root, output_root, manifest)
    audio_pairs = copy_audio(ROOT, output_root)
    copied_docs = copy_docs(ROOT, output_root)
    releases = copy_release(ROOT, output_root)
    player_files = copy_player(ROOT, output_root)
    web_installer = publish_web_installer(ROOT, output_root) if with_web_installer else None
    index = render_index(output_root, manifest, screens, copied_media, audio_pairs, releases, copied_docs, player_files, web_installer)
    (output_root / "index.html").write_text(index, encoding="utf-8")
    site_manifest = {
        "schema_version": 1,
        "generated_utc": datetime_module.datetime.now(datetime_module.timezone.utc).replace(microsecond=0).isoformat(),
        "source_revision": git_revision(),
        "hardware_verified": False,
        "media_source_manifest": "docs/media/media-manifest.json",
        "public_files": {
            "index": "index.html",
            "media": list(copied_media.values()) + ["media/media-manifest.json"]
            + [item["native"] for item in screens]
            + [item["scaled"] for item in screens],
            "audio": [entry["path"] for pair in audio_pairs for entry in pair["engines"] if entry.get("available")],
            "player": player_files,
            "web_installer": [web_installer["manifest"], web_installer["image"]] if web_installer else [],
            "source_docs": copied_docs,
            "release_files": [entry["path"] for entry in releases],
        },
    }
    (output_root / "site-manifest.json").write_text(
        json.dumps(site_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return site_manifest


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media-dir", type=Path, default=MEDIA_ROOT, help="export_media.py output directory")
    parser.add_argument("--output", type=Path, default=OUTPUT_ROOT, help="ignored static output directory")
    parser.add_argument("--web-installer", action="store_true", help="build and publish a standalone USB installer from the ADV firmware build")
    return parser.parse_args(list(argv) if argv is not None else None)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        manifest = build_site(args.media_dir, args.output, with_web_installer=args.web_installer)
    except (OSError, ValueError) as error:
        print(f"build_site.py: {error}", file=sys.stderr)
        return 1
    print(f"built {manifest['public_files']['index']} and {len(manifest['public_files']['media'])} media files in {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
