# csv_to_midis_all_pieces.py
# pip install pandas mido

import re
from pathlib import Path

import pandas as pd
from mido import MidiFile, MidiTrack, Message, MetaMessage, bpm2tempo

CSV_PATH = "note_events1520s.csv"
OUT_DIR = Path("midi_exports")

VOICE_COLS = ["voice_1", "voice_2", "voice_3", "voice_4"]
GROUP_COLS = ["COM", "OPR", "OTL"]

TICKS_PER_BEAT = 480
BPM = 90
VELOCITY = 80


def safe_name(x):
    x = "Unknown" if pd.isna(x) else str(x)
    x = re.sub(r"[^\w .-]+", "", x)
    x = re.sub(r"\s+", "_", x.strip())
    return x[:80] or "Unknown"


def pitch_to_midi(pitch):
    """
    Converts pitch strings like:
    C4, D4, B-3, F#4, G##4, E--5
    to MIDI numbers.
    """
    if pd.isna(pitch):
        return None

    pitch = str(pitch).strip()
    if not pitch:
        return None

    m = re.match(r"^([A-Ga-g])([#-]*)(-?\d+)$", pitch)
    if not m:
        return None

    letter, accidental, octave = m.groups()
    octave = int(octave)

    base = {
        "C": 0,
        "D": 2,
        "E": 4,
        "F": 5,
        "G": 7,
        "A": 9,
        "B": 11,
    }[letter.upper()]

    alter = accidental.count("#") - accidental.count("-")
    midi = 12 * (octave + 1) + base + alter

    return midi if 0 <= midi <= 127 else None


def offset_to_ticks(offset):
    return int(round(float(offset) * TICKS_PER_BEAT))


def make_midi(piece_df, out_path):
    piece_df = piece_df.sort_values(
        ["offset", "measure", "beat"],
        kind="mergesort",
    )

    mid = MidiFile(ticks_per_beat=TICKS_PER_BEAT)

    # One track per voice is cleaner than putting all voices on one track.
    tracks = []
    for i, voice_col in enumerate(VOICE_COLS):
        tr = MidiTrack()
        tr.append(MetaMessage("track_name", name=voice_col, time=0))
        tr.append(MetaMessage("set_tempo", tempo=bpm2tempo(BPM), time=0))
        mid.tracks.append(tr)
        tracks.append(tr)

    for voice_i, voice_col in enumerate(VOICE_COLS):
        events = []
        active_note = None
        active_start = None

        for _, row in piece_df.iterrows():
            t = offset_to_ticks(row["offset"])
            current_note = pitch_to_midi(row.get(voice_col))

            if current_note != active_note:
                if active_note is not None:
                    events.append((t, "off", active_note))

                if current_note is not None:
                    events.append((t, "on", current_note))

                active_note = current_note
                active_start = t

        # close final note
        if active_note is not None and len(piece_df):
            end_t = offset_to_ticks(piece_df.iloc[-1]["offset"]) + TICKS_PER_BEAT
            events.append((end_t, "off", active_note))

        # note_off before note_on at same time
        events.sort(key=lambda e: (e[0], 0 if e[1] == "off" else 1))

        last_t = 0
        track = tracks[voice_i]

        for t, kind, note in events:
            delta = max(0, t - last_t)
            if kind == "on":
                track.append(
                    Message(
                        "note_on",
                        note=note,
                        velocity=VELOCITY,
                        channel=voice_i,
                        time=delta,
                    )
                )
            else:
                track.append(
                    Message(
                        "note_off",
                        note=note,
                        velocity=0,
                        channel=voice_i,
                        time=delta,
                    )
                )
            last_t = t

    mid.save(out_path)


def main():
    OUT_DIR.mkdir(exist_ok=True)

    df = pd.read_csv(CSV_PATH)

    for keys, piece_df in df.groupby(GROUP_COLS, dropna=False, sort=False):
        composer, work, title = keys

        filename = "__".join(
            [
                safe_name(composer),
                safe_name(work),
                safe_name(title),
                "first4voices",
            ]
        ) + ".mid"

        out_path = OUT_DIR / filename
        make_midi(piece_df, out_path)
        print(f"Wrote {out_path}")

    print(f"Done. Files saved in {OUT_DIR.resolve()}")


if __name__ == "__main__":
    main()