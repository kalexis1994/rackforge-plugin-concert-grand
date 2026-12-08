//! Factory-baked, mass-normalised soundboard modes. Each row is frequency,
//! 16 signed bridge samples and a signed 40 x 28 surface for the receiver.
use super::*;

const NX: usize = 40;
const NY: usize = 28;
const HEADER: usize = 20; // X/Y spans, last bass key, grid origin relative to long-bridge midpoint.
const ROW: usize = 17 * 4 + 2 * NX * NY;
const FORCE_GAIN: f32 = 87.29314; // same internal-force calibration as the straight/curved B pilot
const STATE_TAG: u32 = 0x4252_4700;

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
#[repr(u8)]
pub(super) enum Bridge {
    Legacy,
    Concert275,
    Concert308,
    Concert280,
    Concert274,
    Concert227,
    Salon211,
    Parlour185,
    Baby150,
    Upright52,
    UprightStudio,
    Fortepiano,
}

impl Bridge {
    #[cfg(feature = "bridge-mobility-decay")]
    pub(super) fn partial_load(self, note: u8, hz: f32, shared_decay_time: f32) -> f32 {
        if hz >= 1500.0 {
            return 1.0;
        }
        const BINS: usize = 800;
        let table: &[u8; 88 * BINS] = match self {
            Self::Concert274 => include_bytes!("bridges/concert274-decay.bin"),
            Self::Concert275 => include_bytes!("bridges/concert275-decay.bin"),
            _ => return 1.0,
        };
        let offset = (note.clamp(21, 108) - 21) as usize * BINS;
        let bin = (128.0 * log2f(hz.max(20.0) / 20.0)).clamp(0.0, (BINS - 2) as f32);
        let i = bin as usize;
        let a = table[offset + i] as f32;
        let b = table[offset + i + 1] as f32;
        let load = 0.5 + (a + (b - a) * (bin - i as f32)) / 170.0;
        // Both fitted times contain shared_decay_time. Undo its inverse in
        // the bridge rate only as the structural mobility takes over.
        1.0 + (1.0 - upper_weight(hz)) * (load * shared_decay_time - 1.0)
    }

    pub(super) fn word(self) -> u32 {
        STATE_TAG | self as u32
    }

    pub(super) fn from_word(word: u32) -> Option<Self> {
        use Bridge::*;
        [
            Legacy,
            Concert275,
            Concert308,
            Concert280,
            Concert274,
            Concert227,
            Salon211,
            Parlour185,
            Baby150,
            Upright52,
            UprightStudio,
            Fortepiano,
        ]
        .into_iter()
        .find(|bridge| bridge.word() == word)
    }

    fn split(self) -> Option<u8> {
        let bytes = self.data().get(8..12)?;
        let key = u32::from_le_bytes(bytes.try_into().ok()?);
        (key != 0).then_some(key as u8)
    }

    // Each split bank stores four bass stations followed by twelve treble
    // stations. A string at the scale break lands on its own bridge endpoint.
    pub(super) fn drive_position(self, note: u8, position: f32) -> f32 {
        match self.split() {
            Some(split) if note <= split => {
                3.0 * note.saturating_sub(LOW_NOTE) as f32 / (split - LOW_NOTE) as f32
            }
            Some(split) => 4.0 + 11.0 * (note.min(108) - split - 1) as f32 / (107 - split) as f32,
            None => position.clamp(0.0, 1.0) * (BOARD_DRIVE_POINTS - 1) as f32,
        }
    }

    pub(super) fn key_fraction(self, station: usize) -> f32 {
        match self.split() {
            Some(split) if station < 4 => (split - LOW_NOTE) as f32 * station as f32 / (3.0 * 87.0),
            Some(split) => {
                ((split + 1 - LOW_NOTE) as f32 + (107 - split) as f32 * (station - 4) as f32 / 11.0)
                    / 87.0
            }
            None => station as f32 / (BOARD_DRIVE_POINTS - 1) as f32,
        }
    }

    #[cfg(test)]
    pub(super) fn baked_modes(self) -> usize {
        (self.data().len() - HEADER) / ROW
    }

    fn data(self) -> &'static [u8] {
        match self {
            Self::Legacy => &[],
            Self::Concert275 => include_bytes!("bridges/concert275.bin"),
            Self::Concert308 => include_bytes!("bridges/concert308.bin"),
            Self::Concert280 => include_bytes!("bridges/concert280.bin"),
            Self::Concert274 => include_bytes!("bridges/concert274.bin"),
            Self::Concert227 => include_bytes!("bridges/concert227.bin"),
            Self::Salon211 => include_bytes!("bridges/salon211.bin"),
            Self::Parlour185 => include_bytes!("bridges/parlour185.bin"),
            Self::Baby150 => include_bytes!("bridges/baby150.bin"),
            Self::Upright52 => include_bytes!("bridges/upright52.bin"),
            Self::UprightStudio => include_bytes!("bridges/uprightstudio.bin"),
            Self::Fortepiano => include_bytes!("bridges/fortepiano.bin"),
        }
    }
}

fn scalar(bytes: &[u8], offset: usize) -> f32 {
    f32::from_le_bytes(bytes[offset..offset + 4].try_into().unwrap())
}

pub(super) fn upper_weight(hz: f32) -> f32 {
    let t = ((hz - 1300.0) / 200.0).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

impl ConcertGrand {
    pub(super) fn tune_structural_modes(&mut self, ceiling: f32, loss: f32) -> usize {
        let bridge = self.engine.controls.bridge;
        let changed = self.active_bridge != bridge;
        self.active_bridge = bridge;
        if changed {
            self.board.fill(BoardMode::default());
        }
        let data = bridge.data();
        if data.is_empty() {
            return 0;
        }
        let rate = self.engine.sample_rate;
        let mut count = 0;
        for row in data[HEADER..].chunks_exact(ROW) {
            let hz = scalar(row, 0);
            if hz >= ceiling {
                break;
            }
            let omega = core::f32::consts::TAU * hz;
            let alpha = 0.5 * loss * omega;
            let damped = sqrtf(omega * omega - alpha * alpha);
            let radius = expf(-alpha / rate);
            let (sin, cos) = sincosf(damped / rate);
            let m = &mut self.board[count];
            m.a1 = 2.0 * radius * cos;
            m.a2 = -radius * radius;
            m.drive = FORCE_GAIN * (1.0 - upper_weight(hz)) * radius * sin / damped;
            m.velocity = 1.0;
            self.bridge_ports[count] = core::array::from_fn(|j| scalar(row, 4 + 4 * j));
            self.board_cold[count] = BoardCold {
                omega: omega / rate,
                pan_left: 0.5,
                pan_right: 0.5,
                ..BoardCold::default()
            };
            count += 1;
        }
        count
    }

    pub(super) fn structural_pair(
        &mut self,
        index: usize,
        capsules: [RecordingCapsule; 2],
        reference: [RecordingCapsule; 2],
        pattern: f32,
        speed: f32,
    ) {
        let data = self.active_bridge.data();
        let (length, width) = (scalar(data, 0), scalar(data, 4));
        let (x_origin, y_origin) = (scalar(data, 12), scalar(data, 16));
        let upright = matches!(
            self.active_bridge,
            Bridge::Upright52 | Bridge::UprightStudio
        );
        let offset = HEADER + ROW * index + 17 * 4;
        let surface = &data[offset..offset + 2 * NX * NY];
        let omega = self.board_cold[index].omega;
        let k = omega * self.engine.sample_rate / speed;
        let centre = (0.0, 0.0, 0.0);
        let mut gains = [(0., 0.); 4];
        let mut floor = 0.0;
        let origins = [
            capsules[0].path(centre, pattern).0,
            reference[0].path(centre, pattern).0,
        ];
        for (j, bytes) in surface.as_chunks::<2>().0.iter().enumerate() {
            let shape = i16::from_le_bytes(*bytes) as f32;
            let x = ((j / NY) as f32 + 0.5) * length / NX as f32 + x_origin;
            let y = ((j % NY) as f32 + 0.5) * width / NY as f32 + y_origin;
            let point = if upright { (x, 0., y) } else { (x, y, 0.) };
            for (m, mic) in [capsules[0], capsules[1], reference[0], reference[1]]
                .into_iter()
                .enumerate()
            {
                let (range, response) = mic.path(point, pattern);
                let (sin, cos) = sincosf(-k * (range - origins[m / 2]));
                let weight = shape * response / range;
                gains[m].0 += weight * cos;
                gains[m].1 += weight * sin;
                if m >= 2 {
                    floor += weight.abs();
                }
            }
        }
        let power = gains[2..].iter().map(|(r, i)| r * r + i * i).sum::<f32>();
        let scale = core::f32::consts::FRAC_1_SQRT_2 / sqrtf(power).max(0.015 * floor).max(1e-20);
        for g in &mut gains {
            g.0 *= scale;
            g.1 *= scale;
        }
        self.board[index].set_pair(
            [gains[0], gains[1]],
            (gains[2].0 + gains[3].0, gains[2].1 + gains[3].1),
            omega,
        );
    }
}

#[cfg(test)]
mod geometry_tests {
    use super::*;

    #[test]
    fn string_forces_stay_on_their_bridge_and_upper_modes_use_keyboard_position() {
        for bridge in [
            Bridge::Concert274,
            Bridge::Concert275,
            Bridge::Baby150,
            Bridge::Fortepiano,
            Bridge::Legacy,
        ] {
            for note in LOW_NOTE..=108 {
                let key = (note - LOW_NOTE) as f32 / 87.;
                let along = bridge.drive_position(note, key);
                let left = (along as usize).min(BOARD_DRIVE_POINTS - 2);
                let fraction = along - left as f32;
                let reconstructed = bridge.key_fraction(left) * (1. - fraction)
                    + bridge.key_fraction(left + 1) * fraction;
                assert!((reconstructed - key).abs() < 1e-6);
                if let Some(split) = bridge.split() {
                    assert!(if note <= split {
                        along <= 3.
                    } else {
                        along >= 4.
                    });
                }
            }
        }
        assert_eq!(Bridge::Concert274.drive_position(40, 0.), 3.);
        assert_eq!(Bridge::Concert274.drive_position(41, 0.), 4.);
    }
}
