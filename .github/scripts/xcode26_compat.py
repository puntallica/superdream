#!/usr/bin/env python3
"""Apply minimal Xcode 26 SDK compatibility shims when iOS SDK < 27.1."""
from __future__ import annotations

import argparse
import os
import re
from pathlib import Path

HINGE_FILES = [
    "ios/Console/Library/HoloShelf.swift",
    "ios/Console/Library/Library.swift",
    "ios/Console/Enhancements.swift",
    "ios/Platform/Host/Player.swift",
    "ios/Packages/Emerald/Sources/App.swift",
]

HINGE_PATTERNS = [
    re.compile(
        r"[ \t]*if #available\(iOS 27\.1, \*\) \{\n"
        r"[ \t]*view\.addInteraction\(UIHingeInteraction \{ \[weak self\] _, _ in self\?\.view\.setNeedsLayout\(\) \}\)\n"
        r"[ \t]*\}\n"
    ),
    re.compile(
        r"[ \t]*if #available\(iOS 27\.1, \*\) \{\n"
        r"[ \t]*let fold = view\.reservedRegions\(kind: \.division\)\.first\.map \{ view\.convert\(\$0\.frame, to: nil\) \}\n"
        r"[ \t]*if rootView\.layout\.fold != fold \{ rootView\.layout\.fold = fold \}\n"
        r"[ \t]*\}\n"
    ),
    re.compile(
        r"[ \t]*if #available\(iOS 27\.1, \*\) \{ (?:hinge|division) = (?:view\.)?reservedRegions\(kind: \.division\)\.first\?\.frame \}\n"
    ),
]

# Exact expression splits so Swift 6.3 (Xcode 26) type-checks without hitting solver timeouts.
EXPRESSION_FIXES: list[tuple[str, str, str]] = [
    (
        "ios/Console/Library/DeckShell.swift",
        "    housing.colors = [0x24163c, 0x462771, 0x241642, 0x190e2d].map { value in\n"
        "      UIColor(\n"
        "        red: CGFloat(value >> 16) / 255, green: CGFloat((value >> 8) & 255) / 255,\n"
        "        blue: CGFloat(value & 255) / 255, alpha: 1\n"
        "      ).cgColor\n"
        "    }",
        "    let shellRGB: [Int] = [0x24163c, 0x462771, 0x241642, 0x190e2d]\n"
        "    housing.colors = shellRGB.map { (value: Int) -> CGColor in\n"
        "      UIColor(\n"
        "        red: CGFloat(value >> 16) / 255, green: CGFloat((value >> 8) & 255) / 255,\n"
        "        blue: CGFloat(value & 255) / 255, alpha: 1\n"
        "      ).cgColor\n"
        "    }",
    ),
    (
        "ios/Packages/Emerald/Sources/PoisonWalk.swift",
        "    ink.colors = [0.035, 0.08, 0.21].map {\n"
        "      CGColor(srgbRed: 0.48, green: 0.15, blue: 0.49, alpha: $0)\n"
        "    }",
        "    let inkAlphas: [CGFloat] = [0.035, 0.08, 0.21]\n"
        "    ink.colors = inkAlphas.map { (alpha: CGFloat) -> CGColor in\n"
        "      CGColor(srgbRed: 0.48, green: 0.15, blue: 0.49, alpha: alpha)\n"
        "    }",
    ),
    (
        "ios/Packages/Emerald/Sources/ArcadeArt.swift",
        "              next[(y * half + x) * 4 + c] = UInt8(\n"
        "                (Int(level[a]) + Int(level[a + 4]) + Int(level[a + size * 4])\n"
        "                  + Int(level[a + size * 4 + 4]) + 2) / 4)",
        "              let _s0 = Int(level[a]) + Int(level[a + 4])\n"
        "              let _s1 = Int(level[a + size * 4]) + Int(level[a + size * 4 + 4])\n"
        "              next[(y * half + x) * 4 + c] = UInt8((_s0 + _s1 + 2) / 4)",
    ),
    (
        "ios/Packages/Emerald/Sources/BattleStage.swift",
        "      focus += y * (((lo.y + hi.y) * 0.5 - level) * half * 0.8 * tall)",
        "      let _fy: Float = ((lo.y + hi.y) * 0.5 - level) * half * 0.8 * tall\n"
        "      focus += y * _fy",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveAvalanche.swift",
        "        p.position += forward * (0.23 * drive - 0.12 * load + 0.12 * chop - 0.07 * rear)",
        "        let _ma1: Float = 0.23 * drive - 0.12 * load + 0.12 * chop - 0.07 * rear\n"
        "        p.position += forward * _ma1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveAvalanche.swift",
        "        p.position += forward * (0.21 * sweep - 0.115 * wind + 0.11 * face - 0.032 * push)",
        "        let _ma2: Float = 0.21 * sweep - 0.115 * wind + 0.11 * face - 0.032 * push\n"
        "        p.position += forward * _ma2",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveBind.swift",
        "        p += up * (0.018 * taut * sin(.pi * x) * sin(2.3 * h) * exp(-0.12 * h))",
        "        let _mb1: Float = 0.018 * taut * sin(.pi * x) * sin(2.3 * h) * exp(-0.12 * h)\n"
        "        p += up * _mb1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveBind.swift",
        "      low += out * (0.24 * sin(2 * .pi * 1.25 * x - 0.035 * min(run, 150)) * sin(.pi * min(1, x)))",
        "      let _mb2a: Float = 2 * .pi * 1.25 * x - 0.035 * min(run, 150)\n"
        "      let _mb2: Float = 0.24 * sin(_mb2a) * sin(.pi * min(1, x))\n"
        "      low += out * _mb2",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveBulwark.swift",
        "        let bend = near * (0.26 * Float(n - 1)) + up * (0.20 * Float(1 - abs(n - 1)) - 0.05)",
        "        let _bw1: Float = 0.26 * Float(n - 1)\n"
        "        let _bw2: Float = 0.20 * Float(1 - abs(n - 1)) - 0.05\n"
        "        let bend = near * _bw1 + up * _bw2",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveBulwark.swift",
        "        shape.loft((0...6).map { p + axis * (long * Float($0) / 6) }, up, 6, blue, hard: true) { f in\n"
        "          V2(repeating: r * (f < 0.1 ? 0.45 : powf(1.05 - f, 0.8)))\n"
        "        }",
        "        let _bwPts = (0...6).map { (k: Int) in\n"
        "          let _d: Float = long * Float(k) / 6\n"
        "          return p + axis * _d\n"
        "        }\n"
        "        shape.loft(_bwPts, up, 6, blue, hard: true) { (f: Float) -> V2 in\n"
        "          let _rad: Float = r * (f < 0.1 ? 0.45 : powf(1.05 - f, 0.8))\n"
        "          return V2(repeating: _rad)\n"
        "        }",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveCadence.swift",
        "        p.position +=\n"
        "          forward * ((0.19 * voice - 0.16 * arch - 0.07 * load) * release - 0.17 * recoil)",
        "        let _mc1: Float = (0.19 * voice - 0.16 * arch - 0.07 * load) * release - 0.17 * recoil\n"
        "        p.position += forward * _mc1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveCadence.swift",
        "        p += up * (crest * sin(.pi * f) + 0.18 * travel - 0.31 * settle)",
        "        let _mc2: Float = crest * sin(.pi * f) + 0.18 * travel - 0.31 * settle\n"
        "        p += up * _mc2",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveCadence.swift",
        "    center += up * (0.52 * sin(.pi * carry) + 0.19 * carry - 0.53 * drift)",
        "    let _mc3: Float = 0.52 * sin(.pi * carry) + 0.19 * carry - 0.53 * drift\n"
        "    center += up * _mc3",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveCinder.swift",
        "        let b = (p * 2 - q * 5 + r * 4 - s) * t2 + (q * 3 - p - r * 3 + s) * t3",
        "        let _ci1 = (p * 2 - q * 5) + (r * 4 - s)\n"
        "        let _ci2 = (q * 3 - p) + (s - r * 3)\n"
        "        let b = _ci1 * t2 + _ci2 * t3",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveDrain.swift",
        "        p.position += forward * (0.24 * drive - 0.12 * load - 0.21 * pull - 0.12 * catchWeight)",
        "        let _md1: Float = 0.24 * drive - 0.12 * load - 0.21 * pull - 0.12 * catchWeight\n"
        "        p.position += forward * _md1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveFang.swift",
        "      p.position += forward * (advance + 1.37 * strike + 0.10 * press - 0.08 * catchFoot)",
        "      let _mf1: Float = advance + 1.37 * strike + 0.10 * press - 0.08 * catchFoot\n"
        "      p.position += forward * _mf1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveFang.swift",
        "        p.position += forward * (-0.09 * aim - 0.10 * raise + 0.28 * jab - 0.058 * rock)",
        "        let _mf2: Float = -0.09 * aim - 0.10 * raise + 0.28 * jab - 0.058 * rock\n"
        "        p.position += forward * _mf2",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveForecast.swift",
        "    p.position += forward * (-0.09 * dip + 0.17 * bound + 0.12 * guide + 0.20 * chop)",
        "    let _mfc1: Float = -0.09 * dip + 0.17 * bound + 0.12 * guide + 0.20 * chop\n"
        "    p.position += forward * _mfc1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveForecast.swift",
        "    p.position +=\n"
        "      forward * (-0.27 * fill - 0.084 * drive - 0.041 * kick - 0.36 * skid + 0.11 * last)",
        "    let _mfc2: Float = -0.27 * fill - 0.084 * drive - 0.041 * kick - 0.36 * skid + 0.11 * last\n"
        "    p.position += forward * _mfc2",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveGale.swift",
        "        p.position += forward * (0.18 * sweep - 0.14 * rise + 0.09 * flick + 0.39 * press)",
        "        let _mg1: Float = 0.18 * sweep - 0.14 * rise + 0.09 * flick + 0.39 * press\n"
        "        p.position += forward * _mg1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveMagnetic.swift",
        "    p.position += forward * (-0.18 * wind + 0.21 * snap - 0.11 * kick + 0.085 * aim)",
        "    let _mm1: Float = -0.18 * wind + 0.21 * snap - 0.11 * kick + 0.085 * aim\n"
        "    p.position += forward * _mm1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveMagnetic.swift",
        "    p.position += forward * (0.13 * rise - 0.071 * breathe + 0.08 * pulse - 0.067 * answer)",
        "    let _mm2: Float = 0.13 * rise - 0.071 * breathe + 0.08 * pulse - 0.067 * answer\n"
        "    p.position += forward * _mm2",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveMeniscus.swift",
        "      p += up * (0.16 * sin(.pi * u) + (0.28 - f * 0.20 + 0.052 * bob) * u)",
        "      let _mme1: Float = 0.16 * sin(.pi * u) + (0.28 - f * 0.20 + 0.052 * bob) * u\n"
        "      p += up * _mme1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveNightfall.swift",
        "        p.position += forward * (0.28 * reach - 0.16 * draw - 0.14 * tug - 0.09 * catchBack)",
        "        let _mn1: Float = 0.28 * reach - 0.16 * draw - 0.14 * tug - 0.09 * catchBack\n"
        "        p.position += forward * _mn1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveNightfall.swift",
        "          point += up * (0.35 * (u - bow) + 0.054 * sin(8 * u - beat.running * 0.09))",
        "          let _mn2: Float = 0.35 * (u - bow) + 0.054 * sin(8 * u - beat.running * 0.09)\n"
        "          point += up * _mn2",
    ),
    (
        "ios/Packages/Emerald/Sources/MovePalmTheatre.swift",
        "    p.position += forward * ((casting ? 0.14 * flick - 0.07 * bow : 0.07 * watch) - 0.058 * dip)",
        "    let _mp1a: Float = casting ? (0.14 * flick - 0.07 * bow) : (0.07 * watch)\n"
        "    let _mp1: Float = _mp1a - 0.058 * dip\n"
        "    p.position += forward * _mp1",
    ),
    (
        "ios/Packages/Emerald/Sources/MovePalmTheatre.swift",
        "    p.position += forward * (-0.12 * coil + 0.29 * reach - 0.085 * tuck + 0.06 * wait)",
        "    let _mp2: Float = -0.12 * coil + 0.29 * reach - 0.085 * tuck + 0.06 * wait\n"
        "    p.position += forward * _mp2",
    ),
    (
        "ios/Packages/Emerald/Sources/MovePsyche.swift",
        "        p.position += forward * (-0.085 * gather + 0.41 * stride + 0.06 * cast - 0.05 * release)",
        "        let _mps1: Float = -0.085 * gather + 0.41 * stride + 0.06 * cast - 0.05 * release\n"
        "        p.position += forward * _mps1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveShine.swift",
        "        n += (normalize(up * 0.75 + view * 0.45 + near * 0.35 * sin(0.11 * t + k)) - n) * u",
        "        let _ms1w: Float = 0.35 * sin(0.11 * t + k)\n"
        "        let _ms1t = normalize(up * 0.75 + view * 0.45 + near * _ms1w)\n"
        "        n += (_ms1t - n) * u",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveSickleBloom.swift",
        "      point += up * (0.31 * sin(seed + 4 * u) * u + 0.062 * sin(phase))",
        "      let _msb1: Float = 0.31 * sin(seed + 4 * u) * u + 0.062 * sin(phase)\n"
        "      point += up * _msb1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveSkyJavelin.swift",
        "        p.position += forward * (1.35 * drive - 0.19 * tuck + 0.22 * q.close * hold)",
        "        let _msj1: Float = 1.35 * drive - 0.19 * tuck + 0.22 * q.close * hold\n"
        "        p.position += forward * _msj1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveSlip.swift",
        "    palm += near * (s * 0.50 * gotcha) + up * (0.21 * gotcha) - axis * (0.24 * gotcha)",
        "    let _msl1: Float = s * 0.50 * gotcha\n"
        "    let _msl2: Float = 0.21 * gotcha\n"
        "    let _msl3: Float = 0.24 * gotcha\n"
        "    palm += near * _msl1 + up * _msl2 - axis * _msl3",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveStagecraft.swift",
        "      p.position += f * (0.23 * cut - 0.11 * coil + 0.05 * stare + 0.065 * lock)",
        "      let _mst1: Float = 0.23 * cut - 0.11 * coil + 0.05 * stare + 0.065 * lock\n"
        "      p.position += f * _mst1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveStorm.swift",
        "        rgb += V(0.80, 0.70, 1) * (lit * (0.30 + 0.70 * (1 - high)) * (0.45 + 0.55 * f))",
        "        let _mstm1: Float = lit * (0.30 + 0.70 * (1 - high)) * (0.45 + 0.55 * f)\n"
        "        rgb += V(0.80, 0.70, 1) * _mstm1",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveStrike.swift",
        "    let face = [0, 1, 2].map { i in\n"
        "      C(gloss(front, dye * (0.42 + 0.70 * Float(i)), hot * (heat * 0.20 * Float(2 - i))), alpha)\n"
        "    }",
        "    let face = [0, 1, 2].map { (i: Int) in\n"
        "      let _d: Float = 0.42 + 0.70 * Float(i)\n"
        "      let _h: Float = heat * 0.20 * Float(2 - i)\n"
        "      return C(gloss(front, dye * _d, hot * _h), alpha)\n"
        "    }",
    ),
    (
        "ios/Packages/Emerald/Sources/MoveVenom.swift",
        "    rgb += glow * (0.40 * rim * (0.35 + 0.65 * sun) * (1 - 0.65 * max(0, n.y)))",
        "    let _mv1: Float = 0.40 * rim * (0.35 + 0.65 * sun) * (1 - 0.65 * max(0, n.y))\n"
        "    rgb += glow * _mv1",
    ),
    (
        "ios/Packages/Emerald/Sources/ShuppetRig.swift",
        "      shut += SIMD2(repeating: 0.33 * brace + 1.1 * dent + 0.9 * whip + 0.5 * flop * alive) + SIMD2(0.85, 0.6) * fear",
        "      let _sh1: Float = 0.33 * brace + 1.1 * dent + 0.9 * whip + 0.5 * flop * alive\n"
        "      shut += SIMD2<Float>(repeating: _sh1) + SIMD2<Float>(0.85, 0.6) * fear",
    ),
    (
        "ios/Packages/Emerald/Sources/TentacruelRig.swift",
        "      shine += SIMD2(1 + 0.4 * sin(t * 0.47), 1 - 0.4 * sin(t * 0.47)) * (0.075 * voice)",
        "      let _tr1: Float = 0.4 * sin(t * 0.47)\n"
        "      let _tr2: Float = 0.075 * voice\n"
        "      shine += SIMD2<Float>(1 + _tr1, 1 - _tr1) * _tr2",
    ),
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Verify matches without modifying files")
    args = parser.parse_args()

    sdk_str = os.environ.get("IOS_SDK_VERSION", "26.5")
    ver = tuple(int(x) for x in sdk_str.split(".")[:2])
    if not args.check and ver >= (27, 1):
        print(f"SDK {sdk_str} >= 27.1; no compatibility shim needed.")
        return

    hinge_total = 0
    for rel in HINGE_FILES:
        p = Path(rel)
        text = p.read_text()
        new_text = text
        for pat in HINGE_PATTERNS:
            new_text, n = pat.subn("", new_text)
            hinge_total += n
        assert "iOS 27.1" not in new_text, f"Unhandled iOS 27.1 reference in {rel}"
        if not args.check:
            p.write_text(new_text)
    assert hinge_total == 8, f"Expected 8 hinge replacements, got {hinge_total}"

    # Group expression fixes by file so multiple edits to the same file compose cleanly.
    by_file: dict[str, list[tuple[str, str]]] = {}
    for rel, old, new in EXPRESSION_FIXES:
        by_file.setdefault(rel, []).append((old, new))

    expr_total = 0
    for rel, edits in by_file.items():
        p = Path(rel)
        text = p.read_text()
        for old, new in edits:
            count = text.count(old)
            assert count == 1, f"Expected 1 match in {rel}, got {count} for:\n{old}"
            text = text.replace(old, new, 1)
            expr_total += 1
        if not args.check:
            p.write_text(text)

    mode = "Checked" if args.check else "Applied"
    print(f"{mode} {hinge_total} iOS 27.1 hinge removals and {expr_total} Swift expression splits.")


if __name__ == "__main__":
    main()
