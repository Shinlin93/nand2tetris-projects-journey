# Nand2Tetris Journey

This repository contains my solutions and implementations while studying the Nand2Tetris course.

## Progress

- [x] Project 01 – Boolean Logic
- [x] Project 02 – Boolean Arithmetic
- [x] Project 03 – Sequential Logic
- [x] Project 04 – Machine Language
- [ ] Project 05 – Computer Architecture
- [ ] Project 06 – Assembler
- [ ] Project 07 – VM Translator I
- [ ] Project 08 – VM Translator II
- [ ] Project 09 – High-Level Program
- [ ] Project 10 – Compiler I
- [ ] Project 11 – Compiler II
- [ ] Project 12 – Operating System

## Repository Structure

```
01-Boolean-Logic/          Project 01 – Not, And, Or, Xor, Mux, DMux, 16-bit & multi-way gates
02-Boolean-Arithmetic/     Project 02 – HalfAdder, FullAdder, Add16, Inc16, ALU
03-Sequential-Logic/       Project 03 – Bit, Register, RAM8 … RAM16K, PC
04-Machine-Language/       Project 04 – Mult.asm, Fill.asm (+ Fill-penjelasan.txt)
05-Computer-Architecture/  Project 05 – memory/ (Memory.hdl + tests + docs)
06-Assembler/              Project 06
07-VM-Translator-Part1/    Project 07
08-VM-Translator-Part2/    Project 08
09-High-Level-Program/     Project 09
10-Compiler-Parser/        Project 10
11-Compiler-CodeGen/       Project 11
12-Operating-System/       Project 12
diagrams/                  Chip diagrams (SVG) generated from the .hdl files
```

## Diagrams

`diagrams/` contains an SVG diagram for every chip in Projects 01–03, plus
`diagrams/index.html` to browse them all on one page.

To regenerate them after changing an `.hdl` file:

```
python diagrams/generate.py
```

## Purpose

This repository documents my learning journey through computer architecture,
digital logic, assembly language, virtual machines, compilers, and operating systems.

## Course Credits

**Nand2Tetris: Building a Modern Computer from First Principles**
by Noam Nisan and Shimon Schocken, based on the book
*The Elements of Computing Systems: Building a Modern Computer from First Principles*.

Official website: https://www.nand2tetris.org

## Disclaimer

The original course materials, specifications, test scripts, and educational content
belong to Noam Nisan and Shimon Schocken.

This repository contains my personal solutions and implementations created while
following the Nand2Tetris curriculum.

## Author

Faisal Ichsan
GitHub: Shinlin93
Instagram: @faisalich
