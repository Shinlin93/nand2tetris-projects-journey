# Memory.hdl – Project 05

The `Memory` chip implements the whole address space of the Hack computer:
RAM, the screen memory map and the keyboard memory map.

![Memory architecture](docs/Memory_Architecture.png)

## Address space

| Address (hex)   | Size       | Device                  |
|-----------------|------------|-------------------------|
| 0x0000 – 0x3FFF | 16K (2^14) | RAM16K                  |
| 0x4000 – 0x5FFF | 8K (2^13)  | Screen                  |
| 0x6000          | 1          | Keyboard                |
| > 0x6000        | –          | Invalid                 |

## How it works

1. **Load decoder**
   - `ramLoad = load AND NOT address[14]`
   - `screenLoad = load AND address[14] AND NOT address[13]`
2. **Keyboard detection:** `keyboardSelect = address[14] AND address[13] AND NOT OR(address[0..12])`,
   which is true only at 0x6000.
3. **Memory parts:** RAM16K uses `address[0..13]`, Screen uses `address[0..12]`,
   Keyboard has no address.
4. **Output MUX (three stages)**
   - First Mux16 picks RAM or Screen with `sel = address[14]`.
   - Second Mux16 picks that result or the Keyboard with `sel = keyboardSelect`.
   - Third Mux16 forces `out = 0` for invalid addresses (> 0x6000).
5. **Invalid detection:** `invalidAddress = address[14] AND address[13] AND OR(address[0..12])`.

## Files

| File | Description |
|------|-------------|
| `Memory.hdl` | Chip implementation (passes `Memory.tst`) |
| `Memory.tst` | Official test script (needs the Keyboard GUI: hold `K`, then `Y`) |
| `Memory.cmp` | Expected output |
| `docs/Memory_Architecture.pdf` / `.docx` | Explanation guide (Bahasa Indonesia) |
| `docs/Memory_Architecture_EN.pdf` / `.docx` | Explanation guide (English) |
| `docs/Memory_Architecture.png` | One-page architecture summary |

## Testing

Open `Memory.tst` in the Hardware Simulator, select **View → Screen**, run the
script, and hold the requested keys when prompted.
