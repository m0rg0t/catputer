# Catputer

An offline, endless lofi radio for **M5Stack Cardputer ADV**. The ESP32-S3 composes chords, bass, melodies and drums while an original pixel-art cat reads in a room that changes with the mood.

[Project site, audio demos and firmware downloads](https://m0rg0t.github.io/catputer/)

![Sunny room, rendered on desktop](docs/media/scene-day.gif)
![Night room, rendered on desktop](docs/media/scene.gif)

**Version 0.1.14-dev · development candidate.** The native preview and firmware share the music engine and 240 × 135 drawing code. This update moves to M5Unified 0.2.20, which fixes the order of sample pairs sent over I²S on the ESP32-S3. The old order mirrored every note to a quiet tone near 16 kHz, which was a likely cause of the high whine through the headphone jack reported in [issue #7](https://github.com/m0rg0t/catputer/issues/7). Nobody has listened to the fix on hardware yet ([details](docs/VERIFICATION.md#m5unified-0220-sample-pair-order--0114-dev)). Version 0.1.12-dev added a small plate reverb and slow, irregular tape drift. The notes are unchanged: schema-6 favorites replay the same tune, in a roomier sound. Version 0.1.11-dev rewrote the melody into repeating eight-bar phrases with ninth chords, a lazier groove and tape-style saturation. On 2026-11-11 the user ran the 0.1.12-dev build on a Cardputer ADV from the standalone full image and reported that the sound is pleasant overall, with artifacts that were already there before the reverb. That is one listening report: render timing, display and long sessions are not measured, and the M5Apps package of this version was not installed. This is an independent project, inspired by the atmosphere of cozy study radio.

## What works in this implementation

- Seeded composition with four moods: Cozy, Rainy, Night and Sunny.
- Layered openings with keys, bass and a soft groove from the first bar; related chord progressions, returning melody motifs, phrase variations, swing and automatic new sessions.
- Six selectable chord/lead tones (electric piano, felt piano, nylon guitar, vibraphone, warm pad and soft flute) plus round, upright and sub bass. These are compact synthesized interpretations.
- AUTO, 4/4, 3/4 or 6/8 meter; each session keeps one meter, and melody gates fit its bars.
- Two sound candidates behind the same composer: pure synthesis, or a hybrid using a tiny bank of instrument/drum one-shots. **Both remain available for comparison.**
- A translucent bottom strip overlays the room and displays actual activity of the seven music parts and the current musical pulse.
- An original cat with six animation poses and two built-in pixel-art rooms. Cozy and Night keep the night scene; Rainy uses daylight with rain, and Sunny uses clear daylight. Reduced/still motion and a clean scene view.
- Pause, 0–300% output volume, AUTO or manual 40–180 BPM, mood selection, next session and up to eight favorites.
- A 30/60/90-minute sleep timer with a final 30-second fade; automatic dimming after 30/60/120 seconds, with one keypress to wake. Both can be turned off.
- Built-in music and artwork need **no SD, network, account or API key**. Optional SD stores settings and favorites; without it they remain in RAM until restart.
- A native SDL preview, deterministic WAV exports, real-code screenshot exports, sample tools and a local site generator.

External SD sample/scene packs and a final production engine choice remain later milestones. The hybrid bank is generated locally during development; it contains sound sources, not prerecorded songs. ElevenLabs effects are optional development auditions and are not bundled.

**Original Cardputer: untested.** From 0.1.13-dev the same BIN also starts on the original M5Stack Cardputer instead of stopping with an error. This was done from the pinned libraries' pin tables and board detection, without a device: nobody has run it on an original Cardputer. Sound level, the matrix keyboard, the battery reading and installation are all unknown there. Start at low volume, and please [report what you find](https://github.com/m0rg0t/catputer/issues). Details are in [the verification notes](docs/VERIFICATION.md#original-cardputer--built-blind-untested).

**Bluetooth audio:** the stock ADV's ESP32-S3 supports Bluetooth LE data, but neither Classic Bluetooth/A2DP nor LE Audio. Direct pairing with Bluetooth headphones/speakers is therefore unavailable. A standalone Bluetooth **transmitter** with a 3.5 mm analog input can use the ADV's headphone output; pairing belongs to that transmitter. An on-device wireless-output selector would require a supported external audio module or a separate network bridge. See [audio-output constraints](docs/ARCHITECTURE.md#bluetooth-audio-feasibility).

## Try it on desktop

Requirements: a C++17 compiler, CMake, and optionally SDL2 for the interactive window/audio. Export and test modes work without SDL2. On macOS, `brew install cmake sdl2` provides the native dependencies.

```sh
cmake -S . -B build/cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build/cmake -j 4
ctest --test-dir build/cmake --output-on-failure
./build/cmake/lofi_native
```

For persistent desktop favorites, add `--state build/local-state.bin`. Explicit `--engine`, `--mood`, `--bpm`, `--volume`, `--meter`, `--keys`, `--lead` and `--bass` flags override saved settings. The preview starts audio immediately at a modest master volume.

| Key | Action |
| --- | --- |
| Space | Play/pause |
| `-` / `=` | Volume 0–300%, in 5% steps |
| `M` / `N` | Mood menu / next session |
| `F` / `L` | Toggle favorite / favorite list |
| `V` / `S` / `H` | Clean scene / settings / help |
| `E` | Switch synth/hybrid at the next bar |
| `I` | Choose chord, melody and bass tones, plus meter |
| `;` / `.` and `,` / `/` | Menu movement and adjustment |
| Enter / backtick or Escape | Select / back |
| Backspace | Remove selected favorite |
| Arrow keys / `Q` | Desktop menu movement / quit |

A favorite reproduces a session from its beginning with the same generation schema, parameters and bank. It does not restore the current playback position.

Open **M** to choose Cozy, Rainy, Night or Sunny. The scene follows the mood when its music takes effect at a bar boundary. Sunny uses major progressions and an AUTO tempo of 84–92 BPM; manual tempo remains available.

Open **S → BPM** to set tempo. Use `,` / `/` to adjust by 1 BPM, and Enter to switch between AUTO and manual tempo. AUTO follows the seed and mood; manual tempo stays selected across new sessions. Tempo changes take effect at the next bar while the current tune continues.

The 0–100% range and default 35% level keep their previous behavior. Above 100%, the output control now supplies progressively stronger gain: at 300%, it applies 12× core gain (6× the nominal 100% pre-gain), with a peak envelope that limits sharp transients instead of flattening the whole waveform. The percentage is an output-control scale, not an acoustic loudness multiplier. Volume changes and transitions between limiter paths ramp over 10 ms. The native player and device share this stage; the sleep fade still runs afterward.

Open **I → CHORDS / MELODY / BASS / METER** and use `,` / `/` or Enter to select sounds and meter. Changes apply at a bar boundary. AUTO chooses a meter from the seed, favoring 4/4, and holds it for the whole session. In 6/8, BPM counts the two dotted-quarter pulses per bar. Start with 4/4 for the familiar lofi groove; 3/4 has a waltz pulse and 6/8 groups its six eighth notes into two pulses.

Open **S → SLEEP** to cycle Off / 30 / 60 / 90 minutes. The final 30 seconds fade smoothly, then playback pauses. The timer counts wall-clock time even while paused, starts Off after reboot, and never changes your volume setting. Select Off to cancel; deliberately resuming with Space clears a fading or expired timer.

Open **S → AUTO DIM** for Off / 30 / 60 / 120 seconds. The default is 60 seconds, then the backlight dims to at most 10%. The first keypress only wakes the screen; press again to perform its action. The auto-dim preference is saved with SD settings.

Version 0.1.12 keeps generation schema 6 (`lofi6-` favorite codes): a favorite saved by 0.1.11-dev replays the same notes, now with the reverb and drift of this version. Schema 6 arrived in 0.1.11-dev and composes a different tune from the same seed, so favorites saved by 0.1.8-dev to 0.1.10-dev no longer replay. Save format 5 keeps its 192-byte layout; valid formats 1–4 migrate. Schema-1 to schema-5 favorites stay visible as `OLD` and removable, with replay requiring their earlier firmware. Keep an earlier state backup before downgrading: older firmware cannot read format 5.

## Compare the sound engines

Use the same seed and mood for both candidates:

```sh
./build/cmake/lofi_native --engine synth --mood cozy --seed 0xCA7CAFE \
  --wav build/audio/cozy-synth.wav --seconds 180 --meta build/audio/cozy-synth.json
./build/cmake/lofi_native --engine hybrid --mood cozy --seed 0xCA7CAFE \
  --wav build/audio/cozy-hybrid.wav --seconds 180 --meta build/audio/cozy-hybrid.json
```

Add `--meter 3/4 --keys felt --lead flute --bass upright` to audition a different combination. Tone names accepted by `--keys` and `--lead` are `epiano`, `felt`, `nylon`, `vibes`, `pad` and `flute`; bass names are `round`, `upright` and `sub`. Tone changes keep the same score when the seed, mood, tempo and meter match. Hybrid uses bundled key samples for the electric-piano tone and one-shot drums; other selected pitched tones use their procedural voices in both engines.

The event hash and count in the metadata establish whether both renders played the same score. Host render times are not ESP32 timing measurements. See [current verification](docs/VERIFICATION.md), [the engine comparison](docs/MUSIC_ENGINE.md) and [sample production](docs/SAMPLE_PRODUCTION.md).

Optional [audio-model feedback](docs/AUDIO_MODEL_REVIEW.md) sends short rendered WAV excerpts to OpenRouter during development. A four-request Gemini pilot, its limitations and a repeatable `tools/review_audio.py` command are documented there. This adds no cloud dependency to the device.

For note-level inspection of harmony and phrase development, export the same shared composer as CSV. This renders offline and never opens an audio device:

```sh
./build/cmake/lofi_native --score build/score/cozy.csv --seconds 480 --mood cozy --seed 0xCA7CAFE
python3 tools/analyze_score.py build/score/cozy.csv --output build/score/cozy-analysis.json
```

The report checks scale/chord membership and passing-note resolution, and measures register movement and structural variety. It is evidence about composition rules, not a rating of how pleasant the music sounds.

## Build for Cardputer ADV

Install PlatformIO, then:

```sh
pio run -d firmware -e lofi-adv
python3 tools/build_release.py
```

Pinned stack: espressif32 `7.0.1`, M5Unified `0.2.20`, M5GFX `0.2.27`, M5Cardputer `1.1.1`. No PSRAM is assumed. Output is mono PCM16 at 32 kHz, with twelve bounded voices, a half-rate plate reverb and fixed audio/scene storage. A post-build check enforces the conservative `0x140000` byte app profile.

For a device without M5Apps, `python3 tools/build_full_image.py` also packages a standalone whole-flash image (bootloader, partition table and application). Writing it replaces the installed launcher; see [the full-image guide](docs/INSTALL_FULL.md). It was written to one Cardputer ADV on 2026-11-11 and its owner reported that startup, music, keys and SD settings work from it; nothing was measured.

To install standalone Catputer from desktop Chrome or Edge, use the [USB installer on the project site](https://m0rg0t.github.io/catputer/#install). The browser installation still needs a physical Cardputer ADV test.

To keep your launcher and existing apps, use **M5Apps → Installer → SD** with the application BIN. Follow the [installation guide](docs/INSTALL.md), including compatibility and SD details. Build/package commands never flash the device.

## Samples, screenshots and site

Python 3 is required for the tools; media export additionally needs Pillow (`python3 -m pip install -r tools/requirements-media.txt`). Audio demo export also requires FFmpeg with the libmp3lame encoder. `render_audio.py` renders both engines with matching parameters and records WAV/MP3 hashes for the site.

```sh
python3 -m unittest discover -s tests -p 'test_*.py' -v
./build/cmake/lofi_native --shots build/screens --animation build/animation --frames 144
./build/cmake/lofi_native --mood sunny --animation build/animation-day --frames 144
python3 tools/export_media.py --day-animation build/animation-day
python3 tools/render_audio.py
# Optional finite meter/tone/gain stress matrix (requires the native build):
python3 tools/verify_music.py --seconds 30
python3 tools/build_site.py
python3 -m http.server 8080 --directory build/site
```

`python3 tools/build_web.py` compiles the same music engine to WebAssembly for a live player on the site; it needs Emscripten's `em++` (built here with 7.0.0). When `build/web` is complete, `build_site.py` adds a "Live" section with Play, mood and next-session controls. The 95 KB module plays the same PCM as the native build. The Pages workflow installs Emscripten and builds it; that workflow step has not run yet.

The [GitHub Pages workflow](.github/workflows/pages.yml) rebuilds the firmware, native screenshots, both scene animations and eight audio demos on each push to `main`, then publishes only the generated `build/site` directory. To include the USB installer in a local site build, build the ADV firmware and run `python3 tools/build_site.py --web-installer`. No audio-generation API keys are needed. See [site deployment](docs/DELIVERY.md#github-pages-deployment) for details.

The built-in bank is reproducible from [generate_samples.py](tools/generate_samples.py); [prepare_samples.py](tools/prepare_samples.py) validates and emits the flash bank. Optional ElevenLabs generation happens on the development computer using an environment key, with bounded requests and private raw outputs. It is never part of firmware playback. See the tools' `--help` and [audio asset notes](assets/audio/README.md).

The room and cat masters were created with the built-in imagegen tool, then adapted to the LCD as indexed pixel assets. [Night room and cat sources](assets/source/imagegen-v1/README.md) and [sunny room source, prompt and conversion command](assets/source/imagegen-day-v1/README.md) are included. Run `python3 tools/prepare_scene.py` for the night scene and the documented day command for the sunny scene, then rebuild. Each scene has a 240 × 135 background, six 64 × 72 sprite containers and its own 64-color palette with the same 16 UI colors. The device still uses one framebuffer; generation and conversion happen only during development.

## Project map

`firmware/src/audio` contains the shared composer and instruments; `firmware/src/ui` the pixel renderer; `firmware/src/core` the controller and bounded save format; `firmware/src/platform` the ADV audio/keyboard/SD adapter. `native` supplies SDL and offline exports. `tools` builds assets, packages and the site.

The [accepted plan](docs/PROJECT_PLAN.md), [architecture](docs/ARCHITECTURE.md), [delivery milestones](docs/DELIVERY.md) and [decisions](docs/DECISIONS.md) describe the direction. [Verification](docs/VERIFICATION.md) distinguishes implemented behavior from remaining acceptance work.

This project uses original cat/room graphics and original procedural music. Code and documentation are under the [MIT License](LICENSE); artwork and sounds are under [CC BY 4.0](LICENSE-ASSETS.md). See [sources and dependency licenses](docs/THIRD_PARTY.md).
