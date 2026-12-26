# Concert Grand for RackForge

![Concert Grand piano with an open lid and a black lacquer finish](plugin/package/branding/banner.png)

Concert Grand is a physically modeled acoustic piano for RackForge. It has 17 factory voicings, from concert and parlour grands to uprights and a Viennese fortepiano. You can shape the piano, move the virtual microphones, and save your own voicings from the PLAY panel.

## Get playing

Concert Grand comes bundled with RackForge Standard. [Download RackForge](https://github.com/kalexis1994/rackforge/releases/latest)

To install or update the piano separately, download `RF-Concert-Grand.rfplugin` and choose **Install plugin** in RackForge's Plugin Manager. [Download Concert Grand](https://github.com/kalexis1994/rackforge-plugin-concert-grand/releases/latest)

1. Open **PLAY** and choose **RF - Concert Grand**.
2. Play from a MIDI keyboard or RackForge's **Touch Controller**.
3. A new instance starts on **Concert 275**. Click the brass nameplate to browse voicings or use the arrows to step through them.
4. In RackForge Standard 0.1.43 or later, open **FX / Effects** to see **RF-Reverb** on **Warm Hall** (RF-Reverb 0.2.0 or later). PLAY adds it when the piano has no recorded chain. Bypass it to hear the piano and its microphones on their own. A saved chain keeps your settings. [Play in the browser](https://kalexis1994.github.io/rackforge/)

## How the piano responds

The piano generates each note as you play. A soft strike sounds rounder, while a harder strike brings out a brighter attack. The soundboard gives the vibrating strings their body. On damped notes, releasing the key brings the damper back onto the strings. Hold the sustain pedal and the notes ring on, with other strings resonating in response.

| Pedal | What you hear |
| --- | --- |
| **Sustain** (MIDI CC 64) | Lets notes keep ringing after you release the keys. A continuous pedal lets you use half-pedaling to shorten the ring gradually. |
| **Sostenuto** (MIDI CC 66) | Holds the notes you were already playing when you pressed the pedal. Notes played afterward release normally when sustain is up. |
| **Soft / una corda** (MIDI CC 67) | Softens the attack and changes the tone of notes you strike while the pedal is down. |

## Choose a voicing

| Family | Factory programs | What to listen for |
| --- | --- | --- |
| Concert grands | **Concert 275**, **Concert 274**, **Concert 280**, **Concert 308**, **Concert 227** | Compare 275 and 274 on a held chord. Their different bridges and soundboards affect how individual partials fade. The 308 has the longest scale, the 227 a shorter semi-concert scale. |
| Alternative voicings | **Concert Grand**, **Mellow Grand**, **Bright Grand**, **Intimate Grand** | These share the 275 structure. Compare hammer attack, decay and microphone perspective on the same phrase. |
| Smaller grands | **Salon 211**, **Parlour 185**, **Baby 150** | A descending bass line brings out the progressively shorter scales. |
| Uprights | **Upright 132**, **Upright 114**, **Player Upright** | The taller upright gives its bass strings more length. The 114 has a close, dry perspective. Player Upright uses the 114 structure with harder hammers and wider unison tuning. |
| Viennese fortepiano | **Walter 440**, **Walter 430** | Both use leather hammer contact, plain bass strings and three strings per note across the modeled six-octave historical compass. Their reference pitches are A4 = 440 and 430 Hz. |

## SMALL on a controller

Home starts with a side view of the grand piano. Moving the lid changes the
drawing. Use the middle two display buttons to browse Grand, Action, Strings,
Dampers, Mics, Hall, Attack and Noise. Turn the encoder to select a setting,
press to edit and use Back to return to the same panel. On the KeyLab, Prog
opens the illustrated program browser. Strings includes A4 when the installed
engine exposes reference pitch.

## Inside the model

Small tuning differences within a unison produce beating as the note rings. String forces drive the bridge, and the soundboard modes and virtual microphone positions determine what reaches the stereo output. The piano generates this signal in real time.

The factory programs use eleven precalculated structural banks. Bridge paths, ribs and plate geometry affect the spatial shapes of the lower soundboard modes. The engine blends these into its statistical upper-frequency model between 1.3 and 1.5 kHz. The 274 and 275 also use local bridge mobility to shape partial decay. The 274 draws on published Steinway D geometry and string supports. Several other banks use construction data and estimated internal dimensions. [Model and bank format](docs/bridge-banks.md) · [Geometry and sources](docs/geometry-banks.md)

## Shape and save your sound

| Panel | Controls to start with |
| --- | --- |
| **Sound** | Use **Brightness** to set the tone, **Dynamics** to shape the response to your touch, **Decay** to adjust the length of the ring, and **Level** to set the piano's output. |
| **Room & Microphones** | Adjust **Mic Distance**, **Stereo Width**, and **Ambience Level** to move from a close perspective to a roomier sound. **Lid** changes how open the piano sounds. |
| **Action & Noises** | Balance the sounds of the moving keys, note releases, and pedals with **Action Noise**, **Release Noise**, and **Pedal Noise**. |

Use **Reference Pitch (A4)** in **Sound** to tune between 400 and 466 Hz in 0.1 Hz steps.

Choose **+ Save current** in **Voicings**, give your sound a name, and confirm. It appears under **Saved** in the nameplate selector alongside the factory voicings.

## License

Concert Grand is available under the GNU GPL v2 or later. [License](LICENSE) and [third-party notices](NOTICE.md).
