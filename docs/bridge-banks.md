# Factory soundboard banks

The 17 factory programs select 11 structural banks. Both Walter tunings share
the fortepiano bank. Concert, Mellow, Bright
and Intimate share the Concert 275 structure. Studio Upright and Player Upright
share one upright structure. Geometry persists through knob edits, state restore
and sample-rate changes. Old sessions without a bridge ID retain their previous
statistical board until a factory program is selected.

The offline model solves transverse bending on the acoustic outline. Bridge
supports, ribs and cutoff bars add line mass and directional bending stiffness.
The plate and microphone projection use the same signed eigenfunctions.
Dimensions, data provenance, numerical checks and limits for each piano are
documented in [the geometry register](geometry-banks.md).

Run from the repository root with Python, NumPy and SciPy 1.15 or newer:

```sh
python tools/bake-instrument-bridges.py
python tools/bake-bridge-decay.py
python tools/test_soundboard_geometry.py
```

Use `--instrument concert274` to bake one profile. Use `--cells 80 --output <directory>`
for a refinement study without overwriting factory assets. Limiting BLAS threads
(e.g. `OPENBLAS_NUM_THREADS=2`) is helpful for the sparse eigensolve.

Each binary starts with a 20-byte little-endian header: two float32 spans in
metres, a uint32 last bass MIDI key (zero for a single bridge), then two float32
coordinates of the surface grid's lower corner relative to the arc-length
midpoint of the long bridge. Each row contains one float32 frequency in Hz,
16 float32 mass-normalized bridge projections, and a signed 40 × 28 int16
surface grid stored with the second axis varying fastest. Cells outside the
outline are zero. Within each mode the surface is normalized by its peak.
The receiver integrates both microphones and normalizes against a reference
pair; it represents relative spatial response rather than absolute radiated power.

Two-bridge banks have four bass stations and twelve long-bridge stations.
Note interpolation stays on its own branch. One-bridge banks use all sixteen
in sequence. Uprights place the surface in the vertical plane. The runtime
applies the current damping and sample rate, and blends the structural modes
into the statistical upper bank between 1.3 and 1.5 kHz. The structural
eigensolve runs exclusively at bake time.

The 274 and 275 banks also supply a per-key decay table. Regenerate both decay
tables after rebaking either structural bank because they share a mobility
reference. At note-on the engine uses the partial frequency to look up the
real part of the driving-point mobility at the string support (baked at the
factory loss factor of 0.023). A bounded empirical mapping scales the rate
of energy transfer through the bridge. Its contribution fades out between
1.3 and 1.5 kHz. Programs sharing the 275 bank inherit this response.
