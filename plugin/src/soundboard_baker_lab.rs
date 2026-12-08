//! Native two-pass bench. Capture the release bridge ports, then inject a
//! precalculated board response immediately before the unchanged rim filter.
use super::*;
use std::{
    cell::RefCell,
    fs,
    io::{BufWriter, Write},
    path::PathBuf,
};

struct Trace {
    ports: Vec<[f32; BOARD_DRIVE_POINTS]>,
    replacement: Vec<[f32; 3]>,
}

thread_local! { static TRACE: RefCell<Option<Trace>> = const { RefCell::new(None) }; }

pub(super) fn observe_frame(
    ports: &[f32; BOARD_DRIVE_POINTS],
    l: &mut f32,
    r: &mut f32,
    room: &mut f32,
) {
    TRACE.with_borrow_mut(|slot| {
        if let Some(trace) = slot {
            if !trace.replacement.is_empty() {
                let sample = trace.replacement[trace.ports.len()];
                *l += sample[0];
                *r += sample[1];
                *room += sample[2];
            }
            trace.ports.push(*ports);
        }
    });
}

fn band_weight(hz: f32) -> f32 {
    let t = ((hz - 1300.0) / 200.0).clamp(0.0, 1.0);
    1.0 - t * t * (3.0 - 2.0 * t)
}

#[test]
#[ignore = "offline Concert 275 soundboard comparison"]
fn render_soundboard_experiment() {
    const RATE: usize = 48000;
    const BLOCK: usize = 128;
    let dir = PathBuf::from(std::env::var_os("CG_BOARD_LAB_DIR").unwrap());
    let pass = std::env::var("CG_BOARD_LAB_PASS").unwrap();
    assert!(matches!(pass.as_str(), "A" | "B"));
    let frames: usize = fs::read_to_string(dir.join("frames.txt"))
        .unwrap()
        .trim()
        .parse()
        .unwrap();
    let events = fs::read_to_string(dir.join("events.txt")).unwrap();
    let events: Vec<_> = events
        .lines()
        .map(|line| {
            let v: Vec<usize> = line
                .split_whitespace()
                .map(|s| s.parse().unwrap())
                .collect();
            assert_eq!(v.len(), 4);
            (v[0], [v[1] as u8, v[2] as u8, v[3] as u8])
        })
        .collect();
    let mut piano = Box::new(ConcertGrand::default());
    assert!(piano.load_preset("concert-275"));
    // This two-pass oracle injects the baked response itself.
    piano.engine.controls.bridge = Bridge::Legacy;
    assert!(piano.prepare(RATE as f64, BLOCK as u32, 0, 2));
    let mut out = [0.0; BLOCK * 2];
    for _ in 0..100 {
        piano.process(&[], &mut out, &[], &[], BLOCK as u32, 0, 2);
    }
    assert_eq!(piano.pair_next, piano.board_count);
    let count = piano.board_count;
    let mut coefficients =
        BufWriter::new(fs::File::create(dir.join(format!("coeff-{pass}.csv"))).unwrap());
    let mut configured = Vec::new();
    for i in 0..count {
        let hz = piano.board_cold[i].omega * RATE as f32 / core::f32::consts::TAU;
        let m = &mut piano.board[i];
        let blend = band_weight(hz);
        for x in [
            hz,
            blend,
            m.a1,
            m.a2,
            m.drive,
            m.velocity,
            m.out_y[0],
            m.out_y1[0],
            m.out_y[1],
            m.out_y1[1],
            m.room_y[0],
            m.room_y[1],
        ] {
            write!(coefficients, "{x},").unwrap();
        }
        let q = m.shape_q as usize;
        for j in 0..BOARD_DRIVE_POINTS {
            let weight = m.shape_a
                + m.shape_b * piano.drive_basis_cos[q][j]
                + m.shape_c * piano.drive_basis_sin[q][j];
            write!(
                coefficients,
                "{weight}{}",
                if j + 1 == BOARD_DRIVE_POINTS {
                    "\n"
                } else {
                    ","
                }
            )
            .unwrap();
        }
        if pass == "B" {
            m.drive *= 1.0 - blend;
        }
        configured.push(m.drive.to_bits());
    }
    let mut geometry = BufWriter::new(fs::File::create(dir.join("capsules.csv")).unwrap());
    for (dist, offset) in [
        (piano.capture_distance(), CAPTURE_BRIDGE_OFFSET_M),
        (CAPTURE_REFERENCE_M, 0.0),
    ] {
        for mic in RecordingCapsule::pair(dist, offset, piano.engine.controls.width) {
            writeln!(
                geometry,
                "{},{},{},{},{},{},{},{},{}",
                mic.x,
                mic.y,
                mic.z,
                mic.axis.0,
                mic.axis.1,
                mic.axis.2,
                piano.engine.controls.mic_pattern,
                SOUND_SPEED.get(),
                piano.engine.controls.board_loss()
            )
            .unwrap();
        }
    }
    let replacement = if pass == "B" {
        let raw = fs::read(dir.join("replacement.f32")).unwrap();
        assert_eq!(raw.len(), frames * 12);
        raw.chunks_exact(12)
            .map(|row| {
                core::array::from_fn(|i| {
                    f32::from_le_bytes(row[4 * i..4 * i + 4].try_into().unwrap())
                })
            })
            .collect()
    } else {
        Vec::new()
    };
    TRACE.with_borrow_mut(|t| {
        *t = Some(Trace {
            ports: Vec::with_capacity(frames),
            replacement,
        })
    });
    let mut wav = BufWriter::new(fs::File::create(dir.join(format!("audio-{pass}.f32"))).unwrap());
    let mut next = 0;
    for at in (0..frames).step_by(BLOCK) {
        let n = BLOCK.min(frames - at);
        let mut midi = Vec::new();
        while next < events.len() && events[next].0 < at + n {
            let (frame, data) = events[next];
            midi.push(MidiEvent {
                frame: (frame - at) as u32,
                data,
                length: 3,
            });
            next += 1;
        }
        piano.process(&[], &mut out[..2 * n], &midi, &[], n as u32, 0, 2);
        for &s in &out[..2 * n] {
            assert!(s.is_finite());
            wav.write_all(&s.to_le_bytes()).unwrap();
        }
    }
    assert_eq!(next, events.len());
    assert_eq!(count, piano.board_count);
    assert!(
        piano.board[..count]
            .iter()
            .zip(configured)
            .all(|(m, drive)| m.drive.to_bits() == drive)
    );
    let trace = TRACE.with_borrow_mut(|slot| slot.take().unwrap());
    assert_eq!(trace.ports.len(), frames);
    let mut ports =
        BufWriter::new(fs::File::create(dir.join(format!("ports-{pass}.f32"))).unwrap());
    for row in trace.ports {
        for x in row {
            ports.write_all(&x.to_le_bytes()).unwrap();
        }
    }
}
