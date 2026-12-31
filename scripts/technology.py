"""Canonical technology vocabulary and official project links."""
import re

TECHNOLOGIES = {
    "Three.js": ("https://threejs.org/", r"three[ .-]?js|\bthree\b(?=\s*(?:@|/build|/examples))"),
    "WebGL": ("https://www.khronos.org/webgl/", r"\bwebgl\s*2?\b"),
    "WebGPU": ("https://www.w3.org/TR/webgpu/", r"\bwebgpu\b"),
    "Unity": ("https://unity.com/", r"\bunity\b|unityloader|unityframework"),
    "Unreal Engine": ("https://www.unrealengine.com/", r"\bunreal(?: engine)?\b|\bue5\b"),
    "Godot": ("https://godotengine.org/", r"\bgodot\b"),
    "Blender": ("https://www.blender.org/", r"\bblender\b"),
    "Babylon.js": ("https://www.babylonjs.com/", r"babylon[ .-]?js|babylon\.js"),
    "Phaser": ("https://phaser.io/", r"\bphaser\b"),
    "PixiJS": ("https://pixijs.com/", r"pixi[ .-]?js|\bpixi\.js"),
    "PlayCanvas": ("https://playcanvas.com/", r"\bplaycanvas\b"),
    "HTML5 Canvas": ("https://developer.mozilla.org/en-US/docs/Web/API/Canvas_API", r"\bcanvas(?:\s*2d|\s*api)?\b"),
    "JavaScript": ("https://developer.mozilla.org/en-US/docs/Web/JavaScript", r"\bjavascript\b|vanilla js"),
    "TypeScript": ("https://www.typescriptlang.org/", r"\btypescript\b"),
    "React": ("https://react.dev/", r"\breact(?:-dom)?\b"),
    "Vite": ("https://vite.dev/", r"\bvite\b"),
    "WebAssembly": ("https://webassembly.org/", r"\bwebassembly\b|\.wasm\b"),
    "SVG": ("https://developer.mozilla.org/en-US/docs/Web/SVG", r"\bsvg\b"),
    "Web Audio": ("https://developer.mozilla.org/en-US/docs/Web/API/Web_Audio_API", r"\bweb audio\b"),
    "WebRTC": ("https://webrtc.org/", r"\bwebrtc\b"),
    "Rapier": ("https://rapier.rs/", r"\brapier\b"),
    "Cannon.js": ("https://github.com/pmndrs/cannon-es", r"\bcannon(?:\.js|-es)\b"),
    "Matter.js": ("https://brm.io/matter-js/", r"matter[ .-]?js"),
    "GSAP": ("https://gsap.com/", r"\bgsap\b"),
    "GLSL": ("https://www.khronos.org/opengl/wiki/Core_Language_(GLSL)", r"\bglsl\b"),
    "WGSL": ("https://www.w3.org/TR/WGSL/", r"\bwgsl\b"),
    "Python": ("https://www.python.org/", r"\bpython\b"),
    "Rust": ("https://www.rust-lang.org/", r"\brust\b"),
    "C++": ("https://isocpp.org/", r"(?<!\w)c\+\+"),
    "Claude Code": ("https://claude.com/product/claude-code", r"\bclaude code\b"),
    "Codex": ("https://openai.com/codex/", r"\bcodex\b"),
    "ChatGPT": ("https://chatgpt.com/", r"\bchatgpt\b"),
    "Cursor": ("https://cursor.com/", r"\bcursor\b"),
    "ImageGen": ("https://openai.com/", r"\bimagegen\b"),
    "Tripo": ("https://www.tripo3d.ai/", r"\btripo(?:3d)?\b"),
    "Meshy": ("https://www.meshy.ai/", r"\bmeshy\b"),
    "Higgsfield": ("https://higgsfield.ai/", r"\bhiggsfield\b"),
    "ElevenLabs": ("https://elevenlabs.io/", r"\belevenlabs\b"),
    "Tesana": ("https://tesana.com/", r"\btesana\b"),
    "Spawn": ("https://spawn.co/", r"\bspawn\b"),
    "Spawnite": ("https://spawnite.com/", r"\bspawnite\b"),
    "OpenStreetMap": ("https://www.openstreetmap.org/", r"\bopenstreetmap\b"),
    "fal": ("https://fal.ai/", r"\bfal(?:\.ai)?\b"),
}

def canonical_technologies(values):
    text = " ".join(str(v) for v in values if v)
    return [name for name, (_, pattern) in TECHNOLOGIES.items() if re.search(pattern, text, re.I)]

def game_technologies(game):
    return canonical_technologies([*game.get("technologies", []), *game.get("tools", []), game.get("engine"), game.get("language")])
