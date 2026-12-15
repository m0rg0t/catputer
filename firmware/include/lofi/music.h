#pragma once

#include "lofi/timbre.h"

#include <cstddef>
#include <cstdint>

namespace lofi {

constexpr std::uint32_t kMusicSampleRate = 32000;
constexpr std::uint8_t kMusicVoiceCapacity = 12;
constexpr std::uint32_t kMusicSchemaVersion = 7;
constexpr std::uint8_t kFirstPlayableSchema = 6;
constexpr std::uint16_t kMusicMinBpm = 40;
constexpr std::uint16_t kMusicMaxBpm = 180;
constexpr std::size_t kMusicInstrumentCount = 7;
constexpr std::size_t kMusicMaxBarNotes = 48;
constexpr std::uint64_t kMusicNoNoteSample = UINT64_MAX;

// Append-only values encoded in favorite codes and saved settings.
enum class Mood : std::uint8_t {
    Cozy = 0,
    Rainy = 1,
    Night = 2,
    Sunny = 3,
};

constexpr std::uint8_t kMoodCount =
    static_cast<std::uint8_t>(Mood::Sunny) + 1u;

enum class SoundEngine : std::uint8_t {
    Synth = 0,
    Hybrid = 1,
};

enum class MusicMeter : std::uint8_t {
    Auto = 0,
    FourFour = 1,
    ThreeFour = 2,
    SixEight = 3,
};

// Stable indices for Diagnostics note arrays.
enum class MusicInstrument : std::uint8_t {
    Keys = 0,
    Bass = 1,
    Lead = 2,
    Kick = 3,
    Snare = 4,
    Hat = 5,
    Rim = 6,
};

enum class ArrangementSection : std::uint8_t {
    Intro = 0,
    Groove = 1,
    Melody = 2,
    Breakdown = 3,
    Return = 4,
    Outro = 5,
};

// A complete restartable favorite. Values outside their documented ranges are
// clamped by Engine; mood and soundEngine must be valid enum values.
struct Config {
    std::uint64_t seed = UINT64_C(0x4c4f464943415421);
    Mood mood = Mood::Cozy;
    SoundEngine soundEngine = SoundEngine::Synth;
    std::uint8_t volume = 78;       // 0..100
    std::uint8_t texture = 18;      // 0..100
    std::uint16_t bpm = 0;          // 0=AUTO, otherwise 40..180
    MusicMeter meter = MusicMeter::Auto;
    Tone keysTone = Tone::ElectricPiano;
    Tone leadTone = Tone::Vibraphone;
    BassTone bassTone = BassTone::Round;
    std::uint8_t schema = kMusicSchemaVersion;
};

// Resolve mood defaults before rendering. Favorites always keep concrete tones.
void applyMoodInstruments(Config& config) noexcept;
Config shuffledConfig(Config base, std::uint64_t entropy) noexcept;

struct Snapshot {
    Config config{};
    std::uint64_t transportSample = 0; // Monotonic musical clock; frozen while paused.
    std::uint64_t sessionSample = 0;
    std::uint32_t bar = 0;
    std::uint16_t bpm = 0;
    std::uint8_t meterNumerator = 4;
    std::uint8_t meterDenominator = 4;
    std::uint8_t beatsPerBar = 4;
    std::uint8_t stepsPerBar = 16;
    std::uint8_t stepsPerBeat = 4;
    std::uint16_t barPhaseQ16 = 0;
    std::uint8_t beat = 0;
    std::uint8_t sixteenth = 0;
    ArrangementSection section = ArrangementSection::Intro;
    bool paused = false;
    bool changePending = false;
    std::uint8_t activeVoices = 0;
    std::uint8_t voiceCapacity = kMusicVoiceCapacity;
    // Q15 gain currently applied only to the keys bed. Lead notes pull it
    // down smoothly to leave a little room, then it returns to unity.
    std::uint16_t keysGainQ15 = 32767;
    // Shared tape-style pitch offset of the pitched voices, in cents * 256.
    std::int16_t pitchDriftQ8 = 0;
    // Peak contribution of each MusicInstrument in the recent audio with a roughly 104 ms peak decay.
    std::uint8_t instrumentLevels[kMusicInstrumentCount]{};
    std::uint16_t recentPeak = 0;
    std::uint64_t scoreEventHash = 0;
    std::uint32_t scoreEventCount = 0;
};

struct Diagnostics {
    std::uint64_t renderedFrames = 0; // Includes silent frames rendered while paused.
    std::uint64_t transportSample = 0;
    std::uint64_t scoreEventHash = 0;
    std::uint32_t scoreEventCount = 0;
    std::uint32_t stolenVoices = 0;
    std::uint32_t droppedNoteEvents = 0;
    std::uint32_t sessionTransitions = 0;
    // Counts include notes that actually acquired a voice. firstNoteSamples
    // uses the monotonic transport clock and kMusicNoNoteSample until heard.
    std::uint32_t noteEventsByInstrument[kMusicInstrumentCount]{};
    std::uint64_t firstNoteSamples[kMusicInstrumentCount] = {
        kMusicNoNoteSample, kMusicNoNoteSample, kMusicNoNoteSample,
        kMusicNoNoteSample, kMusicNoNoteSample, kMusicNoNoteSample,
        kMusicNoNoteSample,
    };
    std::uint16_t absolutePeak = 0;
    std::uint8_t maxActiveVoices = 0;
    std::uint16_t minimumKeysGainQ15 = 32767;
};

struct ScoreNote {
    std::uint64_t startSample = 0; // Session-relative, on the 32 kHz clock.
    std::uint32_t durationSamples = 0;
    MusicInstrument instrument = MusicInstrument::Keys;
    std::uint8_t note = 0;
    std::uint8_t velocity = 0;
};

struct ScoreBar {
    std::uint64_t seed = 0;
    std::uint32_t bar = 0;
    std::uint16_t bpm = 0;
    std::uint8_t meterNumerator = 4;
    std::uint8_t meterDenominator = 4;
    std::uint8_t beatsPerBar = 4;
    std::uint8_t stepsPerBar = 16;
    std::uint8_t stepsPerBeat = 4;
    std::uint64_t barStartSample = 0;
    std::uint64_t barEndSample = 0;
    std::uint8_t keyPitchClass = 0;
    bool minor = false;
    std::uint8_t chordRoot = 0; // MIDI root in the compact bass register.
    std::uint8_t chordNotes[4]{}; // MIDI pitches of the sounding keys voicing.
    std::uint8_t noteCount = 0;
    ScoreNote notes[kMusicMaxBarNotes]{};
};

const char* moodName(Mood mood) noexcept;
const char* soundEngineName(SoundEngine engine) noexcept;
const char* meterName(MusicMeter meter) noexcept;
bool validMeter(MusicMeter meter) noexcept;
bool validBpm(std::uint16_t bpm) noexcept;
bool validConfig(const Config& config) noexcept;

class Engine {
public:
    // Keep long-lived Engine instances in static/application storage on the
    // device; the object contains its delay and reverb lines (about 34 KB) and all
    // render state.
    explicit Engine(const Config& config = Config{}) noexcept;
    ~Engine();

    Engine(const Engine&) = delete;
    Engine& operator=(const Engine&) = delete;
    Engine(Engine&&) = delete;
    Engine& operator=(Engine&&) = delete;

    // Immediate restart, intended for initialization or a stopped output path.
    void reset(const Config& config) noexcept;

    // Requests use a bounded, coalescing mailbox and take effect at the next
    // bar edge. The audio task should remain the Engine's sole owner.
    // playNow resumes and uses a short fade instead of waiting for a bar.
    bool requestConfig(const Config& config, bool playNow = false) noexcept;
    void requestNext() noexcept;
    void requestNext(std::uint64_t seed) noexcept;

    // Pause fades gently, then freezes musical transport and voice state.
    // Resume continues the same session through a fade-in.
    void pause(bool paused) noexcept;

    // Produces exactly frames of 32 kHz mono signed PCM16 without allocation.
    void render(std::int16_t* output, std::size_t frames) noexcept;

    Config config() const noexcept;
    Snapshot snapshot() const noexcept;
    Diagnostics diagnostics() const noexcept;

    // Allocation-free scheduled-score inspection for native exports and tests.
    // Call from the same sole owner as render(); this intentionally takes no lock.
    ScoreBar scoreBar() const noexcept;

    // Stable, allocation-free favorite representation:
    // lofi7-<seed>-<mood>-<engine>-<volume>-<texture>-<bpm>-<meter>-<keys>-<lead>-<bass>
    static constexpr std::size_t kFavoriteCodeCapacity = 80;
    std::size_t writeFavoriteCode(char* output, std::size_t capacity) const noexcept;
    static bool parseFavoriteCode(const char* text, Config& output) noexcept;

private:
    struct Impl;
    static constexpr std::size_t kStorageBytes = 34816;
    alignas(std::max_align_t) std::uint8_t storage_[kStorageBytes];

    Impl& impl() noexcept;
    const Impl& impl() const noexcept;
};

} // namespace lofi
