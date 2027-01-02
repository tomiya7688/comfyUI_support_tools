# Music production

[日本語](../../creative/audio.md)

Status: proposed design, not implementation evidence. Reviewed 2026-12-31. This is a design summary; linked Japanese sections and Issues retain detailed acceptance criteria.
## #806, #811 Foundation and integration
Standalone GUI/CLI with manual editing, shared AudioProject/Track/Clip/Asset/TempoMap/Marker, nondestructive edits, waveform, trim/fade/gain/mix, undo, autosave and standard audio/MIDI exports. Optional AI adapters with rights, cost and external-send approval. Scene/emotion/event/duration/theme become AudioBrief; stable asset references, revisions, loop/cue/tempo, provenance and rights connect novels, characters, TRPG, storyboards, video, games, MMD and Your Singer.
## #807–810 Generation
BGM: genre, mood, instruments, BPM, meter, duration, intensity, intro/loop/outro, adaptive variants and optional stems; test sample-accurate loop boundaries. Effects: footsteps, environment, UI, combat, variations, batch and event links; test clipping and transients. Songs: lyrics, structure, chords, melody, key, instruments, MIDI editing, optional stems and Your Singer; lock approved sections and verify voice consent. Rhythm kit: beat/onset analysis, editable lanes/taps/holds, difficulty, offsets, judgment windows and preview; audio-clock timing, public chart JSON, tempo changes and engine export.
## #812 DAW
OSS-based independent DAW; compare at least two candidates, including Ardour, LMMS, Audacity, Tracktion Engine, JUCE and FluidSynth, under #815. Shared project/tempo/MIDI/automation/plugin state. Multitrack recording, piano roll, sequencer, mixer, EQ/effects, automation, loops, offline render and recovery. Verify VST3/LV2/CLAP and isolation before adoption. No blocking, network or AI on real-time audio thread. AI candidates require approval. Initial two audio tracks and one MIDI track; test latency, dropout, device loss, sync and export.
## #813 Score Studio
Independent notation editor; compare MuseScore, LilyPond, Verovio and music21 for editing, engraving, analysis and playback. Public score/part/staff/measure/voice/note/rest/tie/tempo/key/meter contracts. Notation, lyrics, chords, transposition, playback, PDF/SVG/MusicXML/MIDI. MIDI is not lossless notation. Explicit quantization and shared beat/event IDs; AI candidates and undo. Initial two-part eight-bar roundtrip; test tuplets, voices, meter, Japanese lyrics and recovery.
## #814 External software
Free and optional paid software integrations, including Ardour, LMMS, Audacity, MuseScore, LilyPond, OpenUtau and optional REAPER. Public API/CLI and standard WAV/FLAC/stems/MIDI/MusicXML/tempo/lyrics; native formats only after verification. Detect version and capability, protect originals, handle missing apps, maintain knowledge kits. Test one free DAW and one notation app roundtrip. External licenses are not exclusion criteria; embedded dependencies follow #815.
